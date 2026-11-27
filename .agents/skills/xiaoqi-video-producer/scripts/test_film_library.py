"""Isolated lifecycle regressions; never modifies the real shared directory."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from film_library import inventory, sync
from library import digest, load, save


class FilmLifecycle(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'shared'
        self.source.mkdir()
        self.config = self.root / 'video_library.json'
        save(self.config, dict(episodes_dir='episodes', film_source_dir='shared'))
        self.ep = self.make_episode('one')

    def make_episode(self, name):
        ep = self.root / 'episodes' / name
        ep.mkdir(parents=True)
        recording = ep / 'recording.mp4'
        recording.write_bytes(b'recording-' + name.encode())
        save(ep / 'episode.json', dict(id=name, episode_dir=str(ep),
                                     input_path=str(recording), source_sha256=digest(recording)))
        return ep

    def add(self, name='a.mp4', content=b'original film bytes'):
        file = self.source / name
        file.write_bytes(content)
        return file

    def test_rename_duplicate_and_ignore_documents(self):
        file = self.add()
        (self.source / 'list.pdf').write_bytes(b'not a film')
        first = sync(self.config, self.ep)
        file.rename(self.source / 'renamed.mp4')
        shutil.copy2(self.source / 'renamed.mp4', self.source / 'duplicate.mp4')
        second = sync(self.config, self.ep)
        self.assertEqual(len(first['imported']), 1)
        self.assertEqual(second['candidate_count'], 1)
        self.assertEqual(second['imported'], [])
        self.assertEqual(len(second['ignored_files']), 1)
        self.assertEqual(len(second['changes']['moved_or_copied']), 1)

    def test_delete_shared_keeps_snapshot(self):
        file = self.add()
        result = sync(self.config, self.ep)
        snapshot = Path(result['imported'][0]['snapshot_path'])
        file.unlink()
        scan = inventory(self.config, self.ep)[2]
        self.assertFalse(scan['preserved_snapshots'][0]['present_in_shared'])
        self.assertEqual(snapshot.read_bytes(), b'original film bytes')
        self.assertEqual(sync(self.config, self.ep)['candidate_count'], 1)

    def test_same_name_replacement_is_new_and_preserves_old(self):
        file = self.add()
        first = sync(self.config, self.ep)
        old_snapshot = Path(first['imported'][0]['snapshot_path'])
        file.write_bytes(b'a different clip')
        observed = sync(self.config, self.ep)
        self.assertEqual(observed['candidate_count'], 1)
        self.assertEqual(len(observed['changes']['changed_at_same_path']), 1)
        second = sync(self.config, self.ep, include_new=True)
        self.assertEqual(second['candidate_count'], 2)
        self.assertEqual(old_snapshot.read_bytes(), b'original film bytes')

    def test_later_additions_do_not_silently_expand_this_batch(self):
        self.add()
        sync(self.config, self.ep)
        self.add('for-later.mp4', b'a later clip')
        result = sync(self.config, self.ep)
        self.assertEqual(result['candidate_count'], 1)
        self.assertEqual(result['skipped'][0]['name'], 'for-later.mp4')
        self.assertEqual(sync(self.config, self.ep, include_new=True)['candidate_count'], 2)

    def test_new_episode_skips_previous_assignment_but_explicit_reuse_works(self):
        file = self.add()
        sync(self.config, self.ep)
        ep2 = self.make_episode('two')
        self.add('new.mp4', b'new clip')
        result = sync(self.config, ep2)
        self.assertEqual(result['candidate_count'], 1)
        self.assertEqual(len(result['skipped']), 1)
        result = sync(self.config, ep2, selected=[digest(file)])
        self.assertEqual(result['candidate_count'], 2)

    def test_snapshot_tampering_refuses_reuse(self):
        self.add()
        result = sync(self.config, self.ep)
        Path(result['imported'][0]['snapshot_path']).write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError, 'snapshot missing or changed'):
            sync(self.config, self.ep)

    def test_source_change_during_copy_does_not_commit_manifest(self):
        file = self.add()
        actual_copy = shutil.copy2

        def changed_copy(src, dst):
            actual_copy(src, dst)
            file.write_bytes(b'changed while reading')

        with patch('film_library.shutil.copy2', side_effect=changed_copy):
            with self.assertRaisesRegex(ValueError, 'changed during snapshot'):
                sync(self.config, self.ep)
        self.assertFalse((self.ep / 'film_manifest.json').exists())

    def test_only_referenced_film_segments_are_planned(self):
        file = self.add()
        sync(self.config, self.ep)
        save(self.ep / 'generated_video/output/edit_plan.json', dict(
            media=dict(used=dict(sha256=digest(file)), unused=dict(sha256='unused')),
            segments=[dict(kind='film', media='used')]))
        self.assertEqual(inventory(self.config, self.ep)[2]['files'][0]['planned_in_episodes'], ['one'])


if __name__ == '__main__':
    unittest.main()

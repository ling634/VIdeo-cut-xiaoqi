"""Compact, read-only context selection and truthful cache reporting."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from library import save, digest
from brief import brief
from pipeline import execute


class BriefTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.ep = Path(self.temp.name)
        self.source = self.ep/'source.mp4'; self.source.write_bytes(b'source')
        save(self.ep/'episode.json', dict(source_name='source.mp4', input_path=str(self.source),
             source_sha256=digest(self.source), status='completed', template='xiaoqi-english'))
        self.recipe = dict(schema='xiaoqi-executor/1', phase='production', version='current', preview=True,
                           source_sha256=digest(self.source), steps=[])
        save(self.ep/'current/execution_recipe.json', self.recipe)
        save(self.ep/'current/confirmed.json', dict(candidates=[dict(id='one',expression='chosen',selection_status='approved'),
             dict(id='two',expression='rejected',selection_status='excluded')]))
        save(self.ep/'current/edit_plan.json', dict(editProfile='retention_v1',duration=2,
             contentSnapshot=dict(path=str(self.ep/'current/confirmed.json')),
             segments=[dict(id='insight',kind='comment_insight',duration=2,point=dict(expression='chosen'))]))
        save(self.ep/'generated/current_revision.json',dict(version='current',status='ready',
             recipe='current/execution_recipe.json',plan='current/edit_plan.json'))
        save(self.ep/'generated/handoff.json',dict(confirmed_expressions=['obsolete'],steps=[]))
        save(self.ep/'generated/execution_recipe.json',dict(self.recipe,version='obsolete'))

    def test_latest_revision_scope_and_read_only(self):
        before={str(p.relative_to(self.ep)):digest(p) for p in self.ep.rglob('*') if p.is_file()}
        with patch('subprocess.run',side_effect=AssertionError('brief must not execute')):
            result=brief(self.ep)
        self.assertEqual(result['video_expressions'],['chosen'])
        self.assertEqual(result['approved_scope'],[dict(id='one',expression='chosen')])
        self.assertEqual(result['version'],'current')
        self.assertFalse(result['cache_verified'])
        self.assertEqual(before,{str(p.relative_to(self.ep)):digest(p) for p in self.ep.rglob('*') if p.is_file()})
        self.assertFalse((self.ep/'generated/executor.lock').exists())

    def test_missing_revision_does_not_silently_read_old_handoff(self):
        (self.ep/'current/execution_recipe.json').unlink()
        (self.ep/'current/edit_plan.json').unlink()
        result=brief(self.ep)
        self.assertEqual(result['version'],'current')
        self.assertEqual(result['video_expressions'],[])
        self.assertTrue(result['warnings'])

    def test_explicit_recipe_wins(self):
        save(self.ep/'other/execution_recipe.json',dict(self.recipe,version='other'))
        result=brief(self.ep,self.ep/'other/execution_recipe.json')
        self.assertEqual(result['selection'],'explicit_recipe')
        self.assertEqual(result['version'],'other')
        self.assertEqual(result['video_expressions'],[])

    def test_canonical_episode_without_revision(self):
        (self.ep/'generated/current_revision.json').unlink()
        save(self.ep/'generated/execution_recipe.json',self.recipe)
        self.assertEqual(brief(self.ep)['video_expressions'],['chosen'])

    def test_delivery_pointer_is_used_without_revision(self):
        (self.ep/'generated/current_revision.json').unlink()
        save(self.ep/'generated/current_delivery.json',dict(version='current',
             recipe='current/execution_recipe.json',plan='current/edit_plan.json'))
        result=brief(self.ep)
        self.assertEqual(result['selection'],'current_delivery')
        self.assertEqual(result['video_expressions'],['chosen'])

    def test_missing_episode_is_an_error(self):
        with self.assertRaises(ValueError):brief(self.ep/'missing')

    def test_failure_returns_only_targeted_log(self):
        save(self.ep/'current/execution_recipe.json',dict(self.recipe,steps=[dict(id='audio')]))
        save(self.ep/'generated/executor/production/current/audio.json',dict(status='failed',log='audio.log',error='failed'))
        result=brief(self.ep)
        self.assertEqual(result['failure']['log'],'audio.log')
        self.assertNotIn('command',result['execution'][0])

    def test_real_cache_and_tampering_are_distinguished_without_lock(self):
        worker=self.ep/'worker.py';worker.write_text('import sys\nfrom pathlib import Path\nPath(sys.argv[1]).write_text("ok")')
        out=self.ep/'result.txt'
        step=dict(id='splice_picture',command=[__import__('sys').executable,str(worker),str(out)],
                  inputs=[str(self.source),str(worker)],outputs=[str(out)],needs=[])
        save(self.ep/'current/execution_recipe.json',dict(self.recipe,steps=[step]))
        execute(self.ep,self.ep/'current/execution_recipe.json')
        self.assertEqual(brief(self.ep)['execution'][0]['cache'],'not_checked')
        with patch('subprocess.run',side_effect=AssertionError('no execution')):
            self.assertEqual(brief(self.ep,verify_cache=True)['execution'][0]['cache'],'cached')
            out.write_text('tampered')
            self.assertEqual(brief(self.ep,verify_cache=True)['execution'][0]['cache'],'stale')
        self.assertFalse((self.ep/'generated/executor.lock').exists())

    def test_revision_cannot_read_outside_episode(self):
        save(self.ep/'generated/current_revision.json',dict(plan=str(self.ep.parent/'outside.json')))
        with self.assertRaises(ValueError):brief(self.ep)


if __name__=='__main__':unittest.main()

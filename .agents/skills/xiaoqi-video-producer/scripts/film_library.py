"""On-demand shared film inventory and durable per-episode input snapshots.

Identity is the complete SHA256, never the filename or directory order.
Imported means assigned as a candidate, not verified dialogue or used in a cut.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

from library import ROOT, digest, load, now, save

EXTENSIONS = {'.mp4', '.mov', '.mkv', '.m4v'}


def configuration(path):
    path = Path(path).resolve()
    config = load(path)
    root = path.parent
    return root, config, (root / config['episodes_dir']).resolve()


def inventory(config_path, episode, source=None):
    root, config, episodes = configuration(config_path)
    ep = Path(episode).resolve()
    job = load(ep / 'episode.json')
    if ep.parent != episodes or Path(job['episode_dir']).resolve() != ep:
        raise ValueError('Episode must belong to the configured episodes directory')
    if digest(job['input_path']) != job['source_sha256']:
        raise ValueError('Episode recording snapshot changed')
    source = Path(source).resolve() if source else (root / config.get('film_source_dir', '电影素材')).resolve()
    if not source.is_dir():
        raise ValueError('Shared film directory not found: ' + str(source))
    assigned, planned = {}, {}
    for manifest_path in sorted(episodes.glob('*/film_manifest.json')):
        manifest = load(manifest_path)
        if manifest.get('schema') != 'xiaoqi-film-manifest/1':
            raise ValueError('Unknown film manifest schema: ' + str(manifest_path))
        for item in manifest['films']:
            assigned.setdefault(item['sha256'], []).append(manifest['episode_id'])
        plan_path = manifest_path.parent / 'generated_video/output/edit_plan.json'
        if plan_path.is_file():
            plan = load(plan_path)
            for segment in plan.get('segments', []):
                if segment.get('kind') != 'film':
                    continue
                media = plan.get('media', {}).get(segment.get('media'), {})
                if media.get('sha256'):
                    owners = planned.setdefault(media['sha256'], [])
                    if manifest['episode_id'] not in owners:
                        owners.append(manifest['episode_id'])
    manifest_path = ep / 'film_manifest.json'
    manifest = load(manifest_path) if manifest_path.exists() else dict(
        schema='xiaoqi-film-manifest/1', episode_id=job['id'],
        source_recording_sha256=job['source_sha256'], films=[], last_scan=None)
    if manifest['episode_id'] != job['id'] or manifest['source_recording_sha256'] != job['source_sha256']:
        raise ValueError('Film manifest belongs to a different episode or recording')
    for item in manifest['films']:
        if digest(item['snapshot_path']) != item['sha256']:
            raise ValueError('Film snapshot missing or changed: ' + item['snapshot_path'])
    files, ignored = [], []
    for path in sorted(source.rglob('*'), key=lambda p: str(p).casefold()):
        if not path.is_file():
            continue
        if path.suffix.lower() not in EXTENSIONS:
            ignored.append(str(path))
            continue
        # Avoid ingesting an episode or its generated products if a broad folder is supplied.
        if path.resolve().is_relative_to(episodes):
            continue
        h = digest(path)
        owners = assigned.get(h, [])
        files.append(dict(path=str(path), name=path.name, bytes=path.stat().st_size,
                          sha256=h, assigned_episodes=owners,
                          planned_in_episodes=planned.get(h, []),
                          classification='current_episode' if job['id'] in owners else
                          'assigned_other_episode' if owners else 'unassigned'))
    previous = load(manifest['last_scan'])['files'] if manifest.get('last_scan') else []
    old = {row['path']: row['sha256'] for row in previous}
    current = {row['path']: row['sha256'] for row in files}
    old_hashes, current_hashes = set(old.values()), set(current.values())
    changes = dict(
        added_hashes=sorted(current_hashes - old_hashes),
        removed_from_shared_hashes=sorted(old_hashes - current_hashes),
        changed_at_same_path=[dict(path=p, old_sha256=old[p], new_sha256=h)
                              for p, h in current.items() if p in old and old[p] != h],
        moved_or_copied=[dict(sha256=h, previous_paths=sorted(p for p in old if old[p] == h),
                              current_paths=sorted(p for p in current if current[p] == h))
                         for h in sorted(current_hashes & old_hashes)
                         if {p for p in old if old[p] == h} != {p for p in current if current[p] == h}])
    scan = dict(schema='xiaoqi-film-scan/1', scanned_at=now(), episode_id=job['id'],
                source_dir=str(source), files=files, ignored_files=ignored,
                changes_since_last_sync=changes,
                preserved_snapshots=[dict(sha256=f['sha256'], path=f['snapshot_path'],
                                         present_in_shared=f['sha256'] in current_hashes,
                                         planned_in_episodes=planned.get(f['sha256'], []))
                                     for f in manifest['films']])
    return ep, manifest, scan


@contextlib.contextmanager
def episode_lock(ep):
    lock = ep / '.film_manifest.lock'
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ValueError('Film inventory is busy; inspect lock owner: ' + str(lock))
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(str(os.getpid()))
        yield
    finally:
        lock.unlink()


def sync(config_path, episode, source=None, selected=(), include_new=False):
    ep = Path(episode).resolve()
    with episode_lock(ep):
        ep, manifest, scan = inventory(config_path, ep, source)
        wanted = set(selected)
        available = {f['sha256'] for f in scan['files']}
        if wanted - available:
            raise ValueError('Explicit hashes absent from shared directory: ' + str(sorted(wanted - available)))
        by_hash = {f['sha256']: f for f in manifest['films']}
        established_batch = bool(by_hash)
        imported, skipped = [], []
        for row in scan['files']:
            h = row['sha256']
            if h in by_hash:
                item = by_hash[h]
                item['observed_source_paths'] = sorted(set(item['observed_source_paths'] + [row['path']]))
                continue
            if ((wanted and h not in wanted) or
                    (not wanted and row['classification'] == 'assigned_other_episode') or
                    (not wanted and established_batch and not include_new)):
                skipped.append(row)
                continue
            target = ep / '影视素材' / ('film_' + h + Path(row['path']).suffix.lower())
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                if digest(target) != h:
                    raise ValueError('Refusing to overwrite changed snapshot: ' + str(target))
            else:
                temporary = target.with_name(target.name + '.' + uuid.uuid4().hex + '.tmp')
                try:
                    shutil.copy2(row['path'], temporary)
                    if digest(temporary) != h or digest(row['path']) != h:
                        raise ValueError('Shared file changed during snapshot: ' + row['path'])
                    os.replace(temporary, target)
                finally:
                    temporary.unlink(missing_ok=True)
            item = dict(id='film_' + h[:12], sha256=h, bytes=row['bytes'],
                        original_name=row['name'], observed_source_paths=[row['path']],
                        snapshot_path=str(target), imported_at=now(),
                        assignment='candidate_for_this_episode',
                        reused_from_episodes=row['assigned_episodes'])
            manifest['films'].append(item)
            by_hash[h] = item
            imported.append(item)
        scan_path = ep / 'generated' / 'film_scans' / (uuid.uuid4().hex + '.json')
        save(scan_path, scan)
        manifest.update(last_scan=str(scan_path), source_dir=scan['source_dir'], updated_at=now())
        save(ep / 'film_manifest.json', manifest)
        return dict(action='synced', episode_id=manifest['episode_id'], imported=imported,
                    candidate_count=len(manifest['films']), skipped=skipped,
                    ignored_files=scan['ignored_files'], changes=scan['changes_since_last_sync'],
                    manifest=str(ep / 'film_manifest.json'), scan=str(scan_path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['scan', 'sync'])
    parser.add_argument('--config', default=str(ROOT / 'video_library.json'))
    parser.add_argument('--episode', required=True)
    parser.add_argument('--source')
    parser.add_argument('--sha256', action='append', default=[], help='Explicitly select full hashes, including reuse from earlier episodes')
    parser.add_argument('--include-new', action='store_true', help='Add newly unassigned films to an established episode batch')
    args = parser.parse_args()
    result = (sync(args.config, args.episode, args.source, args.sha256, args.include_new) if args.command == 'sync'
              else inventory(args.config, args.episode, args.source)[2])
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError) as error:
        print(json.dumps(dict(error=str(error)), ensure_ascii=False), file=sys.stderr)
        sys.exit(1)

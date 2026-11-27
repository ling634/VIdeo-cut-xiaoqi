"""Read-only, compact episode context. No claim, rendering, media analysis or handoff writes."""
import argparse
import json
import sys
from pathlib import Path
from library import child, load


def brief(episode, recipe_file=None, verify_cache=False):
    ep = Path(episode).resolve()
    if not (ep / 'episode.json').is_file():
        raise ValueError('Episode record not found: ' + str(ep / 'episode.json'))
    warnings = []

    def read(path):
        if path and path.is_file():
            return load(path)
        return {}

    def inside(value):
        if not value:
            return None
        path = Path(value)
        return child(path if path.is_absolute() else ep / path, ep)

    job = read(ep / 'episode.json')
    revision = read(ep / 'generated/current_revision.json')
    delivery = read(ep / 'generated/current_delivery.json') if not revision else {}
    selected = revision or delivery
    selection = 'current_revision' if revision else 'current_delivery' if delivery else 'canonical'
    if recipe_file:
        recipe_path = child(Path(recipe_file).resolve(), ep)
        selected = {}
        selection = 'explicit_recipe'
    elif selected:
        recipe_path = inside(selected.get('recipe'))
        if not recipe_path and selected.get('version'):
            recipe_path = inside(selected['version'] + '/execution_recipe.json')
    else:
        recipe_path = ep / 'generated/execution_recipe.json'
    recipe = read(recipe_path)
    if recipe_path and not recipe:
        warnings.append('Selected recipe is missing; do not fall back to an older version')
    version = recipe.get('version') or selected.get('version')
    plan_path = inside(selected.get('plan'))
    if not plan_path and version:
        plan_path = inside(version + '/edit_plan.json')
    plan = read(plan_path)
    if plan_path and not plan:
        warnings.append('Selected plan is missing; inspect this path before proceeding')
    if not version and plan_path:
        version = plan_path.parent.name
    folder = inside(version) if version else None
    handoff = read(folder / 'handoff.json') if folder else {}
    if not handoff and not selected and not recipe_file:
        handoff = read(ep / 'generated/handoff.json')

    snapshot_path = inside(plan.get('contentSnapshot', {}).get('path'))
    snapshot = read(snapshot_path)
    approved = [dict(id=c['id'], expression=c['expression']) for c in snapshot.get('candidates', [])
                if c.get('selection_status') == 'approved']
    if snapshot_path and not snapshot:
        warnings.append('Confirmed snapshot missing; do not infer authorization from the timeline')
    segments = plan.get('segments', [])
    video_points = list(dict.fromkeys(s['point']['expression'] for s in segments
                       if s['kind'] in ('comment_insight', 'readalong') and 'point' in s))
    if video_points and not snapshot_path:
        warnings.append('No confirmed snapshot path; do not infer authorization from the timeline')
    if snapshot and any(x not in {p['expression'] for p in approved} for x in video_points):
        warnings.append('Timeline expression is outside the recorded approved scope')

    steps, failure, keys = [], None, {}
    if verify_cache:
        # These helpers only read fingerprints. Do not call execute/dry-run: it takes a lock.
        from pipeline import step_key, fingerprint
    for step in recipe.get('steps', []):
        ident = step['id']
        receipt = read(ep / 'generated/executor' / recipe['phase'] / recipe['version'] / (ident + '.json'))
        row = dict(step=ident, recorded_status=receipt.get('status', 'not_run'), cache='not_checked')
        if verify_cache:
            try:
                key = step_key(step, {n: keys[n] for n in step.get('needs', [])})
                keys[ident] = key
                if receipt.get('status') == 'passed':
                    row['cache'] = ('cached' if receipt.get('key') == key and
                                    receipt.get('outputs') == fingerprint(step['outputs']) else 'stale')
                else:
                    row['cache'] = 'not_completed'
            except (ValueError, OSError, KeyError) as exc:
                row.update(cache='unavailable', reason=str(exc)[:180])
        steps.append(row)
        if not failure and receipt.get('status') in ('failed', 'stale', 'blocked'):
            failure = dict(step=ident, log=receipt.get('log'), error=str(receipt.get('error', ''))[:180])
    if not failure:
        for row in handoff.get('steps', []):
            if row.get('status') in ('failed', 'stale', 'blocked'):
                failure = dict(step=row['step'], log=row.get('log'), error=str(row.get('error', ''))[:180])
                break

    change = read(folder / 'change_request.json') if folder else {}
    override = plan.get('editorialOverrides', {})
    reuse = plan.get('pictureReuse', {})
    video = inside(selected.get('video')) or (folder / 'output/final.mp4' if folder else None)
    qa_path = inside(selected.get('qa')) or (folder / 'review/qa_review.json' if folder else None)
    qa = read(qa_path)
    if not qa and folder:
        qa_path = folder / 'qa.json'
        qa = read(qa_path)
    images = []
    if folder:
        for candidates in [('review/static_contact.jpg',), ('review/encoded_contact.jpg', 'visual_review.jpg')]:
            match = next((folder / n for n in candidates if (folder / n).is_file()), None)
            if match:
                images.append(str(match))
    next_action = ('Read only the failed step log' if failure else
                   'Inspect selected missing inputs; do not reopen an older delivery' if warnings else
                   'Use a new version for requested changes; reuse unchanged material' if video and video.is_file() else
                   str(handoff.get('next_action', 'Review available evidence and confirm the exact content scope'))[:180])
    return dict(schema='xiaoqi-brief/1', episode=ep.name, selection=selection,
                version=version, status=selected.get('status', job.get('status', 'unknown')),
                source=job.get('source_name'), editProfile=plan.get('editProfile'),
                approved_scope=approved, video_expressions=video_points,
                fun_comments=[dict(id=p['key'], translation=p.get('translation', '')[:100])
                              for s in segments if s['kind'] == 'fun' for p in s.get('points', [])],
                duration=round(plan['duration'], 3) if 'duration' in plan else None,
                timeline=[dict(id=s['id'], kind=s['kind'], seconds=round(s['duration'], 3)) for s in segments],
                change=dict(instruction=str(change.get('userInstruction') or override.get('userInstruction', ''))[:240],
                            base_version=change.get('baseVersion'),
                            reused_ranges=[dict(role=r.get('role'), frames=r['endFrame']-r['startFrame'])
                                           for r in reuse.get('ranges', [])]),
                execution=steps, cache_verified=verify_cache, failure=failure,
                paths=dict(recipe=str(recipe_path) if recipe_path else None,
                           plan=str(plan_path) if plan_path else None,
                           video=str(video) if video and video.is_file() else None,
                           qa=str(qa_path) if qa else None),
                review_images=images,
                review=dict(human_listening=qa.get('human_listening', False),
                            mobile_verified=qa.get('mobile_verified', False),
                            user_acceptance=qa.get('user_acceptance', False)),
                warnings=warnings, next_action=next_action)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--episode', required=True)
    p.add_argument('--recipe')
    p.add_argument('--verify-cache', action='store_true', help='Read and compare receipts/inputs/outputs; never execute')
    args = p.parse_args()
    try:
        result = brief(args.episode, args.recipe, args.verify_cache)
    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps(dict(status='needs_attention', error=str(exc)), ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, separators=(',', ':')))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

"""Local mechanical execution, content-addressed receipts and compact handoffs. No model calls."""
from __future__ import annotations
import argparse, contextlib, hashlib, json, os, re, subprocess, sys, uuid
from datetime import datetime, timezone
from pathlib import Path
from library import ROOT, child, digest, load, save

HERE = Path(__file__).resolve().parent
SCHEMA = 'xiaoqi-executor/1'

def stamp():
    return datetime.now(timezone.utc).isoformat()

def fingerprint(paths):
    """Hash contents, including directory membership; never trust existence or timestamps alone."""
    result = {}
    for name in paths:
        p = Path(name).resolve()
        if p.is_dir():
            result[str(p)] = {str(f.relative_to(p)): digest(f) for f in sorted(p.rglob('*')) if f.is_file()}
        elif p.is_file():
            result[str(p)] = digest(p)
        else:
            raise ValueError('Missing declared input/output: ' + str(p))
    return result

def step_key(step, dependencies):
    data = dict(command=step['command'], env=step.get('env', {}),
                inputs=fingerprint(step['inputs']), dependencies=dependencies,
                executor=digest(__file__))
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()

def validate_recipe(ep, recipe):
    if recipe.get('schema') != SCHEMA:
        raise ValueError('Unknown executor recipe schema')
    if recipe.get('phase') not in ('analysis', 'production') or not re.fullmatch(r'[a-zA-Z0-9_-]+', recipe.get('version', 'default')):
        raise ValueError('Invalid phase/version')
    job = load(ep / 'episode.json')
    if digest(job['input_path']) != job['source_sha256'] or recipe['source_sha256'] != job['source_sha256']:
        raise ValueError('Input identity changed; preserve previous results and create a new episode')
    seen = set()
    for step in recipe['steps']:
        ident = step['id']
        if not re.fullmatch(r'[a-z][a-z0-9_-]*', ident) or ident in seen:
            raise ValueError('Invalid/duplicate step id')
        if not set(step.get('needs', [])) <= seen:
            raise ValueError('Dependencies must precede step ' + ident)
        if not step['command'] or not all(isinstance(x, str) for x in step['command']):
            raise ValueError('Commands must be argument arrays, never shell strings')
        for output in step['outputs']:
            child(output, ep)
        if not step['outputs'] or not step['inputs']:
            raise ValueError('Declare inputs and outputs for ' + ident)
        seen.add(ident)
    return job

def resolve_recipe(ep, recipe_file=None):
    path = Path(recipe_file).resolve() if recipe_file else ep / 'generated/execution_recipe.json'
    child(path, ep)
    recipe = load(path)
    validate_recipe(ep, recipe)
    return path, recipe

def runtime_env(ep, step):
    job = load(ep / 'episode.json')
    env = os.environ.copy()
    env.update(PYTHONUTF8='1', PYTHONIOENCODING='utf8', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1',
               XIAOQI_WORKSPACE_ROOT=str(ROOT), XIAOQI_EPISODE_ROOT=str(ep),
               XIAOQI_SOURCE=job['input_path'], XIAOQI_FILM_DIR=str(ep / '影视素材'),
               PATH=str(ROOT / 'tools/ffmpeg9/ffmpeg-9.0.2-essentials_build/bin') + os.pathsep + env['PATH'])
    # Use an existing local Chromium; do not download a browser or touch the user's profile.
    browser = Path(os.environ.get('LOCALAPPDATA', '')) / 'ms-playwright'
    candidates = sorted(browser.glob('chromium-*/chrome-win64/chrome.exe')) if browser.exists() else []
    if not env.get('CHROME') and candidates:
        env['CHROME'] = str(candidates[-1])
    env.update(step.get('env', {}))
    return env

@contextlib.contextmanager
def exclusive(ep):
    lock = ep / 'generated/executor.lock'
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ValueError('Executor already locked; inspect PID in ' + str(lock))
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(str(os.getpid()))
        yield
    finally:
        lock.unlink(missing_ok=True)

def write_handoff(ep, recipe=None, results=None):
    job = load(ep / 'episode.json')
    results = results or []
    delivery_path = ep / 'generated/current_delivery.json'
    delivery = load(delivery_path) if delivery_path.exists() else None
    confirmed, films, plan_path = [], [], None
    if recipe and recipe.get('phase') == 'production':
        plan_path = ep / recipe['version'] / 'edit_plan.json'
    elif delivery:
        plan_path = Path(delivery['plan']) if delivery.get('plan') else None
    if plan_path and plan_path.exists():
        plan = load(plan_path)
        confirmed = list(dict.fromkeys(s['point']['expression'] for s in plan['segments'] if s['kind'] in ('readalong', 'comment_insight')))
        films = [s['media'] for s in plan['segments'] if s['kind'] == 'film']
    failures = [r for r in results if r['status'] in ('failed', 'stale', 'blocked', 'needs_layout_review')]
    next_action = ('处理失败步骤 ' + failures[0]['step'] + '，仅查看其日志' if failures else
                   '检查实际画面与声音，记录用户观看反馈' if delivery else
                   '依据已有证据确认内容方案；素材齐备后配置并执行制作')
    if results and not failures and recipe and recipe.get('phase') == 'production':
        next_action = '查看 visual_review.jpg 和 QA 技术结果；人工试听与用户观看尚待确认'
    if job['status'] == 'awaiting_review':
        next_action = '等待用户确认表达，保留本期证据与方案，不渲染成片'
    elif job['status'] == 'awaiting_films':
        next_action = '等待本期影视，收到后按SHA256核对固定批次，再继续制作'
    last_note = (job.get('events') or [{}])[-1].get('note', '')[:600]
    summary = dict(schema='xiaoqi-handoff/1', updated_at=stamp(), episode=ep.name,
                   library_status=job['status'], source=job['source_name'],
                   source_sha256=job['source_sha256'], next_action=next_action,
                   recipe=recipe.get('phase') if recipe else None, steps=results,
                   confirmed_expressions=confirmed, films=films,
                   latest_note=last_note,
                   delivery=delivery, review_claims=dict(human_listening=False, mobile_verified=False))
    handoff_dir = ep / recipe['version'] if recipe and recipe.get('preview') else ep / 'generated'
    handoff_dir.mkdir(parents=True, exist_ok=True)
    if recipe and recipe.get('preview'):
        summary['preview_only'] = True
        summary['next_action'] = next_action = '实验预览：' + next_action + '；保留已完成任务和当前交付入口'
    save(handoff_dir / 'handoff.json', summary)
    lines = ['# 本期交接', '', '本期：' + ep.name, '原片：' + job['source_name'],
             '素材库状态：' + job['status'], '下一步：' + next_action, '',
             '已确认表达：' + '、'.join(confirmed), '影视：' + '、'.join(films), '',
             '最近记录：' + last_note, '',
             '先读本单和 execution_recipe.json；只在失败时读取对应日志，避免扫描全部历史', '']
    for r in results:
        lines.append('- ' + r['step'] + '：' + r['status'] + ('；' + r['log'] if r.get('log') else ''))
    if delivery:
        lines.extend(['', '已有交付入口：generated/current_delivery.json'])
    (handoff_dir / 'handoff.md').write_text('\n'.join(lines) + '\n', encoding='utf8')
    return summary

def execute(ep, recipe_file=None, dry_run=False, through=None):
    ep = Path(ep).resolve()
    recipe_path, recipe = resolve_recipe(ep, recipe_file)
    if through and through not in {s['id'] for s in recipe['steps']}:
        raise ValueError('Unknown --through step')
    results, keys = [], {}
    state = ep / 'generated/executor' / recipe['phase'] / recipe.get('version', 'default')
    with exclusive(ep):
        for step in recipe['steps']:
            ident = step['id']
            log = None
            receipt_path = state / (ident + '.json')
            old = load(receipt_path) if receipt_path.exists() else {}
            try:
                if step.get('requires_layout_review') and not dry_run:
                    v = ep / recipe['version']; review_path = v / 'layout_review.json'
                    review = load(review_path) if review_path.exists() else {}
                    valid = review.get('visual_inspected') is True and review.get('evidence') == fingerprint([v / 'stills', v / 'layout_check.json'])
                    if not valid:
                        results.append(dict(step=ident, status='needs_layout_review', evidence=str(v / 'stills')))
                        write_handoff(ep, recipe, results)
                        return dict(status='needs_layout_review', steps=results, next='View stills, record review-layout, then resume run')
                if dry_run and any(r['step'] in step.get('needs', []) and r['status'] == 'would_run' for r in results):
                    keys[ident] = 'pending_dependency'
                    results.append(dict(step=ident, status='would_run'))
                    if ident == through:
                        break
                    continue
                key = step_key(step, {n: keys[n] for n in step.get('needs', [])})
                keys[ident] = key
                outputs = step['outputs']
                existing = any(Path(p).exists() for p in outputs)
                intact = old.get('status') == 'passed' and old.get('key') == key
                if intact:
                    try:
                        current = fingerprint(outputs)
                    except ValueError:
                        current = None
                    if current != old.get('outputs'):
                        raise ValueError('Successful outputs changed/missing; preserve them and use a new version: ' + ident)
                if intact:
                    row = dict(step=ident, status='cached')
                elif existing and (not old or old.get('key') != key):
                    # Never silently adopt files or mix stale intermediates into a new plan.
                    raise ValueError('Existing outputs lack matching receipt; use a new version/cache directory: ' + ident)
                elif dry_run:
                    row = dict(step=ident, status='would_run')
                else:
                    attempt = stamp().replace(':', '').replace('.', '') + '_' + uuid.uuid4().hex[:6]
                    log = state / 'logs' / (ident + '_' + attempt + '.log')
                    log.parent.mkdir(parents=True, exist_ok=True)
                    save(receipt_path, dict(status='running', key=key, command=step['command'], log=str(log)))
                    with log.open('w', encoding='utf8') as stream:
                        result = subprocess.run(step['command'], cwd=ROOT, env=runtime_env(ep, step),
                                                stdout=stream, stderr=subprocess.STDOUT,
                                                timeout=step.get('timeout', 7200), shell=False)
                    if result.returncode:
                        raise RuntimeError('Exit ' + str(result.returncode) + '; log=' + str(log))
                    output_hashes = fingerprint(outputs)
                    save(receipt_path, dict(status='passed', key=key, outputs=output_hashes, log=str(log), finished_at=stamp()))
                    row = dict(step=ident, status='passed', log=str(log))
            except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                row = dict(step=ident, status='failed', error=str(exc), log=str(log) if log else old.get('log'))
                results.append(row)
                if not dry_run:
                    write_handoff(ep, recipe, results)
                return dict(status='failed', steps=results, next='Read only the failing step log; keep successful receipts')
            results.append(row)
            if ident == through:
                break
        if not dry_run:
            write_handoff(ep, recipe, results)
    return dict(status='planned' if dry_run else 'passed', steps=results,
                handoff=str((ep / recipe['version'] if recipe.get('preview') else ep / 'generated') / 'handoff.md'), model_calls=0)

def configure(ep, phase, version='generated_video_executor_v001', preview=False):
    ep = Path(ep).resolve()
    job = load(ep / 'episode.json')
    py = sys.executable
    template = ROOT / 'templates' / job['template']
    steps = []
    if phase == 'analysis':
        # Fresh cache namespace isolates legacy caches whose identities were not recorded by this executor.
        cache = ep / 'generated/executor_analysis' / version
        for ident, outputs in [('inspect', ['source_identity.json', 'probe.json', 'frames.json', 'frames']),
                               ('recognize', ['asr_config.json', 'asr_raw.json', 'evidence_bundle.json', 'ocr_cache'])]:
            steps.append(dict(id=ident, command=[py, str(HERE / 'production_tasks.py'), 'analysis', '--episode', str(ep), '--version', version, '--phase', ident],
                              inputs=[job['input_path'], str(template / 'runtime/analyze_media.py'), str(HERE / 'production_tasks.py'),
                                      str(ROOT / 'tools/models/faster-whisper-base.en/model.bin')] +
                                     ([str(cache / 'analysis/frames.json'), str(cache / 'analysis/frames')] if ident == 'recognize' else []),
                              outputs=[str(cache / 'analysis' / p) for p in outputs], needs=['inspect'] if ident == 'recognize' else []))
    else:
        v = child(ep / version, ep)
        plan = v / 'edit_plan.json'
        if not plan.is_file():
            raise ValueError('Place reviewed plan at ' + str(plan) + '; see references/executor.md')
        data = load(plan)
        # New authoring must never inherit the legacy compatibility default.
        # Existing historical recipes can still be resumed via run --recipe.
        if data.get('editProfile') != 'retention_v1':
            raise ValueError('New production recipes require explicit editProfile=retention_v1; legacy is historical resume-only, use its existing recipe')
        deps = [str(HERE / 'production_tasks.py'), str(HERE.parent / 'assets/readalong-scenes.js'), str(HERE / 'audit_executor_layout.mjs')]
        prepare_inputs = [str(plan), job['input_path'], *deps, str(template / 'template.json'),
                          str(ROOT / 'templates/xiaoqi-english-mobile-v2/adu-project'),
                          str(ROOT / 'tools/adu-source/adu-motion-video-main/scripts/import_talk.py')]
        prepare_inputs += [m['file'] for m in data['media'].values()]
        prepare_inputs += [a['source'] for a in data.get('assets', [])]
        prepare_inputs += [data['contentSnapshot']['path']]
        prepare_inputs += [s['point']['frame_path'] for s in data['segments'] if s['kind'] == 'comment_insight']
        asset_outputs = ['adu-project', 'output/edit_plan.json', 'output/audio_compile_plan.json', 'audio_source']
        if data.get('editProfile') == 'retention_v1':
            asset_outputs += ['supplemental_comments.md', 'content_distribution.json']
        for ident, outputs, inputs, needs in [
            ('assets', asset_outputs, prepare_inputs, []),
            ('stills', ['static_review.json', 'layout_check.json', 'stills'], [str(v / 'adu-project')], ['assets']),
            ('audio', ['output/audio/mix_delivery.wav'], [str(v / 'output/audio_compile_plan.json'), str(v / 'audio_source'),
                 str(ROOT / 'text3/10月20日 (1).mp3'), str(ROOT / 'text3/干净音效整理.mp3'),
                 str(ROOT / 'templates/xiaoqi-english-mobile-v2/runtime/mix_audio.py'),
                 str(ROOT / 'templates/xiaoqi-english-mobile-v2/runtime/prepare_delivery_audio.py')], ['assets']),
            ('render', ['output/picture_preview.mp4'], [str(v / 'adu-project'), str(ROOT / 'templates/xiaoqi-english-mobile-v2/runtime/render_episode.py'),
                 str(ROOT / 'tools/adu-source/adu-motion-video-main/scripts/render_project.mjs'), str(ROOT / 'work/layout_v2/limit_render_threads.mjs')], ['stills']),
            ('finish', ['output/final.mp4', 'technical_check.json', 'qa.json', 'visual_review.jpg', 'qa_report.md'],
                 [str(v / 'output/picture_preview.mp4'), str(v / 'output/audio/mix_delivery.wav'), str(v / 'output/edit_plan.json')], ['audio', 'render'])]:
            steps.append(dict(id=ident, command=[py, str(HERE / 'production_tasks.py'), ident, '--episode', str(ep), '--version', version],
                              inputs=list(dict.fromkeys(inputs + deps)), outputs=[str(v / p) for p in outputs], needs=needs))
            if ident == 'render':
                steps[-1]['requires_layout_review'] = True
                steps[-1]['inputs'].append(str(v / 'layout_review.json'))
    recipe = dict(schema=SCHEMA, phase=phase, version=version, source_sha256=job['source_sha256'], steps=steps)
    if preview:
        if phase != 'production':
            raise ValueError('Preview recipes are for production only')
        recipe['preview'] = True
    path = ep / version / 'execution_recipe.json' if preview else ep / 'generated/execution_recipe.json'
    if path.exists() and load(path) != recipe:
        save(ep / 'generated/executor/recipes' / (uuid.uuid4().hex + '.json'), load(path))
    save(path, recipe)
    write_handoff(ep, recipe)
    return dict(status='configured', phase=phase, recipe=str(path), steps=[s['id'] for s in steps])

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['configure', 'run', 'status', 'handoff', 'review-layout'])
    p.add_argument('--episode', required=True)
    p.add_argument('--phase', choices=['analysis', 'production'], default='production')
    p.add_argument('--version', default='generated_video_executor_v001')
    p.add_argument('--recipe'); p.add_argument('--dry-run', action='store_true'); p.add_argument('--through')
    p.add_argument('--preview', action='store_true', help='Version-local recipe/handoff; preserve current episode delivery and status')
    p.add_argument('--reviewer'); p.add_argument('--note')
    a = p.parse_args(); ep = Path(a.episode).resolve()
    if a.command == 'review-layout':
        if not a.reviewer or not a.note:
            raise ValueError('Record actual reviewer and visual observations via --reviewer and --note')
        _, recipe = resolve_recipe(ep, a.recipe)
        v = ep / recipe['version']
        if recipe['phase'] != 'production':
            raise ValueError('Layout review is for production only')
        with exclusive(ep):
            evidence = fingerprint([v / 'stills', v / 'layout_check.json'])
            audit = load(v / 'layout_check.json')
            if audit['errors'] or audit['overflow']:
                raise ValueError('Fix layout in a new version before visual review')
            save(v / 'layout_review.json', dict(visual_inspected=True, reviewer=a.reviewer, observations=a.note,
                                               evidence=evidence, recorded_at=stamp()))
        result = dict(status='layout_review_recorded', next='Resume pipeline run')
    elif a.command == 'configure':
        result = configure(ep, a.phase, a.version, a.preview)
    elif a.command == 'run':
        result = execute(ep, a.recipe, a.dry_run, a.through)
    elif a.command == 'handoff':
        result = write_handoff(ep)
    else:
        _, recipe = resolve_recipe(ep, a.recipe) if a.recipe else (None, {})
        path = (ep / recipe['version'] if recipe.get('preview') else ep / 'generated') / 'handoff.json'
        result = load(path) if path.exists() else dict(status='needs_handoff')
    print(json.dumps(result, ensure_ascii=False))
    return 1 if result.get('status') == 'failed' else 0

if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps(dict(status='failed', error=str(exc)), ensure_ascii=False)); sys.exit(1)

"""Reusable adapters for the existing local Adu/FFmpeg stack; authored JSON supplies content."""
from __future__ import annotations
import argparse, copy, json, math, os, runpy, shutil, subprocess, sys, types
from pathlib import Path
from library import ROOT, child, digest, load, save

HERE = Path(__file__).resolve().parent
SK = Path('C:/Users/19243/.codex/skills/ffmpeg-skill/scripts')
ADU = ROOT / 'tools/adu-source/adu-motion-video-main'
BASE = ROOT / 'templates/xiaoqi-english-mobile-v2'

def run(args, log):
    """Stream full output to disk; no growing captured logs in model context."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('w', encoding='utf8') as f:
        result = subprocess.run(list(map(str, args)), stdout=f, stderr=subprocess.STDOUT, check=False)
    if result.returncode:
        raise RuntimeError('Command exit ' + str(result.returncode) + '; see ' + str(log))

def normalize(source, target, lufs, logs):
    if target.exists():
        return
    args = [sys.executable, SK / 'loudness.py', source, '-I', str(lufs), '--tp', '-2.5',
            '--lra', '11', '--sample-rate', '48000', '-o', target, '--json-brief']
    run(args + ['--dry-run'], logs / (target.parent.name + '_norm_plan.log'))
    run(args, logs / (target.parent.name + '_norm.log'))

def validate(plan, ep):
    profile = plan.get('editProfile', 'legacy')
    if profile not in ('legacy', 'retention_v1'):
        raise ValueError('Unknown editProfile')
    if [plan['width'], plan['height'], plan['fps']] != [1080, 1920, 30]:
        raise ValueError('This layout supports 1080x1920/30 only; measure and author another layout for other canvases')
    job = load(ep / 'episode.json')
    if plan['media']['original']['sha256'] != job['source_sha256']:
        raise ValueError('Wrong original source')
    snapshot = plan['contentSnapshot']
    child(snapshot['path'], ep)
    if digest(snapshot['path']) != snapshot['sha256']:
        raise ValueError('Confirmed content snapshot changed')
    cursor = 0
    for s in plan['segments']:
        kinds = ('original', 'fun', 'readalong', 'film', 'recap', 'outro')
        if s['kind'] not in kinds + (('comment_insight',) if profile == 'retention_v1' else ()):
            raise ValueError('Unsupported scene kind ' + s['kind'])
        n = s['endFrame'] - s['startFrame']
        if not isinstance(n, int) or s['startFrame'] != cursor or n <= 0:
            raise ValueError('Invalid integer frame clock')
        for key, value in [('start', cursor / 30), ('end', s['endFrame'] / 30), ('duration', n / 30)]:
            if abs(s[key] - value) > 1e-5:
                raise ValueError('Incorrect seconds in ' + s['id'])
        cursor += n
        if s['kind'] == 'film' and (s['tailHoldFrames'] != 24 or n != s['sourceFrames'] + 24):
            raise ValueError('Film needs 24 extra frames after real dialogue')
        if s['kind'] == 'film' and (s.get('sourceStartFrame',0) != 0 or s.get('sourceOffset',0) != 0):
            raise ValueError('Prepare a separately trimmed film input; this adapter plays from frame zero')
        if s['kind'] == 'recap' and n != 27:
            raise ValueError('Recap needs 27 frames')
        if s['kind'] == 'readalong':
            if s['scrollFrames'] < 2 or len(s['point']['nativeTrack']) != s['scrollFrames']:
                raise ValueError('Measured real scroll/nativeTrack required')
            stages = s['stages']
            if [x['stage'] for x in stages] != ['english', 'translation', 'explanation', 'example']:
                raise ValueError('Readalong needs four progressive reading stages')
            if not s['scrollFrames'] <= stages[0]['atFrame'] < stages[1]['atFrame'] < stages[2]['atFrame'] < stages[3]['atFrame'] < n:
                raise ValueError('Invalid readalong stage timing')
        if s['kind'] == 'comment_insight':
            stages = s['stages']
            if [x['stage'] for x in stages] not in (['explanation', 'example'], ['expression', 'explanation', 'example']):
                raise ValueError('Insight needs expression/explanation/example stages; two-stage historical plans remain readable')
            times = [x['atFrame'] for x in stages]
            if not all(type(x) is int for x in times) or not 0 < times[0] or times != sorted(set(times)) or times[-1] >= n:
                raise ValueError('Invalid insight stage timing')
            profile_timing = {
                'comments_20261124': ([54, 108, 162], '1.8-second'),
                'comments_20261125': ([48, 96, 144], '1.6-second'),
            }
            if plan.get('timingProfile') in profile_timing:
                expected, label = profile_timing[plan['timingProfile']]
                if [x['stage'] for x in stages] != ['expression', 'explanation', 'example'] or times != expected:
                    raise ValueError(f'Current comment timing needs three reveals at {"/".join(map(str, expected))} frames ({label} intervals)')
            if s.get('variant') not in ('A', 'B') or bool(s.get('hook', '').strip()) != (s['variant'] == 'B'):
                raise ValueError('Variant A has no question hook; variant B requires one')
            if not s.get('insight', '').strip() or any(not s['point'].get(k, '').strip() for k in
                    ('quote', 'translation', 'expression', 'meaning', 'example', 'exampleZh')):
                raise ValueError('Insight must deliver the meaning, explanation and bilingual teaching example')
        if s['kind'] == 'fun' and plan.get('timingProfile') in ('comments_20261124', 'comments_20261125') and n != 69:
            raise ValueError('Current fun-comment timing is 69 frames (2.3 seconds) per screen')
    if cursor != plan['totalFrames'] or abs(cursor / 30 - plan['duration']) > 1e-5:
        raise ValueError('Plan length mismatch')
    originals = [s for s in plan['segments'] if s['kind'] == 'original']
    if len(originals) != 1 or plan['segments'][0]['kind'] != 'original':
        raise ValueError('Exactly one full original playback must come first')
    if originals[0]['sourceFrames'] != originals[0]['endFrame'] or 'captionBox' not in originals[0]:
        raise ValueError('Original needs measured viewport/captionBox and matching sourceFrames')
    if profile == 'retention_v1':
        insights = [s for s in plan['segments'] if s['kind'] == 'comment_insight']
        films = [s for s in plan['segments'] if s['kind'] == 'film']
        insight_index = next((i for i,s in enumerate(plan['segments']) if s['kind']=='comment_insight'), -1)
        placement = plan.get('editorialOverrides', {})
        authorized_fun = (placement.get('allowFunBeforeInsight') is True
                          and bool(placement.get('userInstruction','').strip())
                          and insight_index > 1
                          and all(s['kind']=='fun' for s in plan['segments'][1:insight_index]))
        if not insights or not (insight_index == 1 or authorized_fun):
            raise ValueError('Retention needs confirmed insights immediately after the full original or authorized fun screens')
        if any(s['kind'] in ('readalong', 'recap', 'outro') for s in plan['segments']):
            raise ValueError('Retention has no legacy reading, recap or outro')
        if originals[0].get('hook'):
            raise ValueError('Hooks belong after the original only')
        confirmed = load(snapshot['path'])
        approved = {c['id']: c for c in confirmed.get('candidates', []) if c['selection_status'] == 'approved'}
        taught = set()
        for scene in insights:
            point = scene['point']; ident = point.get('contentPointId')
            if confirmed.get('status') != 'confirmed' or ident not in approved or approved[ident]['expression'] != point['expression']:
                raise ValueError('Bind every expression to a genuinely confirmed content point')
            if ident in taught:
                raise ValueError('Do not repeat the same confirmed content point')
            taught.add(ident)
            if digest(point['frame_path']) != point['frame_sha256']:
                raise ValueError('Comment frame evidence changed')
        for film in films:
            pos = plan['segments'].index(film); before = plan['segments'][pos - 1]
            ident = film['point'].get('contentPointId')
            if (ident not in taught or before['kind'] not in ('comment_insight', 'film') or before['point']['contentPointId'] != ident
                    or film['point'].get('expression') != approved[ident]['expression']
                    or film.get('match') not in ('exact', 'natural_variant')):
                raise ValueError('The optional film must immediately follow and match its confirmed expression')
        for a in plan.get('assets', []):
            if digest(a['source']) != a.get('sha256'):
                raise ValueError('Retention screenshot needs an intact source fingerprint')
        if not plan.get('supplementalComments'):
            raise ValueError('Retention needs authored supplemental teaching drafts')
        for item in plan['supplementalComments']:
            if item.get('pointId') not in approved or not item.get('text', '').strip():
                raise ValueError('Supplemental draft must reference an approved point and contain actual teaching')
    for m in plan['media'].values():
        if not isinstance(m['width'], int) or not isinstance(m['height'], int):
            raise ValueError('Media dimensions must be measured integers')
    for m in plan['media'].values():
        if digest(m['file']) != m['sha256']:
            raise ValueError('Changed media: ' + m['file'])

def common_module(v, output=None):
    mod = types.ModuleType('episode_common')
    values = dict(R=ROOT, G=v, P=v / 'adu-project', OUT=output or v / 'output', LOG=v / 'logs',
                  ADU=ADU, SK=SK, os=os, sys=sys, subprocess=subprocess, json=json, Path=Path, save=save)
    values['run'] = lambda args, name: run(args, values['LOG'] / name)
    mod.__dict__.update(values)
    sys.modules['episode_common'] = mod

def assets(ep, v):
    import av
    from PIL import Image, ImageDraw
    plan = copy.deepcopy(load(v / 'edit_plan.json'))
    validate(plan, ep)
    p, out, logs = v / 'adu-project', v / 'output', v / 'logs'
    for d in (p, out, logs, v / 'audio_source'):
        d.mkdir(parents=True, exist_ok=True)
    for name in ['lib.js', 'main.js', 'style.css']:
        shutil.copyfile(BASE / 'adu-project' / name, p / name)
    shutil.copytree(BASE / 'adu-project/fonts', p / 'fonts', dirs_exist_ok=True)
    shutil.copyfile(HERE.parent / 'assets/readalong-scenes.js', p / 'scenes.js')
    for a in plan.get('assets', []):
        dest = child(p / a['target'], p)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(a['source']) as source:
            im = source.convert('RGB')
            if a.get('crop'):
                im = im.crop(a['crop'])
            for rect in a.get('eraseRects', []):
                ImageDraw.Draw(im).rectangle(rect, fill='white')
            im.save(dest)
    if plan.get('editProfile') == 'retention_v1':
        lines = ['# 补充教学评论草稿', '', '仅供手动使用，尚未发布；基本答案已在视频内兑现', '']
        for item in plan['supplementalComments']:
            lines.extend([item['text'], '', '<!-- pointId: ' + item['pointId'] + ' -->', ''])
        (v / 'supplemental_comments.md').write_text('\n'.join(lines), encoding='utf8')
        cores = [s for s in plan['segments'] if s['kind'] == 'comment_insight']
        core = cores[0]
        save(v / 'content_distribution.json', dict(editProfile='retention_v1', variant=core['variant'],
             contentSnapshot=plan['contentSnapshot'], video=[s['point']['contentPointId'] for s in cores],
             authorComments=[x['pointId'] for x in plan['supplementalComments']],
             standalone=plan.get('standalonePointIds', []), publishStatus='draft_not_published'))
    for s in plan['segments']:
        for point in s.get('points', [s['point']] if 'point' in s else []):
            card = child(p / point['card'], p)
            if not card.is_file():
                raise ValueError('Declare a real screenshot asset for ' + point['key'])
    requests = []
    for s in plan['segments']:
        if s['kind'] == 'original':
            start = s['source_start']
            requests += [(start + n / 30, p / 'frames/original' / f'{n:04d}.jpg') for n in range(s['sourceFrames'])]
        elif s['kind'] == 'readalong':
            a, b = s['point']['scroll']
            requests += [(a + (b - a) * n / (s['scrollFrames'] - 1),
                          p / 'frames' / s['point']['key'] / f'{n:04d}.jpg') for n in range(s['scrollFrames'])]
    requests.sort(key=lambda x: x[0]); idx = 0; mapping = []
    with av.open(plan['media']['original']['file']) as container:
        stream = container.streams.video[0]; stream.thread_count = 2
        for frame in container.decode(stream):
            if idx == len(requests):
                break
            t = float(frame.time)
            if t + 1e-8 < requests[idx][0]:
                continue
            im = frame.to_image()
            while idx < len(requests) and requests[idx][0] <= t + 1e-8:
                target, path = requests[idx]
                path.parent.mkdir(parents=True, exist_ok=True); im.save(path, quality=94)
                mapping.append(dict(target=target, actual=t, path=str(path.relative_to(p)))); idx += 1
    if idx != len(requests):
        raise ValueError('Original source too short for measured frame requests')
    save(v / 'source_frame_map.json', mapping)
    original = plan['media']['original']; original['folder'] = str(v / 'audio_source')
    normalize(original['file'], v / 'audio_source/normalized.wav', -18, logs)
    for ident, m in plan['media'].items():
        if ident == 'original':
            continue
        folder = p / 'media' / ident; folder.mkdir(parents=True, exist_ok=True)
        if not (folder / 'import.json').exists():
            run([sys.executable, ADU / 'scripts/import_talk.py', folder, m['file'], '--fps', '30',
                 '--size', f"{m['width']}x{m['height']}", '--repair-mode', 'off'], logs / (ident + '_import.log'))
        m['folder'] = str(folder)
        m['frames'] = load(folder / 'import.json')['frames']
        for s in plan['segments']:
            if s.get('media') == ident and s['sourceFrames'] > m['frames']:
                raise ValueError('Film source too short')
        normalize(folder / 'voice.wav', folder / 'normalized.wav', -17, logs)
    save(out / 'edit_plan.json', plan)
    (p / 'config.js').write_text('const CONFIG=' + json.dumps(dict(fps=30, end=plan['duration'], race=dict(keys=[0, 1], labels=[]))) + ';\n', encoding='utf8')
    (p / 'timeline.js').write_text('window.EPISODE=' + json.dumps(plan, ensure_ascii=False) + ';window.END=CONFIG.end;window.applySceneLayouts=()=>{};\n', encoding='utf8')
    scripts = ['config', 'lib', 'timeline', 'scenes', 'main']
    (p / 'index.html').write_text('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><link rel="stylesheet" href="style.css"></head><body><div id="stage"><div id="world"></div><div id="fx"></div></div>' + ''.join('<script src="' + n + '.js"></script>' for n in scripts) + '</body></html>', encoding='utf8')
    audio_segments = []
    for s in plan['segments']:
        if s['kind'] in ('original', 'film'):
            audio_segments.append(s)
        elif s['kind'] == 'readalong':
            for stage in s['stages']:
                t = (s['startFrame'] + stage['atFrame']) / 30
                audio_segments.append(dict(id=s['id'] + '_' + stage['stage'], kind='knowledge',
                                           phase='example' if stage['stage'] in ('translation', 'example') else 'meaning_usage',
                                           start=t, end=t + .25, duration=.25))
        elif s['kind'] == 'comment_insight':
            audio_segments.append(dict(s, kind='comment'))
            # A single source-card entry cue; no extra cue at each teaching reveal.
        elif s['kind'] == 'fun':
            audio_segments.append(dict(s, kind='comment'))
        elif s['kind'] == 'outro':
            audio_segments.append(dict(s, kind='transition', role='outro'))
    save(out / 'audio_compile_plan.json', dict(plan, segments=audio_segments))

def stills(ep, v):
    plan = load(v / 'output/edit_plan.json'); times = []
    for s in plan['segments']:
        times.extend([s['start'], s['start'] + min(.4, s['duration'] / 2), s['end'] - 1 / 30])
        if s['kind'] in ('readalong', 'comment_insight'):
            times.extend((s['startFrame'] + stage['atFrame'] + 8) / 30 for stage in s['stages']
                         if stage['atFrame'] + 8 < s['endFrame'] - s['startFrame'])
    folder = v / 'stills'
    if folder.exists():
        # Official renderer refuses an existing destination; retain prior failed attempt.
        folder.rename(v / ('stills_interrupted_' + __import__('uuid').uuid4().hex[:8]))
    run(['node', ADU / 'scripts/render_project.mjs', v / 'adu-project/index.html', '--stills-dir', folder,
         '--times', ','.join(map(str, sorted(set(times)))), '--width', '1080', '--height', '1920', '--fps', '30'], v / 'logs/stills.log')
    run(['node', HERE / 'audit_executor_layout.mjs', ROOT, v], v / 'logs/layout_check.log')
    save(v / 'static_review.json', dict(status='generated_pending_visual_review', times=sorted(set(times)), directory=str(folder)))

def audio(ep, v):
    # Isolate the mixer's input plan: never temporarily replace the picture plan on disk.
    isolated = v / '.executor_audio'
    out = isolated / 'output'; out.mkdir(parents=True, exist_ok=True)
    save(out / 'edit_plan.json', load(v / 'output/audio_compile_plan.json'))
    ap = dict(musicFile=str(ROOT / 'text3/10月20日 (1).mp3'), musicSourceOffset=.6,
              sfxSource=str(ROOT / 'text3/干净音效整理.mp3'), mastering=dict(targetLufs=-16, truePeakCeilingDbtp=-1.8))
    # Resume an interrupted mixer without resetting completed stem metadata.
    if not (out / 'audio_plan.json').exists():
        save(out / 'audio_plan.json', ap)
    (isolated / 'logs').mkdir(exist_ok=True)
    common_module(isolated)
    runpy.run_path(str(BASE / 'runtime/mix_audio.py'), run_name='__main__')
    runpy.run_path(str(BASE / 'runtime/prepare_delivery_audio.py'), run_name='__main__')
    target = v / 'output/audio/mix_delivery.wav'; target.parent.mkdir(parents=True, exist_ok=True)
    # The old fixed -0.4dB trim can push short mixes below -18 LUFS. Measure and
    # master this delivery separately, reserving AAC headroom without relaxing QA.
    if not target.exists():
        args = [sys.executable, SK / 'loudness.py', out / 'audio/mix_delivery.wav', '-I', '-16',
                '--tp', '-2.3', '--lra', '11', '--sample-rate', '48000', '-o', target, '--json-brief']
        run(args + ['--dry-run'], v / 'logs/delivery_master_plan.log')
        run(args, v / 'logs/delivery_master.log')

def render(ep, v):
    common_module(v)
    runpy.run_path(str(BASE / 'runtime/render_episode.py'), run_name='__main__')

def encoded_review(v):
    import av, cv2, numpy as np
    from PIL import Image, ImageDraw
    plan = load(v / 'output/edit_plan.json'); segments = plan['segments']
    cards, holds, recaps, black, samples = {}, {}, {}, [], []
    refs, previous, si, count = {}, {}, 0, 0
    sample_frames = {s['startFrame'] for s in segments}
    sample_frames |= {s['startFrame'] + min(10, (s['endFrame'] - s['startFrame']) // 2) for s in segments}
    sample_frames |= {min(s['endFrame'] - 1, s['startFrame'] + stage['atFrame'] + 8)
                      for s in segments if s['kind'] in ('readalong', 'comment_insight') for stage in s['stages']}
    sample_frames |= {s['endFrame'] - 1 for s in segments}
    def corr(a, b):
        return float(cv2.matchTemplate(a.astype('float32'), b.astype('float32'), cv2.TM_CCOEFF_NORMED)[0, 0])
    with av.open(str(v / 'output/final.mp4')) as c:
        stream = c.streams.video[0]
        if (stream.width, stream.height, float(stream.average_rate)) != (1080, 1920, 30):
            raise ValueError('Encoded geometry mismatch')
        for i, f in enumerate(c.decode(stream)):
            while si + 1 < len(segments) and i >= segments[si]['endFrame']:
                si += 1
            s = segments[si]; rgb = f.to_ndarray(format='rgb24'); gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
            small = cv2.resize(gray, (270, 480))
            if gray.max() < 24:
                black.append(i)
            if i in sample_frames:
                image = Image.fromarray(rgb); image.thumbnail((270, 480)); samples.append((i, s['id'], image))
            if s['kind'] in ('fun', 'film', 'comment_insight') or (s['kind'] == 'readalong' and i >= s['startFrame'] + s['scrollFrames']):
                for point in s.get('points', [s['point']] if 'point' in s else []):
                    key = point['card']; ref = refs.setdefault(key, cv2.imread(str(v / 'adu-project' / key), 0))
                    if ref is None:
                        raise ValueError('Missing card reference')
                    h, w = ref.shape; x, y, k = point['cardX'], point['cardY'], point['cardScale']
                    crop = gray[y:y + round(h*k), x:x + round(w*k)]
                    score = corr(cv2.resize(crop, (w, h)), ref)
                    cards.setdefault(s['id'] + ':' + point['key'], []).append(score)
            if s['kind'] == 'film':
                if i == s['startFrame'] + s['sourceFrames'] - 1:
                    previous[s['id']] = small
                elif i >= s['startFrame'] + s['sourceFrames']:
                    holds.setdefault(s['id'], []).append(corr(small, previous[s['id']]))
            if s['kind'] == 'recap':
                previous.setdefault(s['id'], small)
                recaps.setdefault(s['id'], []).append(corr(small, previous[s['id']]))
            count += 1
    if count != plan['totalFrames'] or black:
        raise ValueError('Frame count mismatch or all-black frames')
    if any(min(values) < .97 for values in cards.values()):
        raise ValueError('Persistent source card check failed')
    if any(len(values) != 24 or min(values) < .995 for values in holds.values()):
        raise ValueError('Film hold check failed')
    if len(holds) != sum(s['kind'] == 'film' for s in segments):
        raise ValueError('Missing encoded film hold')
    if any(len(values) != 27 or min(values) < .985 for values in recaps.values()):
        raise ValueError('Recap frame check failed')
    sheet = Image.new('RGB', (1080, math.ceil(len(samples) / 4) * 505), '#222')
    draw = ImageDraw.Draw(sheet)
    for j, (frame, ident, im) in enumerate(samples):
        x, y = j % 4 * 270, j // 4 * 505; sheet.paste(im, (x, y)); draw.text((x + 3, y + 481), str(frame) + ' ' + ident, fill='white')
    sheet.save(v / 'visual_review.jpg', quality=94)
    return dict(status='passed_technical_pending_human_review', frames=count, duration=count / 30,
                full_decode=True, all_black_frames=black,
                cards={k: dict(frames=len(a), min_correlation=min(a)) for k, a in cards.items()},
                film_holds={k: len(a) for k, a in holds.items()}, recaps={k: len(a) for k, a in recaps.items()},
                film_hold_check='passed' if holds else 'not_applicable',
                recap_check='passed' if recaps else 'not_applicable',
                human_listening=False, visual_review='pending', mobile_verified=False)

def finish(ep, v):
    out = v / 'output'; logs = v / 'logs'
    video = out / 'final.mp4'
    if not video.exists():
        args = [sys.executable, SK / 'audio.py', out / 'picture_preview.mp4', '--replace',
                out / 'audio/mix_delivery.wav', '-o', video, '--json-brief']
        run(args + ['--dry-run'], logs / 'mux_plan.log'); run(args, logs / 'mux.log')
    # Keep machine-readable tool results on disk, never print them into the chat.
    raw = logs / 'technical_check.raw.json'
    with raw.open('w', encoding='utf8') as so, (logs / 'technical_check.stderr').open('w', encoding='utf8') as se:
        subprocess.run([sys.executable, str(SK / 'check.py'), str(video), '--platform', 'custom',
                        '--lufs', '-16', '--tp', '-1.8', '--content', '--json'], stdout=so, stderr=se, check=True)
    tech = load(raw)
    if tech['failed']:
        raise ValueError('Technical check failed; see ' + str(raw))
    save(v / 'technical_check.json', tech)
    qa = encoded_review(v); qa['video_sha256'] = digest(video); save(v / 'qa.json', qa)
    warnings = [x for x in tech.get('checks', []) if x['status'] == 'WARN']
    (v / 'qa_report.md').write_text('# 技术检查与待审事项\n\n'
        + f"1080×1920 / 30fps / {qa['frames']}帧 / {qa['duration']:.3f}秒\n\n"
        + '实际 MP4 完整解码与来源卡检查通过\n'
        + '影视24帧：' + qa['film_hold_check'] + '；清单27帧：' + qa['recap_check'] + '\n'
        + 'Look: visual_review.jpg（自动抽帧，尚待查看）\n\n'
        + '人工试听、视觉验收与手机实播尚未核验；本报告不代表用户验收，不自动标记素材库完成\n\n'
        + 'WARN：' + json.dumps(warnings, ensure_ascii=False) + '\n', encoding='utf8')

def analysis(ep, phase, version):
    job = load(ep / 'episode.json')
    script = ROOT / 'templates' / job['template'] / 'runtime/analyze_media.py'
    cache = ep / 'generated/executor_analysis' / version
    # Bind the proven analyzer to a new cache namespace without changing the frozen template.
    source = script.read_text(encoding='utf8')
    old = "G=Path(os.environ['XIAOQI_EPISODE_ROOT'])/'generated'"
    if old not in source:
        raise ValueError('Analyzer binding changed; inspect adapter before reuse')
    source = source.replace(old, 'G=Path(' + repr(str(cache)) + ')')
    bound = cache / 'runtime/analyze_media.py'; bound.parent.mkdir(parents=True, exist_ok=True)
    bound.write_text(source, encoding='utf8')
    sys.argv = [str(bound), phase]; runpy.run_path(str(bound), run_name='__main__')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('task', choices=['assets', 'stills', 'audio', 'render', 'finish', 'analysis'])
    p.add_argument('--episode', required=True); p.add_argument('--version', default='generated_video_executor_v001')
    p.add_argument('--phase', choices=['inspect', 'recognize'])
    a = p.parse_args(); ep = Path(a.episode).resolve(); v = child(ep / a.version, ep)
    if a.task == 'analysis':
        analysis(ep, a.phase, a.version)
    else:
        globals()[a.task](ep, v)

if __name__ == '__main__':
    main()

"""Build a local before/after portfolio demo from a completed episode; no model calls."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--episode', default='episodes/20261126_112045_397019_c42538071417')
    parser.add_argument('--skill', type=Path, default=Path.home() / '.codex/skills/ffmpeg-skill')
    parser.add_argument('--version', default='portfolio_v001')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    ep = (ROOT / args.episode).resolve()
    if not ep.is_relative_to(ROOT / 'episodes'):
        raise ValueError('Episode must be inside this workspace episodes directory')
    if Path(args.version).name != args.version or args.version in ('.', '..'):
        raise ValueError('Version must be one directory name')
    job = json.loads((ep / 'episode.json').read_text(encoding='utf-8-sig'))
    if job['status'] != 'completed':
        raise ValueError('Choose an already completed episode')
    source, final = Path(job['input_path']), Path(job['output']['path'])
    version = final.parents[1]
    edit = json.loads((version / 'edit_plan.json').read_text(encoding='utf-8-sig'))
    original = next(s for s in edit['segments'] if s['kind'] == 'original')
    before_duration = original['sourceFrames'] / edit['fps']
    duration = before_duration + edit['totalFrames'] / edit['fps']
    if not 30 <= duration <= 60:
        raise ValueError('Selected full before/after sequence does not fit 30–60 seconds')
    out = ep / args.version
    work = ep / 'work' / args.version
    out.mkdir(exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    for name, src, expected in [('01_original_recording.mp4', source, job['source_sha256']),
                                ('02_completed_video.mp4', final, job['output']['sha256'])]:
        if digest(src) != expected:
            raise ValueError(f'Source hash changed: {src}')
        dest = out / name
        if dest.exists():
            if digest(dest) != expected:
                raise ValueError(f'Existing copy differs: {dest}; use a new version')
        elif not args.dry_run:
            shutil.copy2(src, dest)

    # Typography-only side labels: central portrait video stays unobstructed
    from PIL import Image, ImageDraw, ImageFont
    font_path = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts/msyh.ttc'
    if not font_path.exists():
        raise FileNotFoundError('Set a CJK font path in this script for non-Windows use')
    for name, title, subtitle, lines in [
        ('before', '原始录屏', 'BEFORE', ['故事段 · 正常速度', '保留真实画面', '尚未加入中文与讲解']),
        ('after', '自动剪辑成片', 'AFTER', ['完整成片 · 正常速度', '中英字幕与评论讲解', '影视例句与配乐混音'])]:
        img = Image.new('RGBA', (1920, 1080), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.text((70, 135), 'CODEX × LOCAL TOOLS', font=ImageFont.truetype(str(font_path), 25), fill='#b4a579')
        draw.text((70, 210), title, font=ImageFont.truetype(str(font_path), 46), fill='white')
        draw.text((70, 280), subtitle, font=ImageFont.truetype(str(font_path), 28), fill='#d9b86d')
        for i, line in enumerate(lines):
            draw.text((70, 410 + i * 58), line, font=ImageFont.truetype(str(font_path), 30), fill='#ddd9d0')
        draw.text((1370, 770), '分析 → 人工确认', font=ImageFont.truetype(str(font_path), 29), fill='#ddd9d0')
        draw.text((1370, 825), '剪辑计划 → 双语字幕', font=ImageFont.truetype(str(font_path), 29), fill='#ddd9d0')
        draw.text((1370, 880), 'Adu 渲染 → FFmpeg', font=ImageFont.truetype(str(font_path), 29), fill='#ddd9d0')
        draw.text((1370, 975), '真实文件效果演示 / 非实时运行', font=ImageFont.truetype(str(font_path), 23), fill='#aaa69d')
        img.save(work / f'{name}.png')
    project = dict(output=str(out / '03_before_after_demo.mp4'),
                   frame=dict(aspect='16:9', width=1920, height=1080, fps=30, fit='pad'),
                   transition=dict(type='none', duration=0),
                   clips=[dict(src=str(source), **{'in': original['source_start'], 'out': original['source_start'] + before_duration}), dict(src=str(final))],
                   overlays=[dict(image=str(work / 'before.png'), position='0,0', start=0, end=before_duration - .001),
                             dict(image=str(work / 'after.png'), position='0,0', start=before_duration)],
                   check=dict(platform='custom'))
    project_path = work / 'project.json'
    project_path.write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding='utf8')
    env = os.environ.copy()
    ffbin = ROOT / 'tools/ffmpeg9/ffmpeg-9.0.2-essentials_build/bin'
    if ffbin.exists():
        env['PATH'] = str(ffbin) + os.pathsep + env.get('PATH', '')
    env.update(PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
    command = [sys.executable, str(args.skill / 'scripts/render.py'), str(project_path), '--work', str(work / 'render'), '--json-brief', '--fast']
    if args.dry_run:
        command.append('--dry-run')
    with (work / ('dry_run.log' if args.dry_run else 'render.log')).open('w', encoding='utf8') as log:
        subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    if not args.dry_run:
        evidence = dict(episode=job['id'], version=version.name, original=dict(file='01_original_recording.mp4', sha256=digest(source)),
                        completed=dict(file='02_completed_video.mp4', sha256=digest(final)),
                        demo=dict(file='03_before_after_demo.mp4', sha256=digest(out / '03_before_after_demo.mp4'), expected_seconds=duration,
                                  before_source_start=original['source_start'], before_seconds=before_duration, after='complete video', speed=1),
                        original_qa=str(version / 'qa.json'), renderer='Adu + FFmpeg; Remotion not used',
                        human_listening=False, mobile_verified=False)
        (out / 'pair_evidence.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
        shutil.copy2(ROOT / 'README.md', out / 'README.md')
    print(json.dumps(dict(status='planned' if args.dry_run else 'rendered', output=str(out), seconds=duration), ensure_ascii=False))


if __name__ == '__main__':
    main()

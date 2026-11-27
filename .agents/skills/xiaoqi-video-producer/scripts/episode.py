"""Thin path/plan bindings for frozen, proven Adu components; no new renderer or ASR."""
from __future__ import annotations
import argparse,json,os,shutil,subprocess,sys
from pathlib import Path
from library import ROOT,load,save,digest,child

def context(episode):
 ep=Path(episode).resolve();job=load(ep/'episode.json');root=ROOT;t=root/'templates'/job['template'];profile=load(t/'template.json')
 if digest(job['input_path'])!=job['source_sha256']:raise ValueError('Episode input snapshot changed')
 env=os.environ.copy();env.update(XIAOQI_WORKSPACE_ROOT=str(root),XIAOQI_EPISODE_ROOT=str(ep),XIAOQI_SOURCE=job['input_path'],XIAOQI_FILM_DIR=str(ep/'影视素材'),PYTHONUTF8='1',PYTHONIOENCODING='utf8',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',PATH=str(root/'tools/ffmpeg9/ffmpeg-9.0.2-essentials_build/bin')+os.pathsep+env['PATH'])
 return ep,job,t,profile,env
def integrity(t):
 changed=[n for n,h in load(t/'fingerprints.json').items() if not (t/n).is_file() or digest(t/n)!=h]
 if changed:raise ValueError('Frozen template fingerprint changed: '+str(changed))
def initialize(episode):
 ep,j,t,profile,env=context(episode);integrity(t);g=ep/'generated_video';p=g/'adu-project';work=g/'work';work.mkdir(parents=True,exist_ok=True)
 if (g/'output/render_parts/source_identity.json').exists():return dict(action='existing_frozen_episode',episode=str(ep))
 for f in (t/'adu-project').rglob('*'):
  if not f.is_file():continue
  dest=p/f.relative_to(t/'adu-project');dest.parent.mkdir(parents=True,exist_ok=True)
  if not dest.exists():shutil.copy2(f,dest)
 common=(t/'runtime/episode_common.py').read_text(encoding='utf8')
 common=common.replace("R=Path(__file__).resolve().parents[3];G=R/'text6/generated_video'",f'R=Path({str(ROOT)!r});G=Path({str(g)!r})')
 (work/'episode_common.py').write_text(common,encoding='utf8')
 for name in ['render_episode.py','mix_audio.py','prepare_delivery_audio.py','finish_video.py']:
  (work/name).write_text('import runpy\nrunpy.run_path('+repr(str(t/'runtime'/name))+',run_name="__main__")\n',encoding='utf8')
 for name in ['audit_layout.mjs','audit_captions.mjs']:shutil.copy2(t/'runtime'/name,work/name)
 guard=g/'logs/baseline_fingerprints.json'
 if not guard.exists():save(guard,{str(f):dict(bytes=f.stat().st_size,sha256=digest(f)) for f in [Path(j['input_path']),*(t/'adu-project').glob('*.*'),t/'template.json']})
 save(g/'template_binding.json',dict(template=profile['id'],version=profile['version'],frozen_template=str(t),episode=str(ep),source_sha256=j['source_sha256']))
 return dict(action='initialized',episode=str(ep),template=profile['id'])
def run(ep,args,env,name):
 logs=ep/'generated_video/logs';logs.mkdir(parents=True,exist_ok=True);args=list(map(str,args));r=subprocess.run(args,env=env,capture_output=True,text=True,encoding='utf8',errors='replace');save(logs/(name+'.json'),dict(args=args,exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr))
 if r.returncode:raise ValueError(name+' failed; results retained: '+r.stderr[-1500:]+' '+r.stdout[-500:])
 print(json.dumps(dict(step=name,exit_code=0,log=str(logs/(name+'.json'))),ensure_ascii=False),flush=True)
def bind(episode,plan_file):
 ep,j,t,profile,env=context(episode);initialize(ep);g=ep/'generated_video';p=g/'adu-project'
 if (g/'output/render_parts/source_identity.json').exists():raise ValueError('Rendered composition frozen; create a new version, never change old parts')
 plan=load(plan_file);d=profile['delivery']
 if [plan['width'],plan['height'],plan['fps']]!=[d['width'],d['height'],d['fps']]:raise ValueError('Plan canvas differs from selected template; re-layout explicitly')
 if plan['media']['original']['sha256']!=j['source_sha256'] or digest(plan['media']['original']['file'])!=j['source_sha256']:raise ValueError('Plan points to a different original recording')
 cursor=0
 for s in plan['segments']:
  if s['startFrame']!=cursor or s['endFrame']<=cursor or abs(s['start']-cursor/plan['fps'])>1e-5 or abs(s['end']-s['endFrame']/plan['fps'])>1e-5 or abs(s['duration']-(s['endFrame']-cursor)/plan['fps'])>1e-5:raise ValueError('Non-contiguous frame clock: '+s['id'])
  cursor=s['endFrame']
  if s.get('anchor') and not (p/plan['anchors'][s['anchor']]['path']).is_file():raise ValueError('Missing real source card: '+s['anchor'])
 if cursor!=plan['totalFrames'] or abs(plan['duration']-cursor/plan['fps'])>1e-5:raise ValueError('Plan length mismatch')
 for ident,m in plan['media'].items():
  if digest(m['file'])!=m['sha256']:raise ValueError('Media identity mismatch '+ident)
  if not (Path(m['folder'])/'talk/clip_000/f_00001.jpg').is_file():raise ValueError('Import real media with official import_talk.py before bind: '+ident)
 save(g/'edit_plan.json',plan);save(g/'output/edit_plan.json',plan)
 (p/'timeline.js').write_text('window.EPISODE='+json.dumps(plan,ensure_ascii=False)+';\n',encoding='utf8')
 (p/'config.js').write_text('window.CONFIG='+json.dumps(dict(end=plan['duration'],width=plan['width'],height=plan['height'],fps=plan['fps'],demo=False,race=dict(keys=[0,plan['duration']],labels=['',''])))+';\n',encoding='utf8')
 audio=dict(schema='xiaoqi-episode-audio/template-1',status='needs_compilation',musicFile=str(ROOT/profile['audio']['music']),musicSourceOffset=.6,sfxSource=str(ROOT/profile['audio']['sfx']),mastering=dict(targetLufs=d['lufs'],truePeakCeilingDbtp=d['true_peak']),duckDb=profile['audio']['duck_db'],duckRampSeconds=.18)
 save(g/'audio_plan.json',audio);save(g/'output/audio_plan.json',audio);return dict(action='bound',frames=cursor,duration=plan['duration'])
def publish_entry(episode, command, copy=None, version=None, review=None):
 sys.path.insert(0,str(ROOT/'.agents/skills/xiaoqi-publish-pack/scripts'))
 import publish_pack as publishing
 if command=='publish-prepare':return publishing.prepare(episode)
 if command=='publish-build':
  if not copy:raise ValueError('publish-build requires --copy authored by Codex')
  return publishing.build(episode,copy)
 if command=='publish-finalize':
  if not version or not review:raise ValueError('publish-finalize requires --version and --review')
  return publishing.finalize(episode,version,review)
 path=Path(episode)/'generated/publish_state.json'
 return load(path) if path.exists() else dict(status='not_started')

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['init','inspect','recognize','films','bind','render','publish-prepare','publish-build','publish-finalize','publish-status']);p.add_argument('--episode',required=True);p.add_argument('--plan');p.add_argument('--copy');p.add_argument('--version');p.add_argument('--review');a=p.parse_args()
 ep,j,t,profile,env=context(a.episode);integrity(t);py=ROOT/'tools/content-director-env/Scripts/python.exe'
 if a.command.startswith('publish-'):print(json.dumps(publish_entry(ep,a.command,a.copy,a.version,a.review),ensure_ascii=False));return
 if a.command=='init':print(json.dumps(initialize(ep),ensure_ascii=False));return
 if a.command=='bind':
  if not a.plan:raise ValueError('bind requires --plan with real, reviewed episode data')
  print(json.dumps(bind(ep,a.plan),ensure_ascii=False));return
 if a.command in ('inspect','recognize'):
  identity=ep/'generated/analysis/source_identity.json'
  if a.command=='inspect' and identity.exists() and load(identity)['sha256']==j['source_sha256'] and (ep/'generated/analysis/frames.json').is_file():print('{"action":"cached_inspection"}');return
  run(ep,[py,t/'runtime/analyze_media.py',a.command],env,a.command);return
 if a.command=='films':
  if not any(p.is_file() and p.suffix.lower() in ('.mp4','.mov','.mkv','.m4v') for p in (ep/'影视素材').iterdir()):print('{"action":"awaiting_films"}');return
  run(ep,[py,t/'runtime/inspect_films.py'],env,'films');return
 g=ep/'generated_video';work=g/'work'
 if not (g/'output/edit_plan.json').exists():raise ValueError('Analyze/review content, verify films and bind actual plan before render')
 if (g/'output/final.mp4').is_file():
  publication=(publish_entry(ep,'publish-prepare') if (g/'qa_report.md').exists() else dict(status='needs_video_qa')) if load(ROOT/'video_library.json').get('publish_pack',{}).get('enabled',False) else dict(status='disabled_by_user')
  print(json.dumps(dict(action='already_rendered',video=str(g/'output/final.mp4'),publication=publication,next='Complete missing QA or publish pack; never re-render the successful MP4'),ensure_ascii=False));return
 for name in ['audit_layout.mjs','audit_captions.mjs']:run(ep,['node',work/name],env,name)
 # The general audit is the saved text/film layout; caption_frame_audit is separate.
 shutil.copyfile(g/'logs/layout_general_audit.json',g/'logs/layout_audit.json')
 for name in ['mix_audio.py','prepare_delivery_audio.py','render_episode.py','finish_video.py']:run(ep,[py,work/name],env,name)
 print(json.dumps(dict(action='rendered',video=str(g/'output/final.mp4'),next='Inspect actual frames, write QA and run publish-prepare; Codex authors and visually finalizes the publish pack; record technical completion separately'),ensure_ascii=False))
if __name__=='__main__':
 try:main()
 except (ValueError,OSError,KeyError) as e:print(json.dumps(dict(error=str(e)),ensure_ascii=False),file=sys.stderr);sys.exit(1)

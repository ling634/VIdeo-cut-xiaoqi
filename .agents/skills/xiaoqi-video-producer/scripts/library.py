"""One active episode, SHA256 deduplication, atomic JSON history; no media mutation."""
from __future__ import annotations
import argparse,contextlib,hashlib,json,os,shutil,subprocess,sys,uuid
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
STAGES={'claimed','analyzing','awaiting_review','awaiting_films','editing','failed','completed'}
def now():return datetime.now(timezone.utc).isoformat()
def digest(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p,data):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp')
 try:
  with tmp.open('x',encoding='utf8') as f:json.dump(data,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
  os.replace(tmp,p)
 finally:
  if tmp.exists():tmp.unlink()
def child(p,root):
 p=Path(p).resolve();root=Path(root).resolve()
 if not p.is_relative_to(root) or p==root:raise ValueError('Expected a file/subdirectory inside '+str(root))
 return p
class Library:
 def __init__(self,config):
  self.config_path=Path(config).resolve();self.root=self.config_path.parent;self.config=load(config)
  if self.config.get('schema')!='xiaoqi-video-library-config/1':raise ValueError('Unknown library config schema')
  self.source=self.path(self.config['source_dir']);self.episodes=self.path(self.config['episodes_dir']);self.history=self.path(self.config['history_file'])
 def path(self,v):return (self.root/Path(v)).resolve()
 def state(self):
  s=load(self.history) if self.history.exists() else dict(schema='xiaoqi-video-library-history/1',active_job=None,jobs=[])
  if s.get('schema')!='xiaoqi-video-library-history/1' or not isinstance(s.get('jobs'),list):raise ValueError('Invalid history; preserved rather than reset')
  return s
 @contextlib.contextmanager
 def transaction(self):
  self.history.parent.mkdir(parents=True,exist_ok=True);lock=self.history.with_suffix('.lock')
  try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
  except FileExistsError:raise ValueError('History is busy: '+str(lock)+'; inspect its owner before clearing a stale lock')
  try:
   with os.fdopen(fd,'w') as f:f.write(str(os.getpid()))
   s=self.state();yield s;save(self.history,s)
  finally:lock.unlink(missing_ok=True)
 def active(self,s):
  job=next((j for j in s['jobs'] if j['id']==s.get('active_job')),None)
  if s.get('active_job') and job is None:raise ValueError('History active_job has no matching job')
  return job
 def scan(self,s=None):
  s=s or self.state();done={h for j in s['jobs'] if j['status']=='completed' for h in [j['source_sha256'],*j.get('additional_source_sha256',[])]};active=self.active(s);rows=[]
  if not self.source.is_dir():raise ValueError('Source folder not found: '+str(self.source))
  for f in sorted((p for p in self.source.iterdir() if p.is_file() and p.suffix.casefold() in self.config['extensions']),key=lambda p:(p.name.casefold(),p.name)):
   h=digest(f);rows.append(dict(path=str(f),name=f.name,bytes=f.stat().st_size,sha256=h,status='completed' if h in done else 'active' if active and active['source_sha256']==h else 'pending'))
  return dict(source_dir=str(self.source),active_job=active,files=rows)
 def write_job(self,job):
  job['updated_at']=now();save(Path(job['episode_dir'])/'episode.json',job)
  # Keep the short handoff current at claim/wait/retry/completion, without
  # making an auxiliary summary failure corrupt the library transaction.
  try:
   from pipeline import write_handoff
   ep=Path(job['episode_dir']);p=ep/'generated/handoff.json';old=load(p) if p.exists() else {}
   recipe=load(ep/'generated/execution_recipe.json') if (ep/'generated/execution_recipe.json').exists() else None
   write_handoff(ep,recipe,old.get('steps',[]))
  except (ValueError,OSError,KeyError,ImportError) as exc:
   save(Path(job['episode_dir'])/'generated/handoff_error.json',dict(error=str(exc),at=now()))
 def claim(self,source=None,redo=False):
  if redo and not source:raise ValueError('--redo requires --source; never replay an unspecified completed file')
  with self.transaction() as s:
   active=self.active(s)
   if active:
    if source and digest(self.path(source))!=active['source_sha256']:raise ValueError('One episode is already active: '+active['episode_dir'])
    if redo:raise ValueError('An episode is already active; finish or explicitly release it before a redo')
    if digest(active['input_path'])!=active['source_sha256']:raise ValueError('Active input snapshot changed; keep analysis and inspect this episode')
    if active['status']=='failed':active['status']='claimed';active['retry_count']+=1;active['events'].append(dict(at=now(),stage='claimed',note='Retry failed episode in the same directory; reuse valid evidence'))
    self.write_job(active);return dict(action='resume',job=active)
   # Technical completion must not silently skip an unfinished publishing delivery.
   if not source and not redo and self.config.get('publish_pack',{}).get('enabled',False):
    for previous in reversed(s['jobs']):
     if previous['status']!='completed':continue
     pending=Path(previous['episode_dir'])/'generated/publish_state.json'
     publication=load(pending) if pending.exists() else {}
     if not (previous.get('publish_required') or publication.get('required')):continue
     if publication.get('status')=='complete' and publication.get('video_sha256')==previous.get('output',{}).get('sha256'):
      proof=Path(publication.get('manifest',''))
      if proof.is_file() and digest(proof)==publication.get('manifest_sha256'):continue
     if digest(previous['input_path'])!=previous['source_sha256']:raise ValueError('Pending publish episode input changed')
     return dict(action='resume_publish_pack',job=previous,next='Use xiaoqi-publish-pack; preserve existing final MP4')
   done={h for j in s['jobs'] if j['status']=='completed' for h in [j['source_sha256'],*j.get('additional_source_sha256',[])]}
   if source:
    p=self.path(source)
    if not p.is_file() or p.suffix.casefold() not in self.config['extensions']:raise ValueError('Source must be a supported real video')
    h=digest(p)
    if h in done and not redo:raise ValueError('This SHA256 already completed; use --source PATH --redo to re-edit')
   else:
    row=next((r for r in self.scan(s)['files'] if r['sha256'] not in done),None)
    if row is None:return dict(action='empty',message='No unprocessed recordings',job=None)
    p=Path(row['path']);h=row['sha256']
   ident=datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'_'+h[:12];ep=child(self.episodes/ident,self.episodes);ep.mkdir(parents=True,exist_ok=False)
   for folder in ['input','影视素材','generated','generated_video/logs','generated_video/output']:(ep/folder).mkdir(parents=True,exist_ok=True)
   snapshot=ep/'input'/p.name;shutil.copy2(p,snapshot)
   if digest(snapshot)!=h or digest(p)!=h:raise ValueError('Source changed while copying; original untouched, incomplete directory retained: '+str(ep))
   job=dict(id=ident,episode_dir=str(ep),source_path=str(p),source_name=p.name,source_sha256=h,input_path=str(snapshot),template=self.config['default_template'],status='claimed',retry_count=0,redo=redo,created_at=now(),events=[dict(at=now(),stage='claimed',note='Explicit re-edit' if redo else 'Filename order, SHA256 not completed')])
   job['publish_required']=self.config.get('publish_pack',{}).get('enabled',False)
   self.write_job(job);s['jobs'].append(job);s['active_job']=ident;return dict(action='claimed',job=job)
 def stage(self,status,note):
  if status not in STAGES-{'completed'}:raise ValueError('Use complete for verified completion')
  with self.transaction() as s:
   j=self.active(s)
   if not j:raise ValueError('No active episode')
   j['status']=status;j['events'].append(dict(at=now(),stage=status,note=note));self.write_job(j);return j
 def release(self,note):
  with self.transaction() as s:
   j=self.active(s)
   if not j:raise ValueError('No active episode')
   j['status']='failed';j['events'].append(dict(at=now(),stage='failed',note=note));self.write_job(j);s['active_job']=None;return j
 def complete(self,video,qa):
  with self.transaction() as s:
   j=self.active(s)
   if not j:raise ValueError('No active episode')
   ep=Path(j['episode_dir']);video=child(self.path(video),ep);qa=child(self.path(qa),ep)
   if not video.is_file() or video.suffix.casefold()!='.mp4' or not qa.is_file() or not qa.stat().st_size:raise ValueError('Need a new episode MP4 and nonempty QA report')
   if digest(j['input_path'])!=j['source_sha256']:raise ValueError('Input snapshot fingerprint mismatch')
   # Versioned executor outputs carry their own plan; avoid binding a new MP4
   # to an unrelated canonical/older-version plan. Preserve the legacy fallback.
   adjacent=video.parent/'edit_plan.json'
   plan=load(adjacent if adjacent.is_file() else ep/'generated_video/output/edit_plan.json')
   if plan['media']['original']['sha256']!=j['source_sha256']:raise ValueError('Output plan belongs to another source; not marked completed')
   logs=ep/'generated_video/logs';logs.mkdir(parents=True,exist_ok=True);env=os.environ.copy();env.update(PATH=str(self.path(self.config['ffmpeg_bin']))+os.pathsep+env['PATH'],PYTHONUTF8='1',PYTHONIOENCODING='utf8')
   scripts=self.path(self.config['ffmpeg_skill']);py=self.path(self.config['python']);results={};profile=load(self.path(self.config['template_dir'])/j['template']/'template.json')['delivery']
   for name,args in [('probe',[scripts/'probe.py',video,'--json']),('check',[scripts/'check.py',video,'--platform','custom','--lufs',str(profile['lufs']),'--tp',str(profile['true_peak']),'--content','--json'])]:
    cmd=list(map(str,[py,*args]));r=subprocess.run(cmd,capture_output=True,text=True,encoding='utf8',errors='replace',env=env);save(logs/f'library_complete_{name}.json',dict(args=cmd,exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr))
    if r.returncode:raise ValueError('Completion '+name+' failed; not marked completed: '+r.stderr[-1000:])
    results[name]=json.loads(r.stdout)
   p=results['probe'];check=results['check']
   if not p.get('video') or not p.get('audio') or p.get('duration',0)<=0 or not check.get('ok') or check.get('failed')!=0:raise ValueError('Technical QA failed; not marked completed')
   v=p['video']
   if [v['width'],v['height'],round(v['fps'],6),int(v['nb_frames'])]!=[plan['width'],plan['height'],plan['fps'],plan['totalFrames']]:raise ValueError('Rendered video does not match its episode plan')
   j.update(status='completed',completed_at=now(),output=dict(path=str(video),sha256=digest(video),probe=p),qa=dict(path=str(qa),sha256=digest(qa),check=check),completion_note='Technical checks and supplied QA report recorded; no automatic claim of human listening or publishing')
   j['events'].append(dict(at=now(),stage='completed',note='New episode MP4 decoded and checked; source hash recorded'));self.write_job(j);s['active_job']=None;return j

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',default=str(ROOT/'video_library.json'));sub=p.add_subparsers(dest='command',required=True)
 sub.add_parser('scan');sub.add_parser('status');c=sub.add_parser('claim');c.add_argument('--source');c.add_argument('--redo',action='store_true')
 c=sub.add_parser('stage');c.add_argument('stage',choices=sorted(STAGES-{'completed'}));c.add_argument('--note',required=True)
 c=sub.add_parser('release');c.add_argument('--note',required=True)
 c=sub.add_parser('complete');c.add_argument('--video',required=True);c.add_argument('--qa',required=True)
 a=p.parse_args();lib=Library(a.config)
 if a.command=='scan':r=lib.scan()
 elif a.command=='status':r=lib.state()
 elif a.command=='claim':r=lib.claim(a.source,a.redo)
 elif a.command=='stage':r=lib.stage(a.stage,a.note)
 elif a.command=='release':r=lib.release(a.note)
 else:r=lib.complete(a.video,a.qa)
 print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=='__main__':
 try:main()
 except (ValueError,OSError,KeyError,json.JSONDecodeError) as e:print(json.dumps(dict(error=str(e)),ensure_ascii=False),file=sys.stderr);sys.exit(1)

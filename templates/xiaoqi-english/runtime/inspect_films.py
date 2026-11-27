from pathlib import Path
import os,sys,json,subprocess,hashlib
R=Path(os.environ['XIAOQI_WORKSPACE_ROOT']);G=Path(os.environ['XIAOQI_EPISODE_ROOT'])/'generated';A=G/'analysis/films';L=G/'logs/films';A.mkdir(parents=True,exist_ok=True);L.mkdir(parents=True,exist_ok=True)
os.environ.update(PATH=str(R/'tools/ffmpeg9/ffmpeg-9.0.2-essentials_build/bin')+os.pathsep+os.environ['PATH'],PYTHONUTF8='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
SK=Path('C:/Users/19243/.codex/skills/ffmpeg-skill/scripts')
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(args,name):
 r=subprocess.run(list(map(str,args)),capture_output=True,text=True,encoding='utf8',errors='replace');save(L/(name+'.json'),dict(args=list(map(str,args)),exitCode=r.returncode,stdout=r.stdout,stderr=r.stderr));assert r.returncode==0,r.stderr;return json.loads(r.stdout)
def main():
 import av
 from PIL import Image,ImageDraw
 from faster_whisper import WhisperModel
 model=None;inventory=[]
 for i,p in enumerate(sorted(p for p in Path(os.environ['XIAOQI_FILM_DIR']).iterdir() if p.suffix.lower() in ('.mp4','.mov','.mkv','.m4v'))):
  d=A/f'film_{sha(p)[:12]}';d.mkdir(exist_ok=True);pc=d/'probe.json';probe=json.loads(pc.read_text(encoding='utf8')) if pc.exists() else run([sys.executable,SK/'probe.py',p,'--json'],f'{i+1}_probe');save(pc,probe)
  wav=d/'audio.wav'
  if not wav.exists():run([sys.executable,SK/'audio.py',p,'-o',wav,'--json'],f'{i+1}_audio')
  cache=d/'asr.json'
  if not cache.exists():
   if model is None:model=WhisperModel(str(R/'tools/models/faster-whisper-base.en'),device='cpu',compute_type='int8',local_files_only=True,cpu_threads=2)
   segs,info=model.transcribe(str(wav),language='en',beam_size=5,vad_filter=False,condition_on_previous_text=False,word_timestamps=True)
   result=[dict(start=s.start,end=s.end,text=s.text,avgLogprob=s.avg_logprob,words=[dict(start=w.start,end=w.end,word=w.word,probability=w.probability) for w in s.words or []]) for s in segs];save(cache,result)
  result=json.loads(cache.read_text(encoding='utf8'));subs=[];frames=[]
  with av.open(str(p)) as c:
   if c.streams.subtitles:
    for pk in c.demux(c.streams.subtitles[0]):
     raw=bytes(pk)
     if len(raw)<2 or pk.pts is None:continue
     n=int.from_bytes(raw[:2],'big');subs.append(dict(start=float(pk.pts*pk.time_base),duration=float(pk.duration*pk.time_base),text=raw[2:2+n].decode('utf8',errors='replace')))
  with av.open(str(p)) as c:
   st=c.streams.video[0];st.thread_count=2;times=[0,probe['video']['duration']*.5,max(0,probe['video']['duration']-.1)];idx=0
   for f in c.decode(st):
    if idx>=len(times):break
    if float(f.time or 0)<times[idx]:continue
    out=d/f'frame_{idx}.jpg';f.to_image().save(out,quality=95);frames.append(str(out));idx+=1
  inventory.append(dict(id=f'film_{sha(p)[:12]}',path=str(p),sha256=sha(p),probe=probe,asr=result,embeddedSubtitles=subs,frames=frames,folder=str(d)))
  print(json.dumps(dict(file=p.name,duration=probe['duration'],asr=[s['text'] for s in result],subtitles=subs),ensure_ascii=False),flush=True)
 save(A/'inventory.json',inventory)
 sheet=Image.new('RGB',(1500,len(inventory)*340),'#202024');draw=ImageDraw.Draw(sheet)
 for j,it in enumerate(inventory):
  draw.text((5,j*340+5),it['id']+' '+Path(it['path']).name[:130],fill='white')
  for k,file in enumerate(it['frames']):
   im=Image.open(file);im.thumbnail((490,300));sheet.paste(im,(k*500,j*340+35))
 sheet.save(A/'contact_sheet.jpg',quality=95)
if __name__=='__main__':main()

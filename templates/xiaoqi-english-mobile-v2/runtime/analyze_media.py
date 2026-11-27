from pathlib import Path
import os, sys, json, hashlib, subprocess, argparse

R=Path(os.environ['XIAOQI_WORKSPACE_ROOT'])
G=Path(os.environ['XIAOQI_EPISODE_ROOT'])/'generated'; A=G/'analysis'; L=G/'logs'
SRC=Path(os.environ['XIAOQI_SOURCE'])
SK=Path('C:/Users/19243/.codex/skills/ffmpeg-skill/scripts')
os.environ.update(PATH=str(R/'tools/ffmpeg9/ffmpeg-9.0.2-essentials_build/bin')+os.pathsep+os.environ['PATH'],PYTHONUTF8='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def read(p):return json.loads(p.read_text(encoding='utf8'))
def run(args,name):
 args=list(map(str,args));r=subprocess.run(args,capture_output=True,text=True,encoding='utf8',errors='replace')
 save(L/(name+'.json'),dict(args=args,exitCode=r.returncode,stdout=r.stdout,stderr=r.stderr))
 if r.returncode:raise RuntimeError(r.stderr or r.stdout)
 return json.loads(r.stdout)
def inspect():
 import av
 from PIL import Image,ImageDraw
 identity=dict(path=str(SRC),sha256=sha(SRC),bytes=SRC.stat().st_size)
 guard=A/'source_identity.json'
 if guard.exists() and read(guard)['sha256']!=identity['sha256']:raise ValueError('Source changed; use new analysis run')
 save(guard,identity)
 probe=run([sys.executable,SK/'probe.py',SRC,'--json'],'probe');save(A/'probe.json',probe)
 frames=[];target=0
 with av.open(str(SRC)) as c:
  st=c.streams.video[0];st.thread_count=2
  for idx,f in enumerate(c.decode(st)):
   t=float(f.time)
   if t+1e-6<target:continue
   p=A/'frames'/f'{idx:06d}_{t:08.4f}.jpg';p.parent.mkdir(exist_ok=True);f.to_image().save(p,quality=96)
   frames.append(dict(frame=idx,time=t,requestedTime=target,path=str(p),sha256=sha(p)));target+=.5
 save(A/'frames.json',frames)
 for start in range(0,len(frames),15):
  sheet=Image.new('RGB',(1200,3*565),'#222226');d=ImageDraw.Draw(sheet)
  for j,row in enumerate(frames[start:start+15]):
   im=Image.open(row['path']);im.thumbnail((240,533));x=j%5*240;y=j//5*565;sheet.paste(im,(x,y));d.text((x+5,y+535),f"{row['time']:.4f}s",fill='white')
  sheet.save(A/f'sheet_{start//15}.jpg',quality=95)
 print(json.dumps(dict(probe=probe,frames=len(frames)),ensure_ascii=False),flush=True)
def recognize():
 import av
 import numpy as np
 from PIL import Image
 from rapidocr_onnxruntime import RapidOCR
 from faster_whisper import WhisperModel
 import importlib.metadata
 identity=read(A/'source_identity.json');assert sha(SRC)==identity['sha256']
 aid='asset_'+identity['sha256'][:16];probe=read(A/'probe.json');units=[];frames=[]
 engine=RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)
 for row in read(A/'frames.json'):
  fp=Path(row['path']);cache=A/'ocr_cache'/(row['sha256']+'.json')
  if cache.exists():rows=read(cache)
  else:
   result,_=engine(np.array(Image.open(fp)));rows=[dict(text=t,confidence=float(co),box=[[float(x),float(y)] for x,y in box]) for box,t,co in result or []];save(cache,rows)
  frames.append(dict(frame=row['frame'],time=row['time'],path=str(fp.relative_to(A)),sha256=row['sha256']))
  for i,u in enumerate(rows):
   units.append(dict(id=f"ev_{identity['sha256'][:8]}_f{row['frame']:05d}_r{i:02d}",asset_id=aid,kind='frame_ocr',text=u['text'],confidence=u['confidence'],time_range=[row['time'],min(probe['duration'],row['time']+1/90000)],frame=row['frame'],bbox_polygon=u['box'],roi='full',artifact=str(fp.relative_to(A)),artifact_sha256=row['sha256'],status='observed',timestamp_method='decoded video PTS; one 90kHz tick locates this frame, not comment duration'))
  print('OCR',row['time'],flush=True)
 wav=A/'source_audio.wav'
 if not wav.exists():
  run([sys.executable,SK/'audio.py',SRC,'-o',wav,'--dry-run','--json'],'audio_dry_run')
  run([sys.executable,SK/'audio.py',SRC,'-o',wav,'--json'],'audio_extract')
 model_dir=R/'tools/models/faster-whisper-base.en'
 config=dict(source=identity['sha256'],audio=sha(wav),model=sha(model_dir/'model.bin'),engine=importlib.metadata.version('faster-whisper'),language='en',word_timestamps=True,beam_size=5,vad_filter=False,condition_on_previous_text=False)
 asrfile=A/'asr_raw.json';cfgfile=A/'asr_config.json'
 if asrfile.exists() and read(cfgfile)==config:recognized=read(asrfile)
 else:
  m=WhisperModel(str(model_dir),device='cpu',compute_type='int8',local_files_only=True,cpu_threads=2)
  segs,info=m.transcribe(str(wav),language='en',beam_size=5,vad_filter=False,condition_on_previous_text=False,word_timestamps=True)
  recognized=[dict(start=s.start,end=s.end,text=s.text.strip(),avg_logprob=s.avg_logprob,no_speech_probability=s.no_speech_prob,words=[dict(start=w.start,end=w.end,word=w.word,probability=w.probability) for w in s.words or []]) for s in segs];save(asrfile,recognized);save(cfgfile,config)
 offset=float(probe['audio']['start_time'] or 0)
 for i,s in enumerate(recognized):
  units.append(dict(id=f"ev_{identity['sha256'][:8]}_asr{i:03d}",asset_id=aid,kind='asr_segment',text=s['text'],time_range=[s['start']+offset,min(probe['duration'],s['end']+offset)],artifact='source_audio.wav',artifact_sha256=sha(wav),status='observed',engine='faster-whisper-base.en',average_log_probability=s['avg_logprob'],words=[dict(w,source_start=w['start']+offset,source_end=w['end']+offset) for w in s['words']],audio_to_video_offset=offset))
 subs=[]
 with av.open(str(SRC)) as c:
  subs=[dict(index=s.index,codec=s.codec_context.name) for s in c.streams.subtitles]
 save(A/'embedded_subtitles.json',dict(streams=subs,note='No independent text track if list is empty; burned text is OCR evidence, not an embedded subtitle stream'))
 bundle=dict(schema='english-content-evidence/1',asset=dict(id=aid,**identity,probe=probe),frames=frames,units=units,transcript_references=[],asr_status='recognized_unverified',preparation=dict(script_sha256=sha(__file__),time_method='PyAV decoded PTS for VFR',asr_config=config),limitations=['ASR is machine observation, not claimed human listening','Burned text must be visually verified','Word timestamps and audio/video offset require cross-check at cut boundaries'])
 save(A/'evidence_bundle.json',bundle)
 print(json.dumps(dict(asr=recognized,units=len(units),subtitles=subs),ensure_ascii=False),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['inspect','recognize']);a=p.parse_args();A.mkdir(parents=True,exist_ok=True);L.mkdir(parents=True,exist_ok=True)
 {'inspect':inspect,'recognize':recognize}[a.phase]()

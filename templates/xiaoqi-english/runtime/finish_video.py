from episode_common import *
import av,wave,hashlib,math
import numpy as np
from PIL import Image,ImageDraw,ImageFont
def read(p):return json.loads(p.read_text(encoding='utf8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def wav(p):
 with wave.open(str(p),'rb') as w:
  assert w.getframerate()==48000 and w.getnchannels()==2 and w.getsampwidth()==2
  return np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').reshape(-1,2).astype(float)/32768
def corr(a,b):
 a=np.asarray(a).ravel();b=np.asarray(b).ravel()
 return float(np.corrcoef(a,b)[0,1]) if a.std()>1e-9 and b.std()>1e-9 else 0.
def clock_corr(a,b):
 n=min(len(a),len(b))//480*480;a=a[:n].reshape(-1,480,2);b=b[:n].reshape(-1,480,2);a=a/np.maximum(np.sqrt(np.mean(a*a,axis=(1,2),keepdims=True)),1e-10);b=b/np.maximum(np.sqrt(np.mean(b*b,axis=(1,2),keepdims=True)),1e-10);return corr(a,b)
def db(a):return float(20*np.log10(max(float(np.sqrt(np.mean(a*a))),1e-12)))
def main():
 plan=read(OUT/'edit_plan.json');ap=read(OUT/'audio_plan.json');layout=read(LOG/'layout_audit.json');assert layout['passed'];pic=OUT/'picture_preview.mp4';final=OUT/'final.mp4'
 assert read(Path(str(pic)+'.manifest.json'))['output_sha256']==sha(pic)
 if not final.exists():
  args=[sys.executable,SK/'audio.py',pic,'--replace',ap['stems']['master'],'--on-silent','fail','--bitrate','256k','-o',final,'--json'];run(args+['--dry-run'],'final_mux_plan.json');run(args,'final_mux.json')
 probe=read(LOG/'final_probe.json') if (LOG/'final_probe.json').exists() else json.loads(run([sys.executable,SK/'probe.py',final,'--json'],'final_probe.json'))
 checks=read(LOG/'final_check.json') if (LOG/'final_check.json').exists() else json.loads(run([sys.executable,SK/'check.py',final,'--platform','custom','--aspect','9:20','--lufs','-16','--tp','-1.8','--content','--json'],'final_check.json'))
 assert checks['ok'],checks;v=probe['video'];assert (v['width'],v['height'],v['fps'],int(v['nb_frames']))==(1080,2400,30,plan['totalFrames'])
 sys.path.insert(0,str(ADU/'scripts'));import export_project as E
 save(LOG/'frame_clock.json',E.verify_frame_clock(final,plan['totalFrames'],30))
 decoded=OUT/'audio/final_decoded.wav'
 if not decoded.exists():run([sys.executable,SK/'audio.py',final,'-o',decoded,'--json'],'final_audio_extract.json')
 sound=wav(decoded);original=wav(Path(ap['stems']['originalSound']));bed=wav(Path(ap['stems']['music']));sfx=wav(Path(ap['stems']['sfx']));master=wav(Path(ap['stems']['master']));N=len(master);SR=48000;start=next(s['end'] for s in plan['segments'] if s['kind']=='original');pre=round(start*SR)
 # MP4 audio duration may round down by <1ms (16 samples here); AAC padding can round up.
 decodedSampleDelta=len(sound)-N;assert -48<=decodedSampleDelta<2048
 common=min(len(sound),N);mastercorr=corr(sound[:common],master[:common]);assert mastercorr>.98
 assert np.max(np.abs(bed[:pre]))==0 and np.max(np.abs(sfx[:pre]))==0
 originalChecks=[]
 for cue in read(LOG/'audio_cues.json'):
  source=wav(Path(cue['source']))[round(cue['sourceOffset']*SR):][:cue['samples']];a=cue['startSample'];b=a+cue['samples'];r=corr(source[960:-960],original[a+960:b-960]);assert r>.999
  expected=cue['kind']!='original';present=bool(np.abs(bed[a:b]).max()>0);assert expected==present;originalChecks.append(dict(scene=cue['scene'],kind=cue['kind'],correlation=r,musicPresent=present))
 track=wav(OUT/'audio/music_normalized.wav');musicChecks=[]
 for s in plan['segments']:
  if s['kind']=='original':continue
  a=round((s['start']+.35)*SR);n=min(SR//2,round(s['end']*SR)-a-round(.15*SR));assert n>0;refStart=round(ap['musicSourceOffset']*SR)+a-pre;r=clock_corr(bed[a:a+n],track[refStart:refStart+n]);level=db(bed[a:a+n]);assert r>.995 and level>-60
  musicChecks.append(dict(scene=s['id'],sourceTime=refStart/SR,correlation=r,rmsDbfs=level))
 sp=read(G/'sfx_plan.json');reconstructed=np.zeros_like(sfx)
 for event in sp['events']:
  clip=next(c for c in sp['clips'] if c['id']==event['clip']);part=wav(Path(clip['file']));a=round(event['start']*SR);n=min(len(part),N-a);reconstructed[a:a+n]+=part[:n]*event['gain'];assert Path(event['source']).resolve()==(R/'text3/干净音效整理.mp3').resolve() and sha(Path(event['source']))==event['sourceSha256']
 err=float(np.max(np.abs(reconstructed-sfx)));assert err<.0001
 save(LOG/'audio_validation.json',dict(passed=True,finalMasterAACCorrelation=mastercorr,decodedSampleDelta=decodedSampleDelta,decodedDurationDeltaSeconds=decodedSampleDelta/SR,originalWindows=originalChecks,musicSourceClock=musicChecks,originalMusicAndSfxExactlyZero=True,sfxSourceReconstructionError=err,sfxEvents=len(sp['events']),musicFile=ap['musicFile'],musicSha256=sha(Path(ap['musicFile']))))
 print('Final audio, source clocks and supplied-only effects verified.',flush=True)
 frameDir=OUT/'verified_frames';frameDir.mkdir(exist_ok=True);targets={};previews=[];visual=[];cardRows=[];empty=[];nativeEmpty=[];seams={};count=0
 for s in plan['segments']:
  sample=s['startFrame']+round((s['endFrame']-s['startFrame']-1)*(.45 if s['kind']=='film' else .75));targets.setdefault(sample,[]).append(('preview',s))
  if s['kind'] in ('original','film','comment_scroll'):
   for q in (0,.5,1):targets.setdefault(s['startFrame']+round((s['endFrame']-s['startFrame']-1)*q),[]).append(('verify',s))
  if s['kind']=='comment_scroll':
   for k in (0,1,3,s.get('focusStartFrame',0),s['endFrame']-s['startFrame']-1):targets.setdefault(s['startFrame']+k,[]).append(('motion',s))
   targets.setdefault(s['endFrame'],[]).append(('seam',s))
 coverFrame=plan['coverSourceFrame'];targets.setdefault(coverFrame,[]).append(('cover',None));cardRefs={}
 for ident,a in plan['anchors'].items():
  h=round(a['height']/5);cardRefs[ident]=np.asarray(Image.open(P/a['path']).resize((192,h)).convert('L'))
 active=0
 with av.open(str(final)) as c:
  stream=c.streams.video[0];stream.thread_count=2
  for idx,f in enumerate(c.decode(stream)):
   while idx>=plan['segments'][active]['endFrame']:active+=1
   s=plan['segments'][active];small=f.reformat(width=216,height=480,format='gray').to_ndarray();count+=1
   if int(np.count_nonzero(small>12))<12 and int(np.count_nonzero(f.to_ndarray(format='gray')>16))<200:
    if s['kind']=='original':
     sourceIndex=idx-s['startFrame']+s.get('sourceStartFrame',0);source=Image.open(Path(plan['media']['original']['folder'])/'talk/clip_000'/f'f_{sourceIndex+1:05}.jpg').resize((216,480)).convert('L')
     if np.count_nonzero(np.asarray(source)>12)<12:nativeEmpty.append(idx)
     else:empty.append(idx)
    else:empty.append(idx)
   # Check the real source card in EVERY encoded comment/lesson/movie frame.
   if s['kind'] in ('comment','knowledge','film'):
    a=plan['anchors'][s['anchor']];h=round(a['height']/5);r=corr(small[306:306+h,8:200],cardRefs[s['anchor']]);cardRows.append(dict(frame=idx,scene=s['id'],correlation=r,passed=r>.90))
   if idx not in targets:continue
   im=f.to_image();path=frameDir/f'frame_{idx:05}.jpg';im.save(path,quality=96)
   for role,scene in targets[idx]:
    if role=='cover':im.save(OUT/'cover_source_frame.png');im.crop((0,390,1080,1830)).save(OUT/'cover_3x4.jpg',quality=97,subsampling=0)
    elif role=='preview':previews.append(dict(scene=scene['id'],kind=scene['kind'],frame=idx,time=idx/30,path=str(path)))
    elif role=='verify':
     m=plan['media'][scene['media']];local=idx-scene['startFrame'];sourceIndex=min(local+scene.get('sourceStartFrame',0),scene.get('freezeFrame',m['frames']-1));source=Image.open(Path(m['folder'])/'talk/clip_000'/f'f_{sourceIndex+1:05}.jpg')
     if scene['kind']=='film':
      g=next(x['geometry'] for x in layout['rules'] if x.get('scene')==scene['id'] and x.get('rule')=='compact-film-stack');crop=im.crop((round(g['x']),round(g['y']),round(g['x']+g['w']),round(g['y']+g['h'])));vp=m['viewport'];source=source.crop((round(vp[0]),round(vp[1]),round(vp[0]+vp[2]),round(vp[1]+vp[3])))
     elif scene['kind']=='comment_scroll':
      if local==scene['endFrame']-scene['startFrame']-1:
       a=plan['anchors'][scene['anchor']];source=source.crop(a['sourceBox']);crop=im.crop((a['x'],a['y'],a['x']+a['width'],round(a['y']+a['height'])));seams[scene['id']]=im.copy()
      elif local==0:crop=im.crop((145,420,935,2176))
      else:continue
     else:
      g=next(x['geometry'] for x in layout['rules'] if x.get('scene')==scene['id'] and x.get('rule')=='native-video-viewport-contain');vp=m['viewport'];source=source.crop((round(vp[0]),round(vp[1]),round(vp[0]+vp[2]),round(vp[1]+vp[3])));crop=im.crop((round(g['x']),round(g['y']),round(g['x']+g['w']),round(g['y']+g['h'])))
     r=corr(np.asarray(source.resize((180,180)).convert('L')),np.asarray(crop.resize((180,180)).convert('L')));visual.append(dict(scene=scene['id'],frame=idx,sourceFrame=sourceIndex+1,correlation=r,passed=r>.94))
    elif role=='seam':
     a=plan['anchors'][scene['anchor']];box=(a['x'],a['y'],a['x']+a['width'],round(a['y']+a['height']));r=corr(np.asarray(seams[scene['id']].crop(box)),np.asarray(im.crop(box)));assert r>.995,(scene['id'],r)
 assert count==plan['totalFrames'] and not empty,(count,empty)
 assert all(x['passed'] for x in visual),visual
 bad=[x for x in cardRows if not x['passed']];assert not bad,bad[:30]
 save(LOG/'picture_validation.json',dict(passed=True,frames=count,emptyFrames=empty,nativeSourceBlackFrames=nativeEmpty,sourceFrameChecks=visual,cardFramesChecked=len(cardRows),minimumCardCorrelation=min(x['correlation'] for x in cardRows),allPersistentCardsVisible=True,plannedMovieHolds=[dict(scene=s['id'],frames=s['tailHoldFrames']) for s in plan['segments'] if s['kind']=='film' and s['tailHoldFrames']]))
 save(LOG/'persistent_card_frames.json',cardRows);save(OUT/'scene_preview.json',previews)
 sheet=Image.new('RGB',(1440,math.ceil(len(previews)/4)*825),'#202024');d=ImageDraw.Draw(sheet)
 for j,p in enumerate(previews):
  im=Image.open(p['path']);im.thumbnail((350,778));x=j%4*360;y=j//4*825;sheet.paste(im,(x,y));d.text((x+5,y+785),f"{p['scene']} {p['time']:.2f}s {p['kind']}",fill='white')
 sheet.save(OUT/'scene_preview.jpg',quality=95)
 baseline=read(LOG/'baseline_fingerprints.json');changed=[p for p,v in baseline.items() if not Path(p).is_file() or Path(p).stat().st_size!=v['bytes'] or sha(Path(p))!=v['sha256']];assert not changed,changed
 assert sha(Path(plan['contentSnapshot']['path']))==plan['contentSnapshot']['sha256'];content=read(Path(plan['contentSnapshot']['path']))
 for point in content['candidates']:
  if point['selection_status']!='approved':continue
  pages=[s for s in plan['segments'] if s['kind']=='knowledge' and s['point_id']==point['id']];assert len(pages)==2 and all(s['meaning']==point['meaning_zh'] and s['teaching']==point['teaching'] for s in pages)
 save(LOG/'preservation.json',dict(checkedFiles=len(baseline),changed=[],confirmedTeachingUnchanged=True))
 if not (OUT/'final_sheet.png').exists():run([sys.executable,SK/'look.py',final,'--tiles','4x4','--width','1440','--no-timecode','-o',OUT/'final_sheet.png','--json'],'final_look.json')
 ap['status']='complete';save(OUT/'audio_plan.json',ap);save(G/'audio_plan.json',ap)
 save(OUT/'final.mp4.manifest.json',dict(outputSha256=sha(final),pictureSha256=sha(pic),editPlanSha256=sha(OUT/'edit_plan.json'),audioPlanSha256=sha(OUT/'audio_plan.json'),frames=count,sourceAndParentUnchanged=True,videoStreamCopied=True))
 save(OUT/'cover_selection.json',dict(source=str(final),sha256=sha(final),frame=coverFrame,time=coverFrame/30,crop=[0,390,1080,1830],width=1080,height=1440,aspect='3:4',newTextAdded=False))
 print(json.dumps(dict(video=str(final),duration=probe['duration'],width=v['width'],height=v['height'],fps=v['fps'],warnings=checks['warnings'],persistentCards=len(cardRows)),ensure_ascii=False),flush=True)
if __name__=='__main__':main()

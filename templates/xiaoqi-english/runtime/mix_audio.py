from episode_common import *
import wave,hashlib,math
import numpy as np
from scipy.signal import resample_poly
SR=48000;D=OUT/'audio';D.mkdir(exist_ok=True)
def read(p):return json.loads(p.read_text(encoding='utf8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def wav(p):
 with wave.open(str(p),'rb') as w:
  assert w.getsampwidth()==2
  sr=w.getframerate();ch=w.getnchannels();a=np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').reshape(-1,ch).astype(np.float64)/32768
 if ch==1:a=np.repeat(a,2,axis=1)
 if sr!=SR:a=resample_poly(a,SR//math.gcd(sr,SR),sr//math.gcd(sr,SR),axis=0)
 return a
def write(p,a):
 with wave.open(str(p),'wb') as w:w.setparams((2,2,SR,0,'NONE','not compressed'));w.writeframes((np.clip(a,-1,1)*32767).astype('<i2').tobytes())
def db(a):return float(20*np.log10(max(float(np.sqrt(np.mean(a*a))),1e-12)))
def main():
 plan=read(OUT/'edit_plan.json');ap=read(OUT/'audio_plan.json');music=Path(ap['musicFile']);source=Path(ap['sfxSource']);N=round(plan['duration']*SR)
 assert music.resolve()==(R/'text3/10月20日 (1).mp3').resolve()
 normalized=D/'music_normalized.wav'
 if not normalized.exists():
  args=[sys.executable,SK/'loudness.py',music,'-I','-26','--tp','-3','--sample-rate','48000','-o',normalized,'--json'];run(args+['--dry-run'],'music_normalize_plan.json');run(args,'music_normalize.json')
 decoded=D/'sfx_source.wav'
 if not decoded.exists():run([sys.executable,SK/'audio.py',source,'-o',decoded,'--json'],'sfx_source_extract.json')
 raw=wav(decoded);write(D/'sfx_source_48k.wav',raw)
 # Keep short transients; these five intervals include short margins and original tails.
 ranges=[(.03,.17),(.329,.825),(.88,1.022),(1.149,1.395),(1.51,1.96)];clips=[]
 for i,(a,b) in enumerate(ranges):
  part=raw[round(a*SR):round(b*SR)].copy();fade=round(.003*SR);part[:fade]*=np.linspace(0,1,fade)[:,None];part[-fade:]*=np.linspace(1,0,fade)[:,None];p=D/f'sfx_clip_{i+1}.wav';write(p,part)
  clips.append(dict(id=f'clean_{i+1}',source=str(source),sourceSha256=sha(source),start=a,end=b,duration=len(part)/SR,file=str(p),peak=float(np.abs(part).max()),edgeFadeSeconds=.003))
 original=np.zeros((N,2));bed=np.zeros_like(original);effects=np.zeros_like(original);audioCues=[]
 for s in plan['segments']:
  if s['kind'] not in ('original','replay','film'):continue
  src=Path(plan['media'][s['media']]['folder'])/'normalized.wav';limit=min(round(s['duration']*SR),round(s.get('sourceAudioFrames',s['duration']*30)/30*SR));part=wav(src)[round(s.get('sourceOffset',0)*SR):][:limit].copy();n=len(part);fade=min(240,n//4);part[:fade]*=np.linspace(0,1,fade)[:,None];part[-fade:]*=np.linspace(1,0,fade)[:,None];start=round(s['start']*SR);original[start:start+n]=part
  audioCues.append(dict(scene=s['id'],kind=s['kind'],source=str(src),sourceOffset=s.get('sourceOffset',0),startSample=start,samples=n))
 musicStart=next(s['end'] for s in plan['segments'] if s['kind']=='original');start=round(musicStart*SR);length=N-start;track=wav(normalized);offset=round(ap['musicSourceOffset']*SR);assert len(track)>=offset+length;part=track[offset:offset+length].copy();time=np.arange(length)/SR+musicStart;gain=np.ones(length);duck=np.ones(length)
 for s in plan['segments']:
  if s['kind'] not in ('replay','film'):continue
  # Dialogue remains on a continuous low music bed, with smooth 6dB ramps inside each clip.
  a,b=s['start'],s['end'];r=.18;inside=(time>=a)&(time<b);p=np.clip(np.minimum((time-a)/r,(b-time)/r),0,1);g=1-(1-10**(-6/20))*(.5-.5*np.cos(np.pi*p));duck[inside]=np.minimum(duck[inside],g[inside])
 fi=round(.3*SR);fo=SR;gain[:fi]*=np.sin(np.linspace(0,np.pi/2,fi))**2;gain[-fo:]*=np.cos(np.linspace(0,np.pi/2,fo))**2;gain*=duck;bed[start:]=part*gain[:,None]
 events=[]
 def event(s,clip,at=0,scale=1):
  sample=round((s['start']+at)*SR);c=clips[clip];part=wav(Path(c['file']));g=10**(-23/20)/max(c['peak'],1e-12)*scale;n=min(len(part),N-sample);assert sample>=start;effects[sample:sample+n]+=part[:n]*g
  events.append(dict(eventId=f'sfx_{len(events)+1:02}',scene=s['id'],kind=s['kind'],source=str(source),sourceSha256=c['sourceSha256'],sourceStart=c['start'],sourceEnd=c['end'],clip=c['id'],start=sample/SR,end=(sample+n)/SR,gain=g,edgeFadeSeconds=.003,method='Real supplied audio; no synthesis, time stretch or pitch change'))
 for s in plan['segments']:
  if s['kind']=='transition':event(s,1 if s['role']=='entry' else 4,.02)
  elif s['kind']=='replay':event(s,2,-.10,.7)
  elif s['kind']=='knowledge':event(s,0 if s['phase']=='meaning_usage' else 2,.02,.8)
  elif s['kind']=='film':event(s,3,-.246,.65)
  elif s['kind']=='comment_scroll':event(s,4,.01,.85);event(s,1,max(.08,s.get('focusStartFrame',0)/30),.9)
  elif s['kind']=='comment':event(s,0,.02,.7)
 mix=original+bed+effects;pregain=min(1,.95/max(float(np.abs(mix).max()),1e-12));mix*=pregain
 for name,data in [('original_sound',original),('music_continuous',bed),('sfx',effects),('mix_unmastered',mix)]:write(D/f'{name}.wav',data)
 save(LOG/'audio_cues.json',audioCues);save(G/'sfx_plan.json',dict(source=str(source),sourceSha256=sha(source),sampleRate=SR,clips=clips,events=events,syntheticSounds=False,referenceVideoAudioUsed=False,referenceTiming='Events aligned to title, text, real scroll/focus, movie cut and outro animations',humanListeningStillRecommended=True))
 save(LOG/'music_automation.json',dict(file=str(music),sha256=sha(music),sourceStart=ap['musicSourceOffset'],timelineStart=musicStart,timelineEnd=plan['duration'],continuousSourceClock=True,duckDb=-6,duckRamp=.18,fadeIn=.3,fadeOut=1,normalization=-26))
 master=D/'mix_final.wav'
 if not master.exists():
  args=[sys.executable,SK/'loudness.py',D/'mix_unmastered.wav','-I','-16','--tp','-1.8','--lra','11','-o',master,'--json'];run(args+['--dry-run'],'master_plan.json');run(args,'master.json')
 ap.update(status='music_compiled',musicSha256=sha(music),sfxSha256=sha(source),musicSeconds=length/SR,sfxEvents=len(events),pregain=pregain,stems=dict(originalSound=str(D/'original_sound.wav'),music=str(D/'music_continuous.wav'),sfx=str(D/'sfx.wav'),master=str(master)),sfxPlan=str(G/'sfx_plan.json'))
 save(OUT/'audio_plan.json',ap);save(G/'audio_plan.json',ap)
 print(json.dumps(dict(duration=plan['duration'],musicSeconds=length/SR,sfxEvents=len(events),fixedMusic=str(music)),ensure_ascii=False),flush=True)
if __name__=='__main__':main()

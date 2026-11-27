"""Sequential official Adu segments with bounded codec threads; same scene runtime."""
import sys,os,json,hashlib,subprocess,shutil
from pathlib import Path
from episode_common import R,P,OUT,LOG,ADU,save
sys.path.insert(0,str(ADU/'scripts'));import export_project as E
os.environ['NODE_OPTIONS']='--import '+(R/'work/layout_v2/limit_render_threads.mjs').as_uri()
plan=json.loads((OUT/'edit_plan.json').read_text(encoding='utf8'));count=plan['totalFrames'];fps=30
parts=OUT/'render_parts';parts.mkdir(exist_ok=True);fingerprints=E.sources(P)
identity=parts/'source_identity.json'
if identity.exists():assert json.loads(identity.read_text(encoding='utf8'))==fingerprints,'Layout changed; use a new output directory.'
else:save(identity,fingerprints)
boundaries=list(range(0,count,240))+[count];segments=[]
jobs=list(enumerate(zip(boundaries,boundaries[1:])))
if '--tail' in sys.argv:raise SystemExit('This episode renders sequentially')
for i,(first,last) in jobs:
 target=parts/f'part_{i:03}.mp4'
 if not target.exists():
  args=['node',str(ADU/'scripts/render_project.mjs'),str(P/'index.html'),'--fps','30','--width','1080','--height','1920','--start',str(first/fps),'--end',str(last/fps),'--output',str(target)]
  save(LOG/f'part_{i:03}_command.json',dict(args=args,nodeOptions=os.environ['NODE_OPTIONS']))
  with (LOG/f'part_{i:03}.stdout').open('w',encoding='utf8') as so,(LOG/f'part_{i:03}.stderr').open('w',encoding='utf8') as se:
   result=subprocess.run(args,stdout=so,stderr=se)
  if result.returncode:raise RuntimeError((LOG/f'part_{i:03}.stderr').read_text(encoding='utf8'))
 E.verify(target,last-first,fps,1080,1920)
 segments.append(dict(index=i,first_frame=first,end_frame_exclusive=last,frames=last-first,output=str(target)))
 print(f'Official Adu segment {i+1}/{len(boundaries)-1}: {first}..{last-1} verified',flush=True)
if '--tail' in sys.argv:raise SystemExit(0)
assert E.sources(P)==fingerprints,'Layout changed during render'
picture=OUT/'picture_preview.mp4'
if not picture.exists():
 # Official concat helper expects part_NNN.mp4 in a work folder.
 combined=E.concat_video(parts,boundaries,fps);E.verify(combined,count,fps,1080,1920)
 E.verify_frame_clock(combined,count,fps);shutil.copyfile(combined,picture)
digest=hashlib.file_digest(picture.open('rb'),'sha256').hexdigest()
save(Path(str(picture)+'.manifest.json'),dict(schema='adu-sequential-resource-limited/1',frames=count,fps=fps,duration=count/fps,width=1080,height=1920,output_sha256=digest,source_sha256=fingerprints,segments=segments,renderer='Unmodified official render_project.mjs',resourceParameters=dict(codecThreads=2,filterThreads=2,sequential=True),frameClock=E.verify_frame_clock(picture,count,fps)))
print('Complete official Adu picture verified.',flush=True)

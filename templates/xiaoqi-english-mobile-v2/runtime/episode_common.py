import os,sys,subprocess,json
from pathlib import Path
R=Path(__file__).resolve().parents[3];G=R/'text6/generated_video';P=G/'adu-project';OUT=G/'output';LOG=G/'logs'
ADU=R/'tools/adu-source/adu-motion-video-main';SK=Path('C:/Users/19243/.codex/skills/ffmpeg-skill/scripts')
for f in (P,OUT,LOG):f.mkdir(parents=True,exist_ok=True)
os.environ.update(PATH=str(R/'tools/ffmpeg9/ffmpeg-9.0.2-essentials_build/bin')+os.pathsep+os.environ['PATH'],PYTHONUTF8='1',PYTHONIOENCODING='utf8',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',W='1080',H='1920',FPS='30',ADU_MOTION_VIDEO_ROOT=str(ADU),ADU_PYTHON=sys.executable)
def save(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def run(args,name):
 args=list(map(str,args))
 with (LOG/'commands.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(args,ensure_ascii=False)+'\n')
 r=subprocess.run(args,capture_output=True,text=True,encoding='utf8',errors='replace');(LOG/name).write_text(r.stdout+'\n'+r.stderr,encoding='utf8')
 if r.returncode:raise RuntimeError(f'{name} exit={r.returncode}: {r.stdout[-1500:]} {r.stderr[-2000:]}')
 return r.stdout

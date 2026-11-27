"""Insert already-rendered ranges without rebuilding source scenes or running a browser."""
import argparse,copy,os,sys,subprocess
from pathlib import Path
from library import ROOT,load,save,digest
from production_tasks import validate

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--episode',required=True);p.add_argument('--version',required=True);a=p.parse_args()
    ep=Path(a.episode).resolve();v=ep/a.version;plan=load(v/'output/edit_plan.json');validate(plan,ep)
    reuse=plan['pictureReuse'];inputs=reuse['inputs'];ranges=reuse['ranges'];count=0
    for source in inputs:
        if digest(source['path'])!=source['sha256']:raise ValueError('Reused picture changed')
    filters=[];labels=[]
    for i,r in enumerate(ranges):
        first,last=r['startFrame'],r['endFrame'];assert 0<=first<last
        filters.append(f"[{r['input']}:v]trim=start_frame={first}:end_frame={last},setpts=PTS-STARTPTS[s{i}]")
        labels.append(f'[s{i}]');count+=last-first
    if count!=plan['totalFrames']:raise ValueError('Splice frame clock mismatch')
    filters.append(''.join(labels)+f"concat=n={len(ranges)}:v=1:a=0,format=yuv420p[v]")
    ffmpeg=ROOT/'tools/ffmpeg9/ffmpeg-9.0.2-essentials_build/bin/ffmpeg.exe'
    out=v/'output/picture_preview.mp4'
    cmd=[str(ffmpeg),'-hide_banner','-nostdin','-n','-filter_complex_threads','2']
    for s in inputs:cmd+=['-i',s['path']]
    cmd+=['-filter_complex',';'.join(filters),'-map','[v]','-an','-c:v','libx264','-crf','16','-preset','fast','-threads','2','-r','30','-frames:v',str(count),'-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-color_range','tv','-movflags','+faststart',str(out)]
    save(v/'splice_command.json',dict(args=cmd,frames=count,browser_render=False,source_analysis=False))
    subprocess.run(cmd,check=True)
    save(v/'splice_manifest.json',dict(schema='xiaoqi-picture-splice/1',inputs=inputs,ranges=ranges,frames=count,output_sha256=digest(out),browser_render=False,source_analysis=False))

if __name__=='__main__':main()

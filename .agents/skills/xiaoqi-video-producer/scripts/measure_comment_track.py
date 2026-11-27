"""Measure authored comment boxes against real decoded frames; never infer story/coordinates."""
import argparse, json
from pathlib import Path
import av
import cv2
import numpy as np
from PIL import Image

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', required=True)
    p.add_argument('--config', required=True, help='List of key, reference, template [l,t,r,b], box, start/end, frames')
    p.add_argument('--out', required=True)
    a = p.parse_args()
    cfg = json.loads(Path(a.config).read_text(encoding='utf-8-sig'))
    requests = []
    result = {}
    for c in cfg:
        im = np.array(Image.open(c['reference']).convert('RGB'))
        l,t,r,b = c['template']
        c['_template'] = cv2.cvtColor(im[t:b,l:r], cv2.COLOR_RGB2GRAY)
        c['_offset'] = t - c['box'][1]
        result[c['key']] = []
        for n in range(c['frames']):
            requests.append((c['start']+(c['end']-c['start'])*n/(c['frames']-1),n,c))
    requests.sort(key=lambda x:x[0]); idx=0
    with av.open(a.source) as container:
        st=container.streams.video[0];st.thread_count=2
        for f in container.decode(st):
            ts=float(f.time)
            if idx==len(requests):break
            if ts+1e-8<requests[idx][0]:continue
            gray=cv2.cvtColor(f.to_ndarray(format='rgb24'),cv2.COLOR_RGB2GRAY)
            while idx<len(requests) and requests[idx][0]<=ts+1e-8:
                target,n,c=requests[idx]
                # Text remains in the same horizontal column during vertical scroll.
                l,_,r,_=c['template']; left=max(0,l-8);right=min(gray.shape[1],r+8)
                roi=gray[600:1390,left:right]
                match=cv2.matchTemplate(roi,c['_template'],cv2.TM_CCOEFF_NORMED)
                _,score,_,loc=cv2.minMaxLoc(match)
                result[c['key']].append(dict(frame=n,y=600+loc[1]-c['_offset'],score=round(score,4),source_time=ts,target_time=target))
                idx+=1
    if idx!=len(requests):raise ValueError('Source ended before all requested frames')
    for key,track in result.items():
        low=min(x['score'] for x in track)
        if low<.65:raise ValueError(f'{key}: ambiguous match {low}; review frames/config before using')
    out=Path(a.out)
    if out.exists():raise FileExistsError('Preserve existing measurement; choose a new output')
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:dict(frames=len(v),first_y=v[0]['y'],last_y=v[-1]['y'],min_score=min(x['score'] for x in v)) for k,v in result.items()}))

if __name__=='__main__':main()

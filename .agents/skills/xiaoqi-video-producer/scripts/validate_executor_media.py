"""Real-media acceptance fixture, isolated from library history and historical projects."""
from pathlib import Path
from datetime import datetime
import copy, sys
from library import ROOT, Library, load, save, digest
from pipeline import configure, execute

def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--resume':
        ep = Path(sys.argv[2]).resolve()
        result = execute(ep)
        save(ep/'validation_result.json',result)
        if result['status'] != 'passed':
            print(result);return 1
        cached=execute(ep); assert all(s['status']=='cached' for s in cached['steps']),cached
        baseline=load(ep/'validation_baseline.json');assert all(digest(p)==h for p,h in baseline.items())
        v=ep/'generated_video_executor_v001'
        history = ROOT / 'work/video_library/history.json'; history_before = digest(history)
        config = load(ROOT / 'video_library.json')
        config.update(source_dir=str(ROOT/'录屏素材库'),episodes_dir=str(ep.parent),history_file='completion_history.json',
                      python=str(ROOT/config['python']),ffmpeg_bin=str(ROOT/config['ffmpeg_bin']),
                      template_dir=str(ROOT/'templates'))
        save(ep/'completion_config.json',config)
        job=load(ep/'episode.json');job.update(episode_dir=str(ep),id=ep.name)
        save(ep/'completion_history.json',dict(schema='xiaoqi-video-library-history/1',active_job=ep.name,jobs=[job]))
        completed=Library(ep/'completion_config.json').complete(v/'output/final.mp4',v/'qa_report.md')
        assert completed['status']=='completed' and digest(history)==history_before
        save(ep/'acceptance.json',dict(passed=True,real_media=True,second_run_cached=True,historical_files_unchanged=True,
                                       no_production_library_mutation=True,versioned_completion_binding=True,
                                       frames=load(v/'edit_plan.json')['totalFrames'],video=str(v/'output/final.mp4'),human_review='pending encoded image inspection'))
        print(str(ep));return 0
    source_ep = ROOT / 'episodes/20261117_232422_917932_4ff5a380ad08'
    source_v = source_ep / 'generated_video_readalong_v001'
    source_plan = load(source_v / 'output/edit_plan.json')
    ep = ROOT / 'validation' / ('executor-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
    ep.mkdir(parents=True)
    job = load(source_ep / 'episode.json')
    job.update(status='editing', id=ep.name, episode_dir=str(ep))
    save(ep / 'episode.json', job)
    v = ep / 'generated_video_executor_v001'; v.mkdir()
    plan = copy.deepcopy(source_plan)
    original = copy.deepcopy(source_plan['segments'][0]); original.update(sourceFrames=30, sourceAudioFrames=30, captionBox=dict(x=167,y=1014,width=700,size=36))
    original['originalCaptions'][0].update(start=0, end=1)
    fun = copy.deepcopy(next(s for s in source_plan['segments'] if s['kind']=='fun'))
    reading = copy.deepcopy(next(s for s in source_plan['segments'] if s['kind']=='readalong'))
    reading['scrollFrames']=6
    old = reading['point']['nativeTrack']; reading['point']['nativeTrack']=[old[round(n*(len(old)-1)/5)] for n in range(6)]
    reading['stages']=[dict(stage=k,atFrame=f) for k,f in zip(['english','translation','explanation','example'],[6,15,24,33])]
    film = copy.deepcopy(next(s for s in source_plan['segments'] if s['kind']=='film'))
    recap = copy.deepcopy(next(s for s in source_plan['segments'] if s['kind']=='recap'))
    outro = copy.deepcopy(source_plan['segments'][-1]); cursor=0; segments=[]
    for segment,n in [(original,30),(fun,30),(reading,42),(film,film['sourceFrames']+24),(recap,27),(outro,24)]:
        segment.update(startFrame=cursor,endFrame=cursor+n,start=cursor/30,end=(cursor+n)/30,duration=n/30)
        segments.append(segment);cursor+=n
    snapshot = ep/'confirmed_fixture.json'
    save(snapshot,dict(purpose='Acceptance fixture only; reuses confirmed real episode data, shortened original/readalong is NOT a new episode or user approval'))
    plan.update(segments=segments, totalFrames=cursor,duration=cursor/30,
                media={k:copy.deepcopy(source_plan['media'][k]) for k in ['original',film['media']]},
                contentSnapshot=dict(path=str(snapshot),sha256=digest(snapshot)),assets=[])
    keys=set()
    for s in segments:
        for point in s.get('points',[s['point']] if 'point' in s else []):
            if point['card'] in keys:continue
            keys.add(point['card']);plan['assets'].append(dict(source=str(source_v/'adu-project'/point['card']),target=point['card']))
    save(v/'edit_plan.json',plan)
    save(ep/'validation_baseline.json',{str(p):digest(p) for p in [Path(job['input_path']),source_v/'output/final.mp4',source_v/'qa_report.md',source_v/'output/edit_plan.json']})
    configure(ep,'production')
    result=execute(ep, through='stills')
    save(ep/'validation_result.json',result)
    if result['status']!='passed':
        print(result);return 1
    print(str(ep));print('View stills, record review-layout, then --resume this fixture');return 0

if __name__=='__main__':sys.exit(main())

from episode_common import *
ap=json.loads((OUT/'audio_plan.json').read_text(encoding='utf8'))
assert not (OUT/'final.mp4').exists(),'Final already exists; do not change its audio plan'
master=OUT/'audio/mix_delivery.wav'
if not master.exists():
 args=[sys.executable,SK/'audio.py',OUT/'audio/mix_final.wav','--gain','-0.4','-o',master,'--json'];run(args+['--dry-run'],'delivery_gain_plan.json');run(args,'delivery_gain.json')
ap['stems']['master']=str(master);ap['mastering'].update(deliveryTrimDb=-.4,deliveryReason='Reserve AAC true-peak headroom, measure final encoded output against -1.8dBTP');save(OUT/'audio_plan.json',ap);save(G/'audio_plan.json',ap)
print('Delivery master ready, source stems unchanged.',flush=True)

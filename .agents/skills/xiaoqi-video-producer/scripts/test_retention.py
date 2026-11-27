"""Observable profile, evidence, preview isolation and cache contracts. No production writes."""
import copy, tempfile, unittest
from pathlib import Path
from library import digest, load, save
from pipeline import configure, execute, write_handoff
from production_tasks import validate


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.ep = Path(self.tmp.name)
        source = self.ep / 'original.mp4'; source.write_bytes(b'original fixture')
        frame = self.ep / 'comment.jpg'; frame.write_bytes(b'real evidence fixture')
        card = self.ep / 'card.png'; card.write_bytes(b'card fixture')
        snap = self.ep / 'confirmed.json'
        save(snap, dict(status='confirmed', candidates=[dict(id='kp_care', expression="don't care at all", selection_status='approved')]))
        save(self.ep / 'episode.json', dict(source_sha256=digest(source), input_path=str(source),
             template='xiaoqi-english', source_name=source.name, status='completed'))
        point = dict(key='care', contentPointId='kp_care', quote='A real comment', translation='真实译文',
             expression="don't care at all", meaning='完全不在乎', example="I don't care at all", exampleZh='我完全不在乎',
             frame_path=str(frame), frame_sha256=digest(frame), card='assets/card.png',
             box=[0,0,600,120], cardScale=1.4, cardX=72, cardY=340)
        original = dict(id='original', kind='original', media='original', sourceFrames=30, captionBox={},
             startFrame=0, endFrame=30, start=0, end=1, duration=1)
        insight = dict(id='care', kind='comment_insight', point=point, variant='B', hook='为什么？', insight='这是玩笑拼写',
             stages=[dict(stage='explanation', atFrame=90),dict(stage='example', atFrame=180)],
             startFrame=30, endFrame=360, start=1, end=12, duration=11)
        self.plan = dict(editProfile='retention_v1', width=1080, height=1920, fps=30, totalFrames=360, duration=12,
             segments=[original,insight], contentSnapshot=dict(path=str(snap),sha256=digest(snap)),
             media=dict(original=dict(file=str(source),sha256=digest(source),width=720,height=1600)),
             assets=[dict(source=str(card),target='assets/card.png',sha256=digest(card))],
             supplementalComments=[dict(pointId='kp_care',text='真正的补充教学')])

    def test_retention_without_film_or_recap_is_valid(self):
        validate(self.plan, self.ep)

    def test_multiple_films_stay_bound_to_their_confirmed_expression(self):
        for i in range(2):
            start=self.plan['totalFrames'];end=start+54
            self.plan['segments'].append(dict(id='film_'+str(i),kind='film',media='original',
                sourceFrames=30,tailHoldFrames=24,point=copy.deepcopy(self.plan['segments'][1]['point']),
                match='exact',startFrame=start,endFrame=end,start=start/30,end=end/30,duration=54/30))
            self.plan.update(totalFrames=end,duration=end/30)
        validate(self.plan,self.ep)
        self.plan['segments'][-1]['point']['contentPointId']='not-approved'
        with self.assertRaisesRegex(ValueError,'confirmed expression'):validate(self.plan,self.ep)

    def add_second_insight(self, approved=True):
        second = copy.deepcopy(self.plan['segments'][1])
        second.update(id='second', startFrame=360, endFrame=690, start=12, end=23)
        second['point'].update(key='second', contentPointId='kp_second', expression='flinch')
        self.plan['segments'].append(second)
        self.plan.update(totalFrames=690, duration=23)
        if approved:
            snap = Path(self.plan['contentSnapshot']['path']); confirmed=load(snap)
            confirmed['candidates'].append(dict(id='kp_second', expression='flinch', selection_status='approved'))
            save(snap, confirmed); self.plan['contentSnapshot']['sha256']=digest(snap)
        return second

    def test_multiple_actual_approved_expressions_are_allowed(self):
        self.add_second_insight()
        validate(self.plan, self.ep)

    def test_second_expression_still_needs_real_confirmation(self):
        self.add_second_insight(approved=False)
        with self.assertRaisesRegex(ValueError,'confirmed content point'):validate(self.plan,self.ep)

    def test_second_expression_frame_must_be_intact(self):
        second=self.add_second_insight()
        second['point']['frame_sha256']='wrong'
        with self.assertRaisesRegex(ValueError,'frame evidence changed'):validate(self.plan,self.ep)

    def test_same_point_cannot_be_repeated(self):
        second=self.add_second_insight()
        second['point']=copy.deepcopy(self.plan['segments'][1]['point'])
        with self.assertRaisesRegex(ValueError,'repeat'):validate(self.plan,self.ep)

    def current_timing(self, profile='comments_20261125', frames=(48, 96, 144)):
        self.plan['timingProfile']=profile
        self.plan['segments'][1]['stages']=[dict(stage=name,atFrame=n) for name,n in
            zip(['expression','explanation','example'],frames)]

    def test_three_distinct_reveals_with_current_intervals(self):
        self.current_timing(); validate(self.plan,self.ep)
        self.plan['segments'][1]['stages'][1]['atFrame']=97
        with self.assertRaisesRegex(ValueError,'1.6-second'):validate(self.plan,self.ep)

    def test_legacy_profile_keeps_1_8_second_intervals(self):
        self.current_timing('comments_20261124', (54, 108, 162)); validate(self.plan,self.ep)
        self.plan['segments'][1]['stages'][1]['atFrame']=109
        with self.assertRaisesRegex(ValueError,'1.8-second'):validate(self.plan,self.ep)

    def test_current_timing_rejects_combined_expression_and_explanation(self):
        self.plan['timingProfile']='comments_20261125'
        with self.assertRaisesRegex(ValueError,'three reveals'):validate(self.plan,self.ep)

    def test_fun_screen_is_total_69_frames_not_per_comment(self):
        self.current_timing()
        self.plan['segments'].append(dict(id='fun',kind='fun',startFrame=360,endFrame=429,
            start=12,end=14.3,duration=2.3,points=[dict(key='a'),dict(key='b')]))
        self.plan.update(totalFrames=429,duration=14.3)
        validate(self.plan,self.ep)
        self.plan['segments'][-1].update(endFrame=428,end=428/30,duration=68/30)
        self.plan.update(totalFrames=428,duration=428/30)
        with self.assertRaisesRegex(ValueError,'2.3 seconds'):validate(self.plan,self.ep)

    def test_A_direct_entry_has_no_hook(self):
        self.plan['segments'][1].update(variant='A',hook='')
        validate(self.plan, self.ep)

    def test_fun_before_insight_requires_current_user_instruction(self):
        fun=dict(id='fun',kind='fun',startFrame=30,endFrame=90,start=1,end=3,duration=2,points=[])
        self.plan['segments'].insert(1,fun)
        self.plan['segments'][2].update(startFrame=90,endFrame=420,start=3,end=14)
        self.plan.update(totalFrames=420,duration=14)
        with self.assertRaisesRegex(ValueError,'immediately'):validate(self.plan,self.ep)
        self.plan['editorialOverrides']=dict(allowFunBeforeInsight=True,userInstruction='把趣味评论在这版基础上加回来')
        validate(self.plan,self.ep)

    def test_missing_profile_remains_legacy(self):
        self.plan.pop('editProfile')
        with self.assertRaisesRegex(ValueError,'Unsupported scene'): validate(self.plan,self.ep)
        self.plan['segments'][1].update(kind='outro')
        validate(self.plan,self.ep)

    def test_rejects_unknown_profile(self):
        self.plan['editProfile']='other'
        with self.assertRaisesRegex(ValueError,'editProfile'):validate(self.plan,self.ep)

    def test_rejects_missing_payoff(self):
        self.plan['segments'][1]['insight']=''
        with self.assertRaisesRegex(ValueError,'deliver'):validate(self.plan,self.ep)

    def test_rejects_hook_in_original(self):
        self.plan['segments'][0]['hook']='Early hook'
        with self.assertRaisesRegex(ValueError,'after the original'):validate(self.plan,self.ep)

    def test_rejects_question_in_A(self):
        self.plan['segments'][1]['variant']='A'
        with self.assertRaisesRegex(ValueError,'Variant A'):validate(self.plan,self.ep)

    def test_rejects_unapproved_core(self):
        self.plan['segments'][1]['point']['contentPointId']='not-approved'
        with self.assertRaisesRegex(ValueError,'confirmed content point'):validate(self.plan,self.ep)

    def test_rejects_unbound_supplement(self):
        self.plan['supplementalComments'][0]['pointId']='not-approved'
        with self.assertRaisesRegex(ValueError,'Supplemental'):validate(self.plan,self.ep)

    def test_rejects_changed_comment_frame(self):
        Path(self.plan['segments'][1]['point']['frame_path']).write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError,'frame evidence changed'):validate(self.plan,self.ep)

    def test_rejects_changed_screenshot(self):
        Path(self.plan['assets'][0]['source']).write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError,'fingerprint'):validate(self.plan,self.ep)

    def test_rejects_missing_tail_frames(self):
        p=copy.deepcopy(self.plan); film=dict(p['segments'][1],id='film',kind='film',media='original',sourceFrames=30,
             tailHoldFrames=0,startFrame=360,endFrame=390,start=12,end=13,duration=1)
        p['segments'].append(film);p.update(totalFrames=390,duration=13)
        with self.assertRaisesRegex(ValueError,'24 extra'):validate(p,self.ep)

    def test_preview_config_and_handoff_preserve_existing_delivery(self):
        generated=self.ep/'generated';generated.mkdir()
        for name in ['current_delivery.json','handoff.json','execution_recipe.json']:
            save(generated/name,dict(historical=name))
        (generated/'handoff.md').write_text('historical handoff',encoding='utf8')
        baseline={p:digest(p) for p in [*generated.iterdir(),self.ep/'episode.json']}
        v=self.ep/'preview_v001';save(v/'edit_plan.json',self.plan)
        result=configure(self.ep,'production','preview_v001',preview=True)
        self.assertEqual(Path(result['recipe']),v/'execution_recipe.json')
        self.assertEqual(load(v/'handoff.json')['confirmed_expressions'],["don't care at all"])
        self.assertTrue(all(digest(p)==h for p,h in baseline.items()))
        inputs=load(v/'execution_recipe.json')['steps'][0]['inputs']
        self.assertIn(self.plan['contentSnapshot']['path'],inputs)
        self.assertIn(self.plan['segments'][1]['point']['frame_path'],inputs)

    def test_new_config_rejects_legacy_or_missing_profile_without_writing(self):
        for profile in ('legacy', None):
            plan=copy.deepcopy(self.plan)
            if profile is None:plan.pop('editProfile')
            else:plan['editProfile']=profile
            version='new_'+str(profile)
            save(self.ep/version/'edit_plan.json',plan)
            with self.assertRaisesRegex(ValueError,'explicit editProfile=retention_v1'):
                configure(self.ep,'production',version,preview=True)
            self.assertFalse((self.ep/version/'execution_recipe.json').exists())

    def test_profile_change_invalidates_cache(self):
        source=self.ep/'source.json';save(source,dict(editProfile='legacy'))
        worker=self.ep/'worker.py';worker.write_text('from pathlib import Path\nimport sys\nPath(sys.argv[1]).write_text("ok")')
        out=self.ep/'result.txt'
        recipe=dict(schema='xiaoqi-executor/1',phase='production',version='test',preview=True,
             source_sha256=self.plan['media']['original']['sha256'],steps=[dict(id='assets',
             command=[__import__('sys').executable,str(worker),str(out)],inputs=[str(source),str(worker)],outputs=[str(out)],needs=[])])
        path=self.ep/'recipe.json';save(path,recipe)
        self.assertEqual(execute(self.ep,path)['status'],'passed')
        self.assertEqual(execute(self.ep,path)['steps'][0]['status'],'cached')
        save(source,dict(editProfile='retention_v1'))
        self.assertEqual(execute(self.ep,path)['status'],'failed')
        self.assertEqual(out.read_text(),'ok')


if __name__=='__main__':unittest.main()

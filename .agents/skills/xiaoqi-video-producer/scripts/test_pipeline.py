"""Isolated executor behavior tests; never touch real library history or episodes."""
import contextlib, io, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from library import digest, load, save
from pipeline import configure, execute, exclusive, fingerprint, validate_recipe, write_handoff
from production_tasks import validate
from library import Library

class ExecutorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.ep = Path(self.tmp.name); self.source = self.ep / 'source.mp4'; self.source.write_bytes(b'source-fixture')
        save(self.ep / 'episode.json', dict(source_name='source.mp4', input_path=str(self.source), source_sha256=digest(self.source), status='editing', template='xiaoqi-english'))
        self.worker = self.ep / 'worker.py'
        self.worker.write_text('from pathlib import Path\nimport sys\np=Path(sys.argv[1]);p.write_text("ok")\n', encoding='utf8')
        self.out = self.ep / 'result.txt'; self.recipe_path = self.ep / 'generated/execution_recipe.json'
        self.recipe = dict(schema='xiaoqi-executor/1', phase='production', version='test_v001', source_sha256=digest(self.source), steps=[
            dict(id='first', command=[sys.executable, str(self.worker), str(self.out)], inputs=[str(self.source), str(self.worker)], outputs=[str(self.out)], needs=[])])
        save(self.recipe_path, self.recipe)
    def test_second_run_is_cached(self):
        self.assertEqual(execute(self.ep)['steps'][0]['status'], 'passed')
        before = self.out.stat().st_mtime_ns
        self.assertEqual(execute(self.ep)['steps'][0]['status'], 'cached')
        self.assertEqual(before, self.out.stat().st_mtime_ns)
    def test_changed_script_cannot_reuse_output(self):
        execute(self.ep); self.worker.write_text('raise Exception("changed")')
        self.assertEqual(execute(self.ep)['status'], 'failed'); self.assertEqual(self.out.read_text(), 'ok')
    def test_changed_source_rejected(self):
        self.source.write_bytes(b'changed')
        with self.assertRaises(ValueError): execute(self.ep)
    def test_unreceipted_output_is_not_adopted(self):
        self.out.write_text('historical')
        self.assertEqual(execute(self.ep)['status'], 'failed'); self.assertEqual(self.out.read_text(), 'historical')
    def test_tampered_output_rejected(self):
        execute(self.ep); self.out.write_text('tampered')
        self.assertEqual(execute(self.ep)['status'], 'failed'); self.assertEqual(self.out.read_text(), 'tampered')
    def test_dependency_resume_after_failure(self):
        flag = self.ep / 'ready'; out2 = self.ep / 'second.txt'
        worker2 = self.ep / 'worker2.py'
        worker2.write_text('from pathlib import Path\nimport sys\nassert Path(sys.argv[1]).exists()\nPath(sys.argv[2]).write_text("second")\n')
        self.recipe['steps'].append(dict(id='second', command=[sys.executable, str(worker2), str(flag), str(out2)], inputs=[str(worker2), str(self.out)], outputs=[str(out2)], needs=['first']))
        save(self.recipe_path, self.recipe)
        result = execute(self.ep); self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['steps'][0]['status'], 'passed')
        flag.touch(); result = execute(self.ep)
        self.assertEqual([r['status'] for r in result['steps']], ['cached', 'passed'])
    def test_partial_output_same_inputs_can_resume(self):
        flag = self.ep / 'continue'
        self.worker.write_text('from pathlib import Path\nimport sys\np=Path(sys.argv[1]);p.write_text("partial")\nassert Path(sys.argv[2]).exists()\np.write_text("ok")\n')
        self.recipe['steps'][0]['command'].append(str(flag)); save(self.recipe_path, self.recipe)
        self.assertEqual(execute(self.ep)['status'], 'failed'); flag.touch()
        self.assertEqual(execute(self.ep)['status'], 'passed')
    def test_dry_run_does_not_execute(self):
        self.assertEqual(execute(self.ep, dry_run=True)['status'], 'planned'); self.assertFalse(self.out.exists())
        self.assertFalse((self.ep / 'generated/handoff.json').exists())
    def test_dry_run_handles_unbuilt_dependencies(self):
        second = self.ep / 'second'
        self.recipe['steps'].append(dict(id='second', command=[sys.executable, str(self.worker), str(second)], inputs=[str(self.out)], outputs=[str(second)], needs=['first']))
        save(self.recipe_path, self.recipe)
        self.assertEqual([s['status'] for s in execute(self.ep, dry_run=True)['steps']], ['would_run', 'would_run'])
    def test_directory_membership_is_in_fingerprint(self):
        folder = self.ep / 'folder'; folder.mkdir(); before = fingerprint([folder]); (folder / 'added').touch()
        self.assertNotEqual(before, fingerprint([folder]))
    def test_one_runner_lock(self):
        with exclusive(self.ep):
            with self.assertRaises(ValueError): execute(self.ep)
    def test_output_cannot_escape_episode(self):
        self.recipe['steps'][0]['outputs'] = [str(self.ep.parent / 'outside')]
        with self.assertRaises(ValueError): validate_recipe(self.ep, self.recipe)
    def test_compact_logs(self):
        self.worker.write_text('from pathlib import Path\nimport sys\nprint("LARGE-LOG-" * 10000)\nPath(sys.argv[1]).write_text("ok")\n')
        result = execute(self.ep)
        self.assertLess(len(json.dumps(result)), 2500)
        self.assertGreater(Path(result['steps'][0]['log']).stat().st_size, 50000)
    def test_handoff_preserves_user_review_boundary(self):
        execute(self.ep); result = load(self.ep / 'generated/handoff.json')
        self.assertFalse(result['review_claims']['human_listening']); self.assertEqual(load(self.ep / 'episode.json')['status'], 'editing')
    def test_render_waits_for_actual_layout_review_record(self):
        self.recipe['steps'][0]['requires_layout_review'] = True; save(self.recipe_path,self.recipe)
        result=execute(self.ep)
        self.assertEqual(result['status'],'needs_layout_review');self.assertFalse(self.out.exists())
    def test_changed_review_evidence_is_rejected(self):
        v=self.ep/'test_v001';(v/'stills').mkdir(parents=True)
        (v/'stills/a.png').write_bytes(b'fixture');save(v/'layout_check.json',dict(errors=[],overflow=[]))
        evidence=fingerprint([v/'stills',v/'layout_check.json'])
        save(v/'layout_review.json',dict(visual_inspected=True,evidence=evidence))
        (v/'stills/a.png').write_bytes(b'changed')
        self.recipe['steps'][0]['requires_layout_review']=True;save(self.recipe_path,self.recipe)
        self.assertEqual(execute(self.ep)['status'],'needs_layout_review')
    def test_reviewed_evidence_can_resume(self):
        v=self.ep/'test_v001';(v/'stills').mkdir(parents=True)
        (v/'stills/a.png').write_bytes(b'fixture');save(v/'layout_check.json',dict(errors=[],overflow=[]))
        save(v/'layout_review.json',dict(visual_inspected=True,evidence=fingerprint([v/'stills',v/'layout_check.json'])))
        self.recipe['steps'][0]['requires_layout_review']=True;save(self.recipe_path,self.recipe)
        self.assertEqual(execute(self.ep)['status'],'passed')
    def test_library_status_write_updates_handoff(self):
        instance=object.__new__(Library)
        job=load(self.ep/'episode.json');job['episode_dir']=str(self.ep);job['status']='awaiting_films'
        job['events']=[dict(note='User confirmed the expressions; waiting for actual films')]
        instance.write_job(job)
        summary=load(self.ep/'generated/handoff.json')
        self.assertEqual(summary['library_status'],'awaiting_films')
        self.assertIn('waiting for actual films',summary['latest_note'])

if __name__ == '__main__': unittest.main()

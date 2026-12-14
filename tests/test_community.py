import json
import contextlib
import io
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from nexus_community.board import Board, iso
from nexus_community import receipts as r
from nexus_community.__main__ import demo, main


class BoardTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'ledger.sqlite3'
        self.t=datetime(2026,1,1,tzinfo=timezone.utc)
        self.b=Board(self.path,create=True,clock=lambda:self.t)
        self.addCleanup(lambda:self.b.close())
        self.b.observe('builder',80,iso(self.t));self.b.observe('reviewer',70,iso(self.t));self.b.observe('reserve',2,iso(self.t))
        self.b.new('task','Sample','Review the sample')
    def assigned(self):return self.b.assign('task','builder','reviewer')
    def delivered(self,passed=3,total=3):
        n=self.assigned();s=self.b.deliver('task',n,'builder','a'*40,passed,total);return n,s
    def test_recommend_is_read_only_and_reserve_is_excluded(self):
        before=self.b.status(),self.b.history('task')
        result=self.b.recommend('task')
        self.assertEqual(result['authority'],'suggestion_only')
        self.assertEqual(result['proposed'],{'implementer':'builder','reviewer':'reviewer'})
        self.assertEqual(next(s['availability'] for s in result['seats'] if s['id']=='reserve'),'reserve')
        self.assertEqual(before,(self.b.status(),self.b.history('task')))
    def test_recommend_busy_seats_and_insufficient_capacity(self):
        self.assigned();self.b.new('second','Second','Other task')
        self.b.observe('extra',95,iso(self.t))
        result=self.b.recommend('second')
        self.assertIsNone(result['proposed'])
        self.assertEqual(result['reason'],'fewer_than_two_eligible_seats')
        self.assertEqual([s['id'] for s in result['seats'] if s['availability']=='busy'],['builder','reviewer'])
    def test_recommend_deterministic_ties(self):
        self.b.observe('alpha',80,iso(self.t));self.b.observe('zeta',80,iso(self.t))
        self.assertEqual(self.b.recommend('task')['proposed'],{'implementer':'alpha','reviewer':'builder'})
    def test_recommend_stale_or_reset(self):
        self.t+=timedelta(seconds=1)
        self.b.observe('builder',90,iso(self.t),iso(self.t+timedelta(seconds=1)))
        self.t+=timedelta(seconds=1)
        result=self.b.recommend('task')
        self.assertIsNone(result['proposed'])
        self.assertEqual(result['seats'][0]['availability'],'stale')
        self.t+=timedelta(seconds=900)
        self.assertTrue(all(s['remaining'] is None for s in self.b.recommend('task')['seats']))
    def test_recommend_nonassignable_task(self):
        self.assigned()
        self.assertEqual(self.b.recommend('task')['reason'],'task_not_assignable')
        self.assertIsNone(self.b.recommend('task')['proposed'])
    def test_subsecond_future_observation(self):
        with self.assertRaises(r.Rejected):
            self.b.observe('future',80,(self.t+timedelta(microseconds=1)).isoformat())
    def test_handoff_rejects_digest_mismatch(self):
        self.delivered();self.b.db.execute('UPDATE attempts SET delivery=?',(b'{}',))
        with self.assertRaises(r.Rejected):self.b.handoff('task')
    def test_successful_cycle(self):
        n,s=self.delivered();h=self.b.handoff('task');self.assertEqual(h['seat'],'reviewer');self.assertEqual(h['delivery_sha256'],s)
        self.b.review('task',n,'reviewer','a'*40,s,'PASS','Reviewed')
        self.assertEqual(self.b.status()['tasks'][0]['state'],'ACCEPTED')
        self.assertEqual([e['kind'] for e in self.b.history('task')],['CREATED','ASSIGNED','DELIVERED','PASS'])
    def test_reserve_refused(self):
        with self.assertRaises(r.Rejected):self.b.assign('task','reserve','reviewer')
        self.assertEqual(self.b.status()['tasks'][0]['state'],'QUEUED')
    def test_unknown_refused(self):
        with self.assertRaises(r.Rejected):self.b.assign('task','missing','reviewer')
    def test_stale_refused(self):
        self.t+=timedelta(seconds=900)
        with self.assertRaises(r.Rejected):self.assigned()
        self.assertTrue(all(s['remaining'] is None for s in self.b.status()['seats']))
    def test_reset_not_refill(self):
        self.t+=timedelta(seconds=1);self.b.observe('builder',90,iso(self.t),iso(self.t+timedelta(seconds=10)))
        self.t+=timedelta(seconds=10)
        with self.assertRaises(r.Rejected):self.assigned()
    def test_future_observation(self):
        with self.assertRaises(r.Rejected):self.b.observe('builder',90,iso(self.t+timedelta(seconds=1)))
    def test_older_and_conflicting_observation(self):
        with self.assertRaises(r.Rejected):self.b.observe('builder',1,iso(self.t-timedelta(seconds=1)))
        with self.assertRaises(r.Rejected):self.b.observe('builder',1,iso(self.t))
        self.assertEqual(self.b.observe('builder',80,iso(self.t)),'UNCHANGED')
    def test_no_self_review(self):
        with self.assertRaises(r.Rejected):self.b.assign('task','builder','builder')
    def test_no_double_booking(self):
        self.assigned();self.b.new('second','Second','Second task')
        self.b.observe('extra',95,iso(self.t))
        with self.assertRaises(r.Rejected):self.b.assign('second','extra','builder')
    def test_wrong_owner(self):
        n=self.assigned()
        with self.assertRaises(r.Rejected):self.b.deliver('task',n,'reviewer','a'*40,3,3)
    def test_delivery_duplicate_and_collision(self):
        n,s=self.delivered();self.assertEqual(self.b.deliver('task',n,'builder','a'*40,3,3),s)
        with self.assertRaises(r.Rejected):self.b.deliver('task',n,'builder','b'*40,3,3)
        self.assertEqual(sum(e['kind']=='DELIVERED' for e in self.b.history('task')),1)
    def test_review_exact_binding(self):
        n,s=self.delivered()
        for reviewer,build,digest in [('builder','a'*40,s),('reviewer','b'*40,s),('reviewer','a'*40,'b'*64)]:
            with self.assertRaises(r.Rejected):self.b.review('task',n,reviewer,build,digest,'PASS','No')
        self.assertEqual(self.b.status()['tasks'][0]['state'],'REVIEW')
    def test_failed_tests_cannot_pass(self):
        n,s=self.delivered(2,3)
        with self.assertRaises(r.Rejected):self.b.review('task',n,'reviewer','a'*40,s,'PASS','No')
    def test_zero_tests_cannot_pass(self):
        n,s=self.delivered(0,0)
        with self.assertRaises(r.Rejected):self.b.review('task',n,'reviewer','a'*40,s,'PASS','No')
    def test_review_retry_and_terminal(self):
        n,s=self.delivered();v=self.b.review('task',n,'reviewer','a'*40,s,'PASS','Reviewed')
        self.assertEqual(self.b.review('task',n,'reviewer','a'*40,s,'PASS','Reviewed'),v)
        with self.assertRaises(r.Rejected):self.b.review('task',n,'reviewer','a'*40,s,'REVISE','Different')
        with self.assertRaises(r.Rejected):self.assigned()
        self.assertEqual(sum(e['kind']=='PASS' for e in self.b.history('task')),1)
    def test_revision_and_reopen(self):
        n,s=self.delivered(1,2);self.b.review('task',n,'reviewer','a'*40,s,'REVISE','One test failed')
        with Board(self.path,clock=lambda:self.t) as reopened:
            self.assertEqual(reopened.assign('task','builder','reviewer'),2)
            with self.assertRaises(r.Rejected):reopened.deliver('task',1,'builder','a'*40,1,2)
            z=reopened.deliver('task',2,'builder','c'*40,2,2)
            reopened.review('task',2,'reviewer','c'*40,z,'PASS','Revised')
        self.assertEqual(self.b.status()['tasks'][0]['state'],'ACCEPTED')
    def test_blocked_terminal(self):
        n,s=self.delivered();self.b.review('task',n,'reviewer','a'*40,s,'BLOCKED','Missing prerequisite')
        self.assertEqual(self.b.status()['tasks'][0]['state'],'BLOCKED')
        with self.assertRaises(r.Rejected):self.assigned()
    def test_no_init_overwrite(self):
        with self.assertRaises(r.Rejected):Board(self.path,create=True)
    def test_concurrent_connections_no_duplicate_assignment(self):
        with Board(self.path,clock=lambda:self.t) as second:
            self.assigned()
            with self.assertRaises(r.Rejected):second.assign('task','builder','reviewer')
        self.assertEqual(sum(e['kind']=='ASSIGNED' for e in self.b.history('task')),1)
    def test_manual_recording_allowed_after_capacity_expiry(self):
        n=self.assigned();self.t+=timedelta(hours=1)
        s=self.b.deliver('task',n,'builder','a'*40,1,1)
        self.b.review('task',n,'reviewer','a'*40,s,'PASS','Historical result')
        self.assertEqual(self.b.status()['tasks'][0]['state'],'ACCEPTED')
    def test_rollback_preserves_state(self):
        n=self.assigned()
        with self.assertRaises(r.Rejected):self.b.deliver('task',n,'builder','a'*40,4,3)
        self.assertEqual(self.b.status()['tasks'][0]['state'],'ASSIGNED')
    def test_review_rejects_changed_delivery_bytes(self):
        n,s=self.delivered();self.b.db.execute('UPDATE attempts SET delivery=?',(b'{}',))
        with self.assertRaises(r.Rejected):self.b.review('task',n,'reviewer','a'*40,s,'PASS','No')
    def test_clock_rollback(self):
        self.t-=timedelta(seconds=1)
        with self.assertRaises(r.Rejected):self.assigned()
    def test_invalid_ids_counts_text(self):
        for args in [('a/b','x','x'),('x','', 'x'),('x','x','\x00')]:
            with self.assertRaises(r.Rejected):self.b.new(*args)
        with self.assertRaises(r.Rejected):self.b.observe('bad',True,iso(self.t))
        with self.assertRaises(r.Rejected):self.b.observe('bad',101,iso(self.t))
        with self.assertRaises(r.Rejected):self.b.observe('bad',10,'2026-01-01T00:00:00')
    def test_operator_block_releases_tracking_slot(self):
        self.assigned();self.b.block('task','Unavailable seat; operator confirmed no external work continues')
        self.assertEqual(self.b.status()['tasks'][0]['state'],'BLOCKED')
        self.b.new('next','Next','Other task');self.assertEqual(self.b.assign('next','builder','reviewer'),1)
        with self.assertRaises(r.Rejected):self.b.deliver('task',1,'builder','a'*40,1,1)
    def test_evidence_retains_prior_attempt_and_review(self):
        n,s=self.delivered(1,2);self.b.review('task',n,'reviewer','a'*40,s,'REVISE','One check failed')
        self.b.assign('task','builder','reviewer');e=self.b.evidence('task')
        self.assertEqual(len(e),2);self.assertEqual(e[0]['review']['verdict'],'REVISE')
        self.assertEqual(e[0]['delivery_sha256'],s);self.assertNotIn('delivery',e[1])
    def test_evidence_rejects_corrupt_receipt(self):
        n,s=self.delivered();self.b.db.execute('UPDATE attempts SET delivery=?',(b'{}',))
        with self.assertRaises(r.Rejected):self.b.evidence('task')
    def test_demo(self):
        d=demo();self.assertTrue(d['fixture_only']);self.assertEqual(d['final']['tasks'][0]['state'],'ACCEPTED')
        self.assertEqual(d['final']['tasks'][0]['attempt'],2)

class ReleaseDemoTest(unittest.TestCase):
    def test_demo_is_repeatable_and_evidences_both_attempts(self):
        first=demo();self.assertEqual(first,demo())
        self.assertIn('reserve',first['reserve_refusal'])
        self.assertEqual([a['review']['verdict'] for a in first['evidence']],['REVISE','PASS'])
    def test_html_demo_fixture_and_escaping(self):
        from nexus_community.demo_report import render
        d=demo();d['evidence'][0]['review']['note']='<script>not markup</script>'
        html=render(d)
        self.assertIn('&lt;script&gt;not markup&lt;/script&gt;',html)
        self.assertNotIn('<script>',html)
        self.assertNotIn('http://',html);self.assertNotIn('https://',html)
        self.assertIn('Reproducible synthetic demonstration',html)
        with self.assertRaises(ValueError):render({'fixture_only':False})
    def test_cli_current_observation_and_recommend(self):
        with tempfile.TemporaryDirectory() as folder:
            db=str(Path(folder)/'demo.sqlite3')
            def call(*args):
                out=io.StringIO()
                with contextlib.redirect_stdout(out):code=main(['--db',db,*args])
                self.assertEqual(code,0);return json.loads(out.getvalue())
            call('init');call('new','task','Title','Objective')
            call('observe','builder','85','--observed-now');call('observe','reviewer','60','--observed-now')
            self.assertEqual(call('recommend','task')['proposed'],{'implementer':'builder','reviewer':'reviewer'})
    def test_cli_html_demo(self):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):code=main(['demo','--format','html'])
        self.assertEqual(code,0);self.assertIn('<!doctype html>',out.getvalue())

class ReceiptsTest(unittest.TestCase):
    def test_canonical_round_trip(self):
        obj=r.delivery('task',1,'builder','a'*40,1,1);raw=r.canonical(obj)
        self.assertEqual(r.decode(raw),obj);self.assertEqual(len(r.digest(raw)),64)
    def test_noncanonical_or_duplicate(self):
        for raw in [b'{"a":1,"a":2}\n',b'{"a": NaN}\n',b'{"a": 1}\n',b'\xff',b'a'*8193]:
            with self.assertRaises(r.Rejected):r.decode(raw)
    def test_invalid_numeric_and_digest(self):
        with self.assertRaises(r.Rejected):r.delivery('task',True,'builder','a'*40,1,1)
        with self.assertRaises(r.Rejected):r.review('task',1,'reviewer','a'*40,'bad','PASS','Review')
    def test_review_bounds(self):
        with self.assertRaises(r.Rejected):r.review('task',1,'reviewer','a'*40,'b'*64,'RUN','Review')
        with self.assertRaises(r.Rejected):r.review('task',1,'reviewer','a'*40,'b'*64,'PASS','x'*1001)

if __name__=='__main__':unittest.main()

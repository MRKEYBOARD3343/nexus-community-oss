"""Command line for supervised coordination. Never invokes another process."""
import argparse
import json
import sqlite3
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from .board import Board, iso, now_utc
from .receipts import Rejected, digest


def demo():
    # Clearly synthetic reports; no model invocation or actual software review.
    with tempfile.TemporaryDirectory(prefix='nexus-community-demo-') as d:
        db=Path(d)/'board.sqlite3'
        # Fixed synthetic clock makes the public demo reproducible, not live.
        clock=lambda: datetime(2026,1,1,12,0,tzinfo=timezone.utc)
        stamp=iso(clock())
        with Board(db,create=True,clock=clock) as b:
            for seat,pct in [('builder',80),('reviewer',70),('reserved',2)]: b.observe(seat,pct,stamp)
            b.new('docs-demo','Improve sample documentation','Demonstrate a manual revision and review workflow.')
            plan=b.recommend('docs-demo')
            try:
                b.assign('docs-demo','reserved','reviewer')
            except Rejected as exc:
                reserve_refusal=str(exc)
            else:
                raise RuntimeError('demo reserve guard failed')
            n=b.assign('docs-demo','builder','reviewer')
            v1=digest(b'synthetic candidate one'); s=b.deliver('docs-demo',n,'builder',v1,2,3)
            b.review('docs-demo',n,'reviewer',v1,s,'REVISE','Synthetic example: one reported check failed.')
        with Board(db,clock=clock) as b:
            n=b.assign('docs-demo','builder','reviewer')
            v2=digest(b'synthetic candidate two');s=b.deliver('docs-demo',n,'builder',v2,3,3)
            handoff=b.handoff('docs-demo')
            b.review('docs-demo',n,'reviewer',v2,s,'PASS','Synthetic example: all three reported checks pass.')
            return {'fixture_only':True,'recommendation':plan,'reserve_refusal':reserve_refusal,
                    'review_handoff':handoff,'final':b.status(),'history':b.history('docs-demo'),
                    'evidence':b.evidence('docs-demo')}


def parser():
    p=argparse.ArgumentParser(description='Nexus Community: local, supervised coordination')
    p.add_argument('--db',default='nexus.sqlite3',help='local ledger path')
    sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('init');sub.add_parser('status')
    q=sub.add_parser('demo');q.add_argument('--format',choices=['json','html'],default='json')
    q=sub.add_parser('observe');q.add_argument('seat');q.add_argument('remaining',type=int);when=q.add_mutually_exclusive_group(required=True);when.add_argument('--observed');when.add_argument('--observed-now',action='store_true',help='record a manual observation made now');q.add_argument('--reset')
    q=sub.add_parser('new');q.add_argument('task');q.add_argument('title');q.add_argument('objective')
    q=sub.add_parser('assign');q.add_argument('task');q.add_argument('implementer');q.add_argument('reviewer')
    q=sub.add_parser('deliver');q.add_argument('task');q.add_argument('attempt',type=int);q.add_argument('owner');q.add_argument('candidate');q.add_argument('passed',type=int);q.add_argument('total',type=int)
    q=sub.add_parser('review');q.add_argument('task');q.add_argument('attempt',type=int);q.add_argument('reviewer');q.add_argument('candidate');q.add_argument('delivery_sha');q.add_argument('verdict',choices=['PASS','REVISE','BLOCKED']);q.add_argument('note')
    q=sub.add_parser('block');q.add_argument('task');q.add_argument('reason')
    for name in ('handoff','history','evidence','recommend'):
        q=sub.add_parser(name);q.add_argument('task')
    return p


def main(argv=None):
    a=parser().parse_args(argv)
    try:
        if a.cmd=='demo':
            result=demo()
            if a.format=='html':
                from .demo_report import render
                print(render(result));return 0
        else:
            with Board(a.db,create=a.cmd=='init') as b:
                if a.cmd=='init': result={'initialized':True}
                elif a.cmd=='observe': result={'status':b.observe(a.seat,a.remaining,iso(now_utc()) if a.observed_now else a.observed,a.reset)}
                elif a.cmd=='new': b.new(a.task,a.title,a.objective);result={'state':'QUEUED'}
                elif a.cmd=='assign': result={'attempt':b.assign(a.task,a.implementer,a.reviewer)}
                elif a.cmd=='deliver': result={'delivery_sha256':b.deliver(a.task,a.attempt,a.owner,a.candidate,a.passed,a.total)}
                elif a.cmd=='review': result={'review_sha256':b.review(a.task,a.attempt,a.reviewer,a.candidate,a.delivery_sha,a.verdict,a.note)}
                elif a.cmd=='status': result=b.status()
                elif a.cmd=='recommend': result=b.recommend(a.task)
                elif a.cmd=='handoff': result=b.handoff(a.task)
                elif a.cmd=='history': result=b.history(a.task)
                elif a.cmd=='evidence': result=b.evidence(a.task)
                elif a.cmd=='block': b.block(a.task,a.reason);result={'state':'BLOCKED'}
        print(json.dumps(result,indent=2,ensure_ascii=True))
        return 0
    except (Rejected,OSError,sqlite3.Error) as exc:
        print('Nexus: '+str(exc),file=sys.stderr);return 2

if __name__=='__main__': raise SystemExit(main())

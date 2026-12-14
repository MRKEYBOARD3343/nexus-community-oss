"""Manual task ledger. No agents are launched; no provider capacity is inferred.

SQLite transactions prevent competing local writes from overwriting an attempt.
This is a single trusted operator tool, not a multi-user security boundary.
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from . import receipts as r

FRESH_SECONDS = 900
RESERVE = 10
VERSION = 1
SCHEMA = '''
CREATE TABLE seats(id TEXT PRIMARY KEY, remaining INTEGER NOT NULL,
  observed TEXT NOT NULL, reset TEXT, CHECK(remaining BETWEEN 0 AND 100));
CREATE TABLE tasks(id TEXT PRIMARY KEY, title TEXT NOT NULL, objective TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('QUEUED','ASSIGNED','REVIEW','REVISE','ACCEPTED','BLOCKED')),
  attempt INTEGER NOT NULL DEFAULT 0, implementer TEXT, reviewer TEXT);
CREATE TABLE attempts(task TEXT NOT NULL REFERENCES tasks(id), number INTEGER NOT NULL,
  implementer TEXT NOT NULL, reviewer TEXT NOT NULL, delivery BLOB, delivery_sha TEXT,
  review BLOB, review_sha TEXT, PRIMARY KEY(task,number), CHECK(implementer<>reviewer));
CREATE TABLE events(seq INTEGER PRIMARY KEY, at TEXT NOT NULL, kind TEXT NOT NULL,
  task TEXT, attempt INTEGER, detail TEXT NOT NULL);
'''


def now_utc():
    return datetime.now(timezone.utc)


def parse_time(value):
    if type(value) is not str or len(value) > 40:
        raise r.Rejected('expected ISO-8601 timestamp with UTC offset')
    try:
        t = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if t.tzinfo is None:
            raise ValueError('missing offset')
        return t.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise r.Rejected('invalid timezone-aware timestamp') from exc


def iso(t):
    if t.tzinfo is None:
        raise r.Rejected('clock must be timezone-aware')
    return t.astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')


class Board:
    def __init__(self, path, *, create=False, clock=now_utc):
        self.path = Path(path)
        if create and self.path.exists():
            raise r.Rejected('ledger already exists; refusing to overwrite')
        if not create and not self.path.is_file():
            raise r.Rejected('ledger missing; initialize explicitly')
        self.clock = clock
        # Exclusive file creation for init; SQLite handles existing file locking.
        if create:
            with self.path.open('xb'):
                pass
        self.db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        try:
            if create:
                self.db.executescript('BEGIN IMMEDIATE;\n' + SCHEMA + '\nPRAGMA user_version=1; COMMIT;')
            elif self.db.execute('PRAGMA user_version').fetchone()[0] != VERSION:
                raise r.Rejected('unsupported ledger schema')
        except Exception:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def __enter__(self): return self
    def __exit__(self, *exc): self.close()

    @contextmanager
    def tx(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            if self.db.in_transaction:
                self.db.execute('ROLLBACK')
            raise

    def _event(self, kind, task, attempt, detail):
        self.db.execute('INSERT INTO events(at,kind,task,attempt,detail) VALUES(?,?,?,?,?)',
                        (iso(self.clock()), kind, task, attempt, detail))

    def observe(self, seat, remaining, observed, reset=None):
        r.ident(seat); r.integer(remaining, 0, 100)
        t = parse_time(observed); current = self.clock()
        if t > current:
            raise r.Rejected('future observation')
        t = t.replace(microsecond=0)
        end = parse_time(reset).replace(microsecond=0) if reset is not None else None
        if end is not None and end <= t:
            raise r.Rejected('reset must follow observation')
        record = (seat, remaining, iso(t), iso(end) if end else None)
        with self.tx():
            prev = self.db.execute('SELECT * FROM seats WHERE id=?',(seat,)).fetchone()
            if prev:
                if t < parse_time(prev['observed']):
                    raise r.Rejected('older quota observation')
                if iso(t) == prev['observed']:
                    if tuple(prev) == record: return 'UNCHANGED'
                    raise r.Rejected('conflicting observation timestamp')
            self.db.execute('INSERT INTO seats VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET remaining=excluded.remaining,observed=excluded.observed,reset=excluded.reset',record)
            self._event('CAPACITY',None,None,seat)
        return 'RECORDED'

    def _capacity(self, seat, at=None):
        row = self.db.execute('SELECT * FROM seats WHERE id=?',(seat,)).fetchone()
        if not row: return {'id':seat,'status':'unknown','remaining':None}
        d = dict(row); t = self.clock() if at is None else at
        age = (t-parse_time(d['observed'])).total_seconds()
        if age < 0 or age >= FRESH_SECONDS or (d['reset'] and t >= parse_time(d['reset'])):
            return {**d,'status':'stale','remaining':None}
        return {**d,'status':'reserve' if d['remaining'] < RESERVE else 'reported'}

    def new(self, task, title, objective):
        r.ident(task); r.text(title,120); r.text(objective,1600)
        with self.tx():
            if self.db.execute('SELECT 1 FROM tasks WHERE id=?',(task,)).fetchone():
                raise r.Rejected('task already exists')
            self.db.execute('INSERT INTO tasks(id,title,objective,state) VALUES(?,?,?,?)',(task,title,objective,'QUEUED'))
            self._event('CREATED',task,0,'queued')

    def _task(self, task):
        r.ident(task)
        row=self.db.execute('SELECT * FROM tasks WHERE id=?',(task,)).fetchone()
        if not row: raise r.Rejected('unknown task')
        return row

    def recommend(self, task):
        """Read-only suggestion; never assigns, spends quota or estimates tokens."""
        with self.tx():
            row = self._task(task)
            at = self.clock()
            busy = set()
            for active in self.db.execute("SELECT implementer,reviewer FROM tasks WHERE state IN ('ASSIGNED','REVIEW')"):
                busy.update(active)
            seats = []
            for seat in self.db.execute('SELECT id FROM seats ORDER BY id'):
                cap = self._capacity(seat[0], at=at)
                reason = cap['status'] if cap['status'] != 'reported' else ('busy' if seat[0] in busy else 'eligible')
                seats.append({'id':seat[0], 'remaining':cap['remaining'], 'availability':reason})
            eligible = sorted((s for s in seats if s['availability']=='eligible'),
                              key=lambda s: (-s['remaining'],s['id']))
            proposed = None
            if row['state'] not in ('QUEUED','REVISE'):
                reason = 'task_not_assignable'
            elif len(eligible)<2:
                reason = 'fewer_than_two_eligible_seats'
            else:
                reason = 'reported_capacity_order'
                proposed = {'implementer':eligible[0]['id'],'reviewer':eligible[1]['id']}
            return {'task':task,'state':row['state'],'observed_at':iso(at),
                    'authority':'suggestion_only','reason':reason,'proposed':proposed,'seats':seats,
                    'warning':'Manual reports only. Percentages are not comparable token budgets; check skill fit and quota scope before assigning.'}

    def assign(self, task, implementer, reviewer):
        r.ident(implementer); r.ident(reviewer)
        if implementer == reviewer: raise r.Rejected('distinct implementer/reviewer labels required')
        with self.tx():
            row=self._task(task)
            if row['state'] not in ('QUEUED','REVISE'): raise r.Rejected('task not assignable')
            at=self.clock()
            for seat in (implementer,reviewer):
                cap=self._capacity(seat, at=at)
                if cap['status']!='reported': raise r.Rejected(f'{seat}: capacity {cap["status"]}; no assignment')
                # One open assignment per seat; no implicit multitasking.
                if self.db.execute("SELECT 1 FROM tasks WHERE state IN ('ASSIGNED','REVIEW') AND (implementer=? OR reviewer=?)",(seat,seat)).fetchone():
                    raise r.Rejected(f'{seat}: existing open assignment')
            n=row['attempt']+1;r.integer(n,1,10000)
            self.db.execute('INSERT INTO attempts(task,number,implementer,reviewer) VALUES(?,?,?,?)',(task,n,implementer,reviewer))
            self.db.execute('UPDATE tasks SET state=?,attempt=?,implementer=?,reviewer=? WHERE id=?',('ASSIGNED',n,implementer,reviewer,task))
            self._event('ASSIGNED',task,n,f'{implementer} / {reviewer}')
            return n

    def _attempt(self, task, number):
        row=self._task(task); r.integer(number,1,10000)
        if row['attempt']!=number: raise r.Rejected('attempt is not current')
        a=self.db.execute('SELECT * FROM attempts WHERE task=? AND number=?',(task,number)).fetchone()
        if not a: raise r.Rejected('missing attempt')
        return row,a

    def deliver(self, task, number, owner, build, passed, total):
        obj=r.delivery(task,number,owner,build,passed,total);raw=r.canonical(obj);sha=r.digest(raw)
        with self.tx():
            row,a=self._attempt(task,number)
            if owner!=a['implementer']: raise r.Rejected('wrong implementer label')
            if a['delivery'] is not None:
                if a['delivery']==raw and a['delivery_sha']==sha: return sha
                raise r.Rejected('attempt already has different delivery')
            if row['state']!='ASSIGNED': raise r.Rejected('task not awaiting delivery')
            self.db.execute('UPDATE attempts SET delivery=?,delivery_sha=? WHERE task=? AND number=?',(raw,sha,task,number))
            self.db.execute('UPDATE tasks SET state=? WHERE id=?',('REVIEW',task))
            self._event('DELIVERED',task,number,sha)
        return sha

    def review(self, task, number, reviewer, build, delivery_sha, verdict, note):
        obj=r.review(task,number,reviewer,build,delivery_sha,verdict,note);raw=r.canonical(obj);sha=r.digest(raw)
        with self.tx():
            row,a=self._attempt(task,number)
            if reviewer!=a['reviewer'] or reviewer==a['implementer']: raise r.Rejected('wrong independent reviewer label')
            if a['delivery'] is None or a['delivery_sha']!=delivery_sha or r.digest(a['delivery'])!=delivery_sha:
                raise r.Rejected('delivery digest mismatch')
            d=r.decode(a['delivery'])
            if d['candidate']!=build: raise r.Rejected('candidate mismatch')
            if a['review'] is not None:
                if a['review']==raw and a['review_sha']==sha: return sha
                raise r.Rejected('attempt already has different review')
            if row['state']!='REVIEW': raise r.Rejected('task not awaiting review')
            if verdict=='PASS' and (d['tests_total']==0 or d['tests_passed']!=d['tests_total']):
                raise r.Rejected('PASS requires nonzero, fully passing reported tests')
            self.db.execute('UPDATE attempts SET review=?,review_sha=? WHERE task=? AND number=?',(raw,sha,task,number))
            state={'PASS':'ACCEPTED','REVISE':'REVISE','BLOCKED':'BLOCKED'}[verdict]
            self.db.execute('UPDATE tasks SET state=? WHERE id=?',(state,task))
            self._event(verdict,task,number,sha)
        return sha

    def block(self, task, reason):
        """Record an explicit operator stop; this does not cancel an external process."""
        r.text(reason, 1000)
        with self.tx():
            row=self._task(task)
            if row['state'] in ('ACCEPTED','BLOCKED'):
                raise r.Rejected('task already terminal')
            self.db.execute('UPDATE tasks SET state=? WHERE id=?',('BLOCKED',task))
            self._event('OPERATOR_BLOCKED',task,row['attempt'],reason)

    def evidence(self, task):
        """Return recorded receipt objects with digest checks. Local data only."""
        with self.tx():
            self._task(task)
            out=[]
            for row in self.db.execute('SELECT * FROM attempts WHERE task=? ORDER BY number',(task,)):
                item={'attempt':row['number'],'implementer':row['implementer'],'reviewer':row['reviewer']}
                for kind in ('delivery','review'):
                    raw,sha=row[kind],row[kind+'_sha']
                    if raw is not None:
                        if r.digest(raw)!=sha: raise r.Rejected(kind+' receipt digest mismatch')
                        item[kind]=r.decode(raw);item[kind+'_sha256']=sha
                out.append(item)
            return out

    def status(self):
        with self.tx():
            at=self.clock()
            seats=[self._capacity(x[0], at=at) for x in self.db.execute('SELECT id FROM seats ORDER BY id')]
            tasks=[dict(x) for x in self.db.execute('SELECT * FROM tasks ORDER BY id')]
            return {'authority':'manual_local_tracking','seats':seats,'tasks':tasks,
                    'warning':'Reported capacity and receipts are operator-entered, not authenticated or live.'}

    def handoff(self, task):
        with self.tx():
            row=self._task(task)
            if row['state'] not in ('ASSIGNED','REVIEW'): raise r.Rejected('no open handoff')
            a=self.db.execute('SELECT * FROM attempts WHERE task=? AND number=?',(task,row['attempt'])).fetchone()
            result={'task':task,'attempt':row['attempt'],'title':row['title'],'objective':row['objective'],
                    'role':'implement' if row['state']=='ASSIGNED' else 'review',
                    'seat':a['implementer'] if row['state']=='ASSIGNED' else a['reviewer'],
                    'warning':'Manual handoff only. No execution authority. Share only after checking for private data.'}
            if a['delivery'] is not None:
                if r.digest(a['delivery']) != a['delivery_sha']:
                    raise r.Rejected('delivery receipt digest mismatch')
                result['delivery']=r.decode(a['delivery']); result['delivery_sha256']=a['delivery_sha']
            return result

    def history(self, task):
        with self.tx():
            self._task(task)
            return [dict(x) for x in self.db.execute('SELECT * FROM events WHERE task=? ORDER BY seq',(task,))]

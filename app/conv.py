"""Saved Ask conversations (local only, private folder: data-private/conversations.sqlite).
Turns may quote ESV text in the AI answer, so this file is private like the other ESV material and never leaves this computer."""
import json, sqlite3, threading, time, uuid
from pathlib import Path

class Conversations:
    def __init__(self, path):
        self.path = Path(path); self.lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as d:
            d.executescript("""create table if not exists conversation(id text primary key, title text, created text, updated text, summary text, summary_upto integer default 0);
                               create table if not exists turn(id integer primary key, conv_id text, seq integer, role text, text text, context text, meta text, created text);
                               create index if not exists turn_conv on turn(conv_id, seq);""")
            cols = [r[1] for r in d.execute('pragma table_info(conversation)')]
            if 'scope' not in cols: d.execute('alter table conversation add column scope text')   # context filter (+ Context), JSON
    def db(self):
        d = sqlite3.connect(str(self.path), timeout=5); d.row_factory = sqlite3.Row; return d
    @staticmethod
    def now(): return time.strftime('%Y-%m-%dT%H:%M:%S')
    def create(self, title=None):
        cid = uuid.uuid4().hex[:12]; n = self.now()
        with self.lock, self.db() as d: d.execute('insert into conversation(id,title,created,updated) values(?,?,?,?)', (cid, title or 'New chat', n, n))
        return cid
    def exists(self, cid):
        with self.db() as d: return bool(cid and d.execute('select 1 from conversation where id=?', (cid,)).fetchone())
    def list(self, limit=100):
        with self.db() as d:
            return [dict(r) for r in d.execute("""select c.id, c.title, c.created, c.updated, (select count(*) from turn t where t.conv_id=c.id and t.role='user') turns
                                                  from conversation c order by c.updated desc limit ?""", (int(limit),))]
    def get(self, cid):
        with self.db() as d:
            c = d.execute('select * from conversation where id=?', (cid,)).fetchone()
            if not c: return None
            turns = [dict(r) for r in d.execute('select seq, role, text, context, meta, created from turn where conv_id=? order by seq', (cid,))]
        for t in turns:
            t['context'] = json.loads(t['context']) if t['context'] else None; t['meta'] = json.loads(t['meta']) if t['meta'] else None
        out = {'conversation': dict(c), 'turns': turns}
        try: out['scope'] = json.loads(c['scope']) if 'scope' in c.keys() and c['scope'] else None
        except ValueError: out['scope'] = None
        return out
    def turns(self, cid):
        with self.db() as d: return [dict(r) for r in d.execute('select seq, role, text from turn where conv_id=? order by seq', (cid,))]
    def add(self, cid, role, text, context=None, meta=None):
        with self.lock, self.db() as d:
            seq = (d.execute('select max(seq) from turn where conv_id=?', (cid,)).fetchone()[0] or 0) + 1
            d.execute('insert into turn(conv_id,seq,role,text,context,meta,created) values(?,?,?,?,?,?,?)',
                      (cid, seq, role, text, json.dumps(context) if context else None, json.dumps(meta) if meta else None, self.now()))
            if role == 'user' and seq == 1:
                d.execute('update conversation set title=? where id=?', ((text[:60] + ('…' if len(text) > 60 else '')), cid))
            d.execute('update conversation set updated=? where id=?', (self.now(), cid))
            return seq
    def get_scope(self, cid):
        with self.db() as d:
            r = d.execute('select scope from conversation where id=?', (cid,)).fetchone()
        try: return json.loads(r['scope']) if r and r['scope'] else None
        except ValueError: return None
    def set_scope(self, cid, scope):
        with self.lock, self.db() as d: d.execute('update conversation set scope=? where id=?', (json.dumps(scope) if scope else None, cid))
    def set_summary(self, cid, summary, upto):
        with self.lock, self.db() as d: d.execute('update conversation set summary=?, summary_upto=? where id=?', (summary, upto, cid))
    def delete(self, cid):
        with self.lock, self.db() as d:
            d.execute('delete from turn where conv_id=?', (cid,)); d.execute('delete from conversation where id=?', (cid,))

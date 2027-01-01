#!/usr/bin/env python3
"""BE-36 classified findings and fix tickets (Bible Explorer).
Stored in a separate writable SQLite file in the private data area (data-private/findings.sqlite, or BIBLE_PRIVATE_DIR/findings.sqlite).
The source databases (bible, ontology, private ESV) are never written by this module.
Tables: finding (one row per audit check or runtime panel that has findings), ticket (one fix ticket per finding), finding_event (history).
Only ids, refs, counts and labels are stored, never ESV or Study Bible text."""
import sqlite3, json, time, os, threading, re
from pathlib import Path

SCHEMA = """
create table if not exists finding(
  id text primary key,            -- check id (W4, O14...) or RT:<panel>
  check_id text not null,
  error_class text not null,      -- missing target, versification difference, duplicate, schema declaration mismatch, runtime panel mismatch, ...
  cause text,
  severity text not null,         -- error / warn / info
  object_type text,               -- affected object type or table
  source text,                    -- provenance
  count integer not null,
  examples text,                  -- JSON list of example ids/refs
  first_seen text not null,
  last_seen text not null,
  status text not null,           -- open / expected / fixed
  note text
);
create index if not exists finding_class on finding(error_class);
create index if not exists finding_sev on finding(severity);
create index if not exists finding_obj on finding(object_type);
create index if not exists finding_src on finding(source);
create index if not exists finding_status on finding(status);
create table if not exists ticket(
  id text primary key,            -- BE36-T01...
  finding_id text not null references finding(id),
  title text not null,
  class text not null,
  severity text not null,
  affected text,
  proposed_fix text,
  status text not null,           -- open / in progress / fixed / verified / won't fix
  verification text,
  priority integer not null default 50,
  created text not null,
  updated text not null
);
create index if not exists ticket_status on ticket(status);
create index if not exists ticket_finding on ticket(finding_id);
create index if not exists ticket_class on ticket(class);
create table if not exists finding_event(
  n integer primary key autoincrement, at text not null, finding_id text, event text, detail text
);
create index if not exists finding_event_fid on finding_event(finding_id);
"""

# check id -> (error_class, object_type/table, source, cause)
CLASSIFY = {
 'W1':  ('missing target', 'word', 'STEPBible TAHOT/TAGNT', 'word rows on a verse id missing from the spine'),
 'W1t': ('versification difference', 'word', 'STEPBible TAHOT', 'Hebrew Psalm superscriptions are numbered verse 0; the KJV spine has no verse 0'),
 'W4':  ('lemma link mismatch', 'word -> lemma', 'STEPBible TAHOT/TAGNT + TBESH/TBESG', 'word Strong number is the base or another disambiguated form; the lexicon lists only lettered forms (e.g. G2453 vs G2453G)'),
 'W6':  ('versification difference', 'verse', 'STEPBible', 'verses absent from the critical Greek text'),
 'W7':  ('duplicate', 'word', 'STEPBible', ''),
 'X1':  ('versification difference', 'xref', 'OpenBible.info', 'from verse 3 John 1:15 exists only in ESV/WEB numbering'),
 'X3':  ('versification difference', 'xref', 'OpenBible.info', 'target end 3 John 1:15 exists only in ESV/WEB numbering'),
 'O9':  ('versification difference', 'ontology Verse', 'WEB', '3 John 1:15 declared non-kjv-numbering'),
 'O12': ('versification difference', 'ontology edge', 'OpenBible.info', '3 John 1:15'),
 'O14': ('lemma link mismatch', 'ontology lemma_verse -> Lemma', 'STEPBible', 'lemma ids are base or other disambiguated Strong forms with no Lemma object (the lexicon lists only lettered forms); 14 rows have an empty lemma id'),
 'O14t': ('versification difference', 'ontology lemma_verse', 'STEPBible TAHOT', 'Psalm superscriptions numbered verse 0'),
 'O14v': ('missing target', 'ontology lemma_verse', 'STEPBible', ''),
 'O16': ('duplicate', 'ontology object', 'various', 'same type and label, different ids'),
 'O18': ('duplicate', 'ontology edge', 'Theographic / Grok extraction', 'symmetric relation stored in both directions'),
 'R1':  ('source reference error', 'reference entry_ref', 'Easton / Smith dictionaries (public domain)', 'references in the dictionary text that do not exist (typos, deuterocanonical books, Greek Esther numbering)'),
 'A3':  ('versification difference', 'alt_verse', 'Swete LXX / Vulgate / Delitzsch', 'source edition numbering differs from KJV numbering; stored under the KJV ref with the edition ref kept'),
 'E1':  ('versification difference', 'esv_verse', 'ESV (private)', '3 John 1:15'),
 'E2':  ('versification difference', 'verse', 'ESV (private)', 'verses the ESV omits'),
 'N1':  ('versification difference', 'study_note', 'ESV Study Bible (private)', '3 John 1:15'),
 'N2':  ('versification difference', 'study_note', 'ESV Study Bible (private)', '3 John 1:15'),
 'N5':  ('info', 'study_note', 'ESV Study Bible (private)', 'note range spans two books'),
 'N9':  ('id format variant', 'study_note', 'ESV Study Bible (private)', 'composite or suffixed note ids'),
 'N14': ('encoding convention', 'note_link', 'ESV Study Bible (private)', 'link end stored as <book>.<chapter>.999 (end of chapter) or as <book>.<start chapter>.<end chapter> for chapter ranges'),
 'N15': ('info', 'verse', 'ESV Study Bible (private)', 'verses with no study note'),
 'N16': ('versification difference', 'esv_xref', 'ESV (private)', '3 John 1:15'),
 'M2':  ('info', 'media', 'ESV Study Bible (private)', 'media without an anchor verse'),
 'W4r': ('lemma link mismatch', 'word -> lemma', 'STEPBible TAHOT/TAGNT + TBESH/TBESG', 'resolved by the word lookup through the base or lettered lexicon form'),
 'O14r': ('lemma link mismatch', 'ontology lemma_verse -> Lemma', 'STEPBible', 'lemma id is a base or lettered form of an existing Lemma object'),
 'PO2': ('schema declaration mismatch', 'private ontology object_type/relation', 'private ontology build', 'vocabulary tables exist but were not filled in the private layer'),
 'PO7': ('versification difference', 'private ontology edge', 'ESV Study Bible (private)', '3 John 1:15'),
 'PO8': ('missing target', 'private ontology Passage', 'ESV Study Bible (private)', ''),
}
EXPECTED = {'W1t', 'O14t', 'X1', 'X3', 'O9', 'O12', 'N1', 'N2', 'N16', 'PO7', 'E1', 'E2', 'A3', 'W6', 'O16', 'N5', 'N15', 'M2',
            'W4r', 'O14r',   # BE-50: lemma variants resolved by the word lookup
            'R1', 'O18'}     # BE-50: source reference typos in public-domain dictionaries; one symmetric link stored from two sources

def now(): return time.strftime('%Y-%m-%d %H:%M:%S')

class Findings:
    def __init__(self, path):
        self.path = str(path); self.lock = threading.RLock()
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.db() as c: c.executescript(SCHEMA)
    def db(self):
        c = sqlite3.connect(self.path, timeout=10); c.row_factory = sqlite3.Row
        c.execute('pragma foreign_keys=on'); return c
    def _safe_examples(self, ex):
        out = []
        for e in (ex or [])[:6]:
            s = json.dumps(e, ensure_ascii=False, default=str) if not isinstance(e, str) else e
            out.append(s[:160])
        return json.dumps(out, ensure_ascii=False)
    def record_audit(self, res):
        t = now()
        with self.lock, self.db() as c:
            seen = set()
            for r in res.get('checks', []):
                cid = r['id']; n = r['count']
                if n is None or n == 0 or n < 0:
                    row = c.execute('select status, count from finding where id=?', (cid,)).fetchone()
                    if row and row['status'] != 'fixed' and n == 0:
                        c.execute("update finding set status='fixed', count=0, last_seen=? where id=?", (t, cid))
                        c.execute('insert into finding_event(at, finding_id, event, detail) values (?,?,?,?)', (t, cid, 'cleared', 'check now reports 0'))
                    continue
                seen.add(cid)
                cls, obj, src, cause = CLASSIFY.get(cid, ('unclassified', '', '', ''))
                sev = r['severity'] if r['severity'] in ('error', 'warn', 'info') else 'warn'
                ex = self._safe_examples(r.get('examples'))
                row = c.execute('select status, count from finding where id=?', (cid,)).fetchone()
                if row:
                    st = row['status']
                    if st == 'fixed': st = 'open'
                    if st == 'open' and cid in EXPECTED: st = 'expected'   # BE-50: reviewed source differences
                    if st == 'expected':
                        c.execute("update ticket set status='verified', updated=? where finding_id=? and status='open'", (t, cid))
                    c.execute('update finding set count=?, last_seen=?, examples=?, severity=?, status=?, error_class=?, object_type=?, source=? where id=?',
                              (n, t, ex, sev, st, cls, obj, src, cid))
                else:
                    st = 'expected' if cid in EXPECTED else 'open'
                    c.execute('insert into finding(id, check_id, error_class, cause, severity, object_type, source, count, examples, first_seen, last_seen, status) values (?,?,?,?,?,?,?,?,?,?,?,?)',
                              (cid, cid, cls, cause, sev, obj, src, n, ex, t, t, st))
                    c.execute('insert into finding_event(at, finding_id, event, detail) values (?,?,?,?)', (t, cid, 'found', '%s rows' % n))
                self._ensure_ticket(c, cid)
    def record_runtime(self, items, forced=False):
        t = now()
        with self.lock, self.db() as c:
            for it in items:
                panel = it.get('panel', '?'); fid = 'RT:' + panel
                ex = '%s showed %s, expected %s (open %s, path %s)' % (panel, it.get('shows'), it.get('expected'), it.get('ref'), it.get('path'))
                row = c.execute('select count, examples from finding where id=?', (fid,)).fetchone()
                if row:
                    exs = json.loads(row['examples'] or '[]'); exs = (exs + [ex[:160]])[-6:]
                    c.execute("update finding set count=count+1, last_seen=?, examples=?, status=case when status='fixed' then 'open' else status end where id=?",
                              (t, json.dumps(exs, ensure_ascii=False), fid))
                else:
                    c.execute('insert into finding(id, check_id, error_class, cause, severity, object_type, source, count, examples, first_seen, last_seen, status) values (?,?,?,?,?,?,?,?,?,?,?,?)',
                              (fid, 'runtime', 'runtime panel mismatch', 'panel shows a different passage than the reader', 'error', 'UI panel: ' + panel, 'browser runtime check', 1,
                               json.dumps([ex[:160]], ensure_ascii=False), t, t, 'open'))
                self._ensure_ticket(c, fid)
    def _ensure_ticket(self, c, fid):
        if c.execute('select 1 from ticket where finding_id=?', (fid,)).fetchone(): return
        f = c.execute('select * from finding where id=?', (fid,)).fetchone()
        n = c.execute('select count(*) from ticket').fetchone()[0] + 1
        tid = 'BE36-T%02d' % n
        pr = 0 if fid.startswith('RT:') else {'error': 10, 'warn': 20, 'info': 30}.get(f['severity'], 40)
        status = 'verified' if f['status'] == 'expected' else 'open'   # BE-50: expected findings need no fix
        c.execute('insert into ticket(id, finding_id, title, class, severity, affected, proposed_fix, status, verification, priority, created, updated) values (?,?,?,?,?,?,?,?,?,?,?,?)',
                  (tid, fid, '%s: %s (%s rows)' % (fid, f['error_class'], f['count']), f['error_class'], f['severity'], f['object_type'], '', status, '', pr, now(), now()))
    def update_ticket(self, tid=None, finding_id=None, **kw):
        allowed = {k: v for k, v in kw.items() if k in ('status', 'verification', 'proposed_fix', 'title', 'priority') and v is not None}
        if not allowed: return False
        with self.lock, self.db() as c:
            if not tid and finding_id:
                r = c.execute('select id from ticket where finding_id=?', (finding_id,)).fetchone(); tid = r['id'] if r else None
            if not tid: return False
            sets = ', '.join(k + '=?' for k in allowed) + ', updated=?'
            c.execute('update ticket set ' + sets + ' where id=?', (*allowed.values(), now(), tid))
            if 'status' in allowed and finding_id is None:
                r = c.execute('select finding_id from ticket where id=?', (tid,)).fetchone()
                if r and allowed['status'] in ('fixed', 'verified'):
                    c.execute("update finding set status='fixed' where id=? and status='open'", (r['finding_id'],))
            return True
    def set_finding_status(self, fid, status, note=None):
        with self.lock, self.db() as c:
            c.execute('update finding set status=?, note=coalesce(?, note) where id=?', (status, note, fid))
    def summary(self):
        """BE-36: row counts by finding status, for the status bar and checker status.
        Open = findings still open (unresolved). Classified = expected / verified / fixed (reviewed, not a live problem).
        Data findings and runtime panel findings are counted separately."""
        out = {'open_errors': 0, 'open_warnings': 0, 'open_info': 0, 'classified_errors': 0, 'classified_warnings': 0, 'classified_info': 0,
               'open_findings': 0, 'classified_findings': 0, 'runtime_open': 0, 'runtime_classified': 0, 'by_status': {}}
        with self.lock, self.db() as c:
            rows = c.execute('select id, status, severity, count from finding').fetchall()
        for r in rows:
            st = r['status']; n = max(int(r['count'] or 0), 0)
            out['by_status'][st] = out['by_status'].get(st, 0) + 1
            is_open = st == 'open'
            if str(r['id']).startswith('RT:'):
                out['runtime_open' if is_open else 'runtime_classified'] += n; continue
            if str(r['id']).startswith('UI:'):   # UI tickets are not data rows: count the finding once while open
                if is_open: out['open_warnings'] += 1; out['open_findings'] += 1
                continue
            sev = r['severity'] if r['severity'] in ('error', 'warn', 'info') else 'warn'
            key = ('open_' if is_open else 'classified_') + {'error': 'errors', 'warn': 'warnings', 'info': 'info'}[sev]
            out[key] += n
            out['open_findings' if is_open else 'classified_findings'] += 1
        out['open'] = out['open_errors'] + out['open_warnings']
        out['classified'] = out['classified_errors'] + out['classified_warnings']
        return out

    def view(self, group='error_class'):
        col = group if group in ('error_class', 'severity', 'object_type', 'source', 'status') else 'error_class'
        with self.lock, self.db() as c:
            fs = [dict(r) for r in c.execute('select f.*, t.id ticket_id, t.status ticket_status, t.verification, t.proposed_fix from finding f left join ticket t on t.finding_id=f.id order by f.severity, f.id')]
            groups = [dict(r) for r in c.execute("select %s as key, count(*) findings, sum(count) rows, sum(status='open') as n_open from finding group by 1 order by rows desc" % col)]
            ts = [dict(r) for r in c.execute('select * from ticket order by priority, id')]
        for f in fs:
            try: f['examples'] = json.loads(f['examples'] or '[]')
            except Exception: pass
        by = {}
        for t in ts: by[t['status']] = by.get(t['status'], 0) + 1
        return {'store': self.path, 'group_by': col, 'groups': groups, 'findings': fs, 'tickets': ts, 'ticket_counts': by}

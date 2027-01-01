#!/usr/bin/env python3
"""BE-39 UI index helper: resolve a semantic UI id to its selector and the steps to open it.

Reads the UI index stored in the pseudo-ontology (data/ontology.sqlite tables ui_node, ui_alias, ui_link, ui_shot), read-only.
Aliases and deprecated ids are forwarded to the current id, as in Code Explorer's ui_ontology.py.

  python3 tools/ui_index.py tab-study-notes          # JSON: selector, steps to open, data types shown, screenshots
  python3 tools/ui_index.py notes --playwright       # also prints Playwright-style steps
  python3 tools/ui_index.py --list                   # compact list of ids (for help answers / small models)
  python3 tools/ui_index.py --shots tab-study-notes  # screenshots linked to this id
Python: import sys; sys.path.insert(0, 'tools'); from ui_index import resolve; resolve('study-notes')
"""
import sqlite3, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.environ.get('BIBLE_ONTOLOGY_DB') or os.path.join(ROOT, 'data', 'ontology.sqlite')

def _con(db=None):
    return sqlite3.connect('file:' + (db or DB) + '?mode=ro', uri=True)

def resolve_id(value, db=None):
    c = _con(db)
    cur = str(value or '').strip()
    seen = set()
    migrated = None
    try:
        while True:
            if cur in seen: return None, migrated
            seen.add(cur)
            row = c.execute('select id, deprecated_to from ui_node where id=?', (cur,)).fetchone()
            if row and not row[1]:
                return cur, migrated
            nxt = row[1] if row else None
            if not nxt:
                a = c.execute('select ui_id from ui_alias where alias=?', (cur,)).fetchone()
                nxt = a[0] if a else None
            if not nxt:
                return None, migrated
            migrated = migrated or str(value); cur = nxt
    finally:
        c.close()

def _node(c, nid):
    cur = c.execute('select * from ui_node where id=?', (nid,))
    r = cur.fetchone()
    return dict(zip([d[0] for d in cur.description], r)) if r else None

def resolve(value, db=None):
    nid, migrated = resolve_id(value, db)
    if not nid:
        return {'ok': False, 'id': value, 'error': 'unknown UI id'}
    c = _con(db)
    n = _node(c, nid)
    steps = []
    for st in json.loads(n['open_steps'] or '[]'):
        st = dict(st)
        if 'click' in st:
            t = _node(c, st['click'])
            st['selector'] = t['selector'] if t else None
            st['label'] = t['label'] if t else None
        steps.append(st)
    out = {'ok': True, 'id': nid, 'kind': n['kind'], 'label': n['label'], 'description': n['description'],
           'selector': n['selector'], 'fallback_selector': n['fallback_selector'], 'screen': n['screen'] or n['parent'],
           'nav_control': n['nav_control'], 'how_to_open': n['nav_instruction'], 'steps': steps,
           'drawer_title_prefix': n['title_prefix'], 'created_by_js': bool(n['dynamic']),
           'aliases': [a for (a,) in c.execute('select alias from ui_alias where ui_id=? order by alias', (nid,))],
           'shows': [t for (t,) in c.execute("select target from ui_link where ui_id=? and rel='shows' order by target", (nid,))],
           'contains': [t for (t,) in c.execute("select target from ui_link where ui_id=? and rel='contains' order by target", (nid,))],
           'screenshots': [f for (f,) in c.execute('select file from ui_shot where ui_id=? order by file', (nid,))],
           'version': n['version']}
    if migrated: out['migrated_from'] = migrated
    c.close()
    return out

def listing(db=None):
    c = _con(db)
    lines = []
    for kind in ('screen', 'focus'):
        lines.append(kind + 's:')
        for i, l, s in c.execute('select id, label, coalesce(screen, parent) from ui_node where kind=? order by id', (kind,)):
            lines.append(f'- {i}: {l}' + (f' [{s}]' if s else ''))
    c.close()
    return '\n'.join(lines)

if __name__ == '__main__':
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); sys.exit(0)
    if a[0] == '--list':
        print(listing()); sys.exit(0)
    if a[0] == '--shots':
        print('\n'.join(resolve(a[1]).get('screenshots', []))); sys.exit(0)
    r = resolve(a[0])
    if '--playwright' in a and r.get('ok'):
        pw = []
        for st in r['steps']:
            if 'click' in st: pw.append("click " + json.dumps(st['selector']) + "  # " + st['click'])
            elif 'select_verse' in st: pw.append("click \"#reader-body tr[data-o]\"  # select a verse")
            elif 'select_text' in st: pw.append("select text inside the reader")
            elif 'key' in st: pw.append("press " + st['key'])
        pw.append("wait for " + json.dumps(r['selector']) + " visible  # " + r['id'])
        r['script_steps'] = pw
    print(json.dumps(r, indent=1, ensure_ascii=False))

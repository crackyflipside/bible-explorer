#!/usr/bin/env python3
"""BE-39 UI index audit (read-only). Checks the UI index in data/ontology.sqlite against the web sources in app/static.

Checks:
  S1 every selector and fallback selector: each #id / .class / [attr=value] token exists in index.html or a static .js file
  S2 every focus area's screen exists and is a screen; every parent exists
  S3 every open_steps click/type/wait target and every nav_control exists
  S4 aliases do not collide with current ids; alias and deprecated_to targets exist
  S5 every ui_link source and target exists (ui node, or object type declared in object_type)
  S6 every ui_shot file exists in shots/ and links to an existing id
  S7 ids are lowercase slugs
Selector token check follows Code Explorer's selector_present (id="x" or .id = 'x'; class names as words in the sources).
Usage: audit_ui_index.py [--db PATH] [--json OUT]
"""
import sqlite3, json, os, re, sys, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = sys.argv[sys.argv.index('--db') + 1] if '--db' in sys.argv else os.path.join(ROOT, 'data', 'ontology.sqlite')
WEB = os.path.join(ROOT, 'app', 'static')

def sources():
    parts = []
    for p in [os.path.join(WEB, 'index.html'), os.path.join(WEB, 'login.html')] + sorted(glob.glob(os.path.join(WEB, '*.js'))):
        try: parts.append(open(p, encoding='utf-8', errors='ignore').read())
        except OSError: pass
    return '\n'.join(parts)

def selector_missing(sel, src):
    miss = []
    for tok in re.findall(r'#([A-Za-z_][\w-]*)', sel):
        if not re.search(r"""id=["']""" + re.escape(tok) + r"""["']|\.id\s*=\s*["']""" + re.escape(tok) + r"""["']""", src):
            if not any(q + tok + q in src for q in (chr(39), chr(34))):   # id set from a variable, e.g. menu('menu-tools', ...) then w.id = id
                miss.append('#' + tok)
    for tok in re.findall(r'\.([A-Za-z_][\w-]*)', sel):
        if not re.search(r"""[\s"'`.(\[>+~]""" + re.escape(tok) + r"""(?=[\s"'.)\]:{,>+~]|$)""", src, re.M):
            miss.append('.' + tok)
    for attr, val in re.findall(r'\[([\w-]+)=([^\]]+)\]', sel):
        v = val.strip('"\'')
        if (attr + '="' + v + '"') not in src and (attr + "='" + v + "'") not in src and (attr + '=\\"' + v) not in src:
            if not (attr in src and any(q + v + q in src for q in (chr(39), chr(34)))):   # attribute built dynamically
                miss.append(f'[{attr}={v}]')
    return miss

def main():
    src = sources()
    c = sqlite3.connect('file:' + DB + '?mode=ro', uri=True)
    issues = []
    nodes = {r[0]: dict(kind=r[1], selector=r[2], fallback=r[3], screen=r[4], parent=r[5], nav=r[6], steps=r[7], dep=r[8])
             for r in c.execute('select id, kind, selector, fallback_selector, screen, parent, nav_control, open_steps, deprecated_to from ui_node')}
    checked = 0
    for nid, n in nodes.items():
        if not re.match(r'^[a-z][a-z0-9-]{1,63}$', nid): issues.append(('S7', nid, 'id is not a lowercase slug'))
        for fld in ('selector', 'fallback'):
            if n[fld]:
                checked += 1
                m = selector_missing(n[fld], src)
                if m: issues.append(('S1', nid, f"{fld} '{n[fld]}' missing in UI: {', '.join(m)}"))
        if n['kind'] == 'focus' and (n['screen'] not in nodes or nodes[n['screen']]['kind'] != 'screen'):
            issues.append(('S2', nid, f"screen '{n['screen']}' missing or not a screen"))
        if n['parent'] and n['parent'] not in nodes: issues.append(('S2', nid, f"parent '{n['parent']}' missing"))
        if n['nav'] and n['nav'] not in nodes: issues.append(('S3', nid, f"nav_control '{n['nav']}' missing"))
        for st in json.loads(n['steps'] or '[]'):
            for k in ('click', 'type', 'wait'):
                if k in st and st[k] not in nodes: issues.append(('S3', nid, f"step target '{st[k]}' missing"))
        if n['dep'] and n['dep'] not in nodes: issues.append(('S4', nid, f"deprecated_to '{n['dep']}' missing"))
    aliases = c.execute('select alias, ui_id from ui_alias').fetchall()
    for a, u in aliases:
        if a in nodes and not nodes[a]['dep']: issues.append(('S4', a, 'alias equals a current id'))
        if u not in nodes: issues.append(('S4', a, f"alias target '{u}' missing"))
    types = {t for (t,) in c.execute('select type from object_type')}
    links = c.execute('select ui_id, rel, target, target_kind from ui_link').fetchall()
    for u, rel, t, tk in links:
        if u not in nodes: issues.append(('S5', u, f'link source missing ({rel})'))
        if tk == 'ui' and t not in nodes: issues.append(('S5', u, f"{rel} target UI '{t}' missing"))
        if tk == 'object_type' and t not in types: issues.append(('S5', u, f"shows object type '{t}' not declared"))
    shots = os.path.join(ROOT, 'shots')
    shot_rows = c.execute('select file, ui_id from ui_shot').fetchall()
    for f, u in shot_rows:
        if not os.path.exists(os.path.join(shots, f)): issues.append(('S6', u, f'screenshot {f} missing'))
        if u not in nodes: issues.append(('S6', u, f'screenshot {f} linked to missing id'))
    counts = {'nodes': len(nodes), 'screens': sum(1 for n in nodes.values() if n['kind'] == 'screen'),
              'focus': sum(1 for n in nodes.values() if n['kind'] == 'focus'), 'selectors_checked': checked,
              'aliases': len(aliases), 'links': len(links), 'screenshot_links': len(shot_rows),
              'screenshot_files_linked': len({f for f, _ in shot_rows}),
              'screenshot_files_total': len([f for f in os.listdir(shots) if f.endswith('.png')])}
    out = {'db': DB, 'counts': counts, 'issues': [dict(check=a, id=b, problem=p) for a, b, p in issues], 'ok': not issues}
    if '--json' in sys.argv: json.dump(out, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1)
    print(json.dumps(counts))
    for a, b, p in issues: print(a, b, p)
    print('UI index audit:', 'OK, no issues' if not issues else f'{len(issues)} issue(s)')
    c.close()
    return 0 if not issues else 1

if __name__ == '__main__':
    sys.exit(main())

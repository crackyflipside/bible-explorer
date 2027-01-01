#!/usr/bin/env python3
"""BE-39: write the UI index (tools/ui_index_def.py) into data/ontology.sqlite as ui_* tables.

Tables (new; the Bible data tables object/edge/... are not touched):
  ui_node(id, kind screen|focus, label, description, selector, fallback_selector, screen, parent, nav_control,
          nav_instruction, open_steps JSON, title_prefix, dynamic, deprecated_to, version)
  ui_alias(alias, ui_id, kind alias|deprecated)      -- old or alternate ids forwarded to the current id
  ui_link(ui_id, rel shows|opens|contains, target, target_kind object_type|ui)  -- UI -> data types, nav control -> view, screen -> child
  ui_shot(file, ui_id, basis)                        -- screenshots in shots/ linked to UI ids by filename
Usage: build_ui_index.py DB_PATH [--shots DIR]
"""
import sqlite3, json, sys, os, re, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
spec = importlib.util.spec_from_file_location('ui_index_def', os.path.join(HERE, 'ui_index_def.py'))
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)

# filename keyword -> UI id (first match wins per rule; several rules may match one file)
SHOT_RULES = [
    (r'study-notes', ['tab-study-notes']), (r'cross-references|xrefs|notes-and-xrefs', ['tab-cross-references']),
    (r'people-places-events|entities', ['tab-people-places-events']), (r'articles', ['tab-articles']),
    (r'maps-media|docked-maps', ['tab-maps-media']),
    (r'alternate-language|alt-lat|alt-orig|hebrew|latin|lxx|greek|delitzsch|no-voice', ['alternate-language']),
    (r'arcs-hebrews', ['alternate-language']),
    (r'concordance', ['alternate-language']),
    (r'findings|tickets', ['data-checks']), (r'statusbar', ['status-bar']), (r'help', ['help-chat']),
    (r'^ref-|ref-reader|dictionary|studybible|viewmore|reference', ['reference-panel']),
    (r'reference-and-guide', ['reference-panel', 'passage-guide']),
    (r'gallery', ['gallery']), (r'guide', ['passage-guide']), (r'topics', ['topics-browser']),
    (r'search-all', ['search-everything']), (r'timeline', ['timeline']), (r'family', ['family-graph']),
    (r'-people-', ['graph-people-places']),
    (r'arcs', ['graph-cross-reference-arcs']), (r'-links', ['graph-quotations']), (r'network', ['graph-passage-network']),
    (r'heatmap', ['graph-heatmap']),
    (r'ontology-card|entity-ask|summary|bulk|place-card|interp-2', ['entity-card']),
    (r'interp|contested|wrong-attribution|red-yellow', ['interpretations-drawer']),
    (r'map|filter|lbl-|terrain|journey', ['map-panel']), (r'map-plus-timeline', ['map-panel', 'timeline']),
    (r'menu-tools', ['menu-tools']), (r'menu-verse', ['menu-verse']), (r'menu-view', ['menu-view']),
    (r'selection-menu', ['selection-menu']), (r'speakers', ['speakers-legend']),
    (r'model-dropdown|entry-dropdown', ['ask-model-select']), (r'context', ['context-picker']),
    (r'ask|answer|salvation|entry-|conversation|saved-chat', ['ask-panel']),
    (r'books', ['books-list']), (r'divine-names|labels', ['reader']),
    (r'reader|variants|hover|light-default|grammar|study-john|search-strongs|xref-preview', ['reader']),
    (r'illustration|large-frame', ['media-viewer']),
    (r'be21-|noshots-(done|loading|reading|writing)', ['ask-panel']), (r'^noshots-\d', ['app']),
    (r'be13b-|drawer-verse|drawer-dict', ['reader']),
    (r'sweep|third-panel|bible-explorer-window|^ui-\d|^ui-(before|after|final)|^sl-\d|^vp-\d|handles|reload|restart|fallback|before-close|fresh-default|search-restored|server-copy|showcase', ['app']),
]

def shot_links(shots_dir):
    out = []
    for f in sorted(os.listdir(shots_dir)):
        if not f.lower().endswith('.png'): continue
        stem = f[:-4].lower()
        hit = {}
        for pat, uids in SHOT_RULES:
            if re.search(pat, stem):
                for uid in uids: hit.setdefault(uid, 'filename matches /' + pat + '/')
        if 'arcs-hebrews' in stem: hit.pop('alternate-language', None)
        if 'maps-media' in stem: hit.pop('map-panel', None)
        if 'fallback' in stem and '2d-fallback' in stem: hit.pop('app', None)
        for uid, basis in hit.items(): out.append((f, uid, basis))
    return out

def build(db, shots_dir=None):
    c = sqlite3.connect(db)
    c.executescript('''
    drop table if exists ui_shot; drop table if exists ui_link; drop table if exists ui_alias; drop table if exists ui_node;
    create table ui_node(id text primary key, kind text not null check(kind in ('screen','focus')), label text not null, description text,
        selector text not null, fallback_selector text, screen text, parent text, nav_control text, nav_instruction text,
        open_steps text not null default '[]', title_prefix text, dynamic integer not null default 0, deprecated_to text, version text not null);
    create table ui_alias(alias text primary key, ui_id text not null, kind text not null default 'alias');
    create table ui_link(ui_id text not null, rel text not null, target text not null, target_kind text not null, primary key(ui_id, rel, target));
    create table ui_shot(file text not null, ui_id text not null, basis text, primary key(file, ui_id));
    create index ui_node_kind on ui_node(kind); create index ui_node_screen on ui_node(screen); create index ui_link_target on ui_link(target);
    ''')
    V = D.UI_INDEX_VERSION
    for kind, nodes in (('screen', D.S), ('focus', D.F)):
        for nid, n in nodes.items():
            scr = n.get('screen') if kind == 'focus' else None
            c.execute('insert into ui_node values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      (nid, kind, n['label'], n['description'], n['selector'], n.get('fallback'), scr, n.get('parent'),
                       n.get('nav'), n.get('how') or None, json.dumps(n.get('steps') or []), n.get('title'), int(bool(n.get('dynamic'))),
                       n.get('deprecated_to'), V))
            for a in n.get('aliases') or []:
                c.execute('insert into ui_alias values (?,?,?)', (a, nid, 'alias'))
            if n.get('deprecated_to'):
                c.execute('insert or replace into ui_alias values (?,?,?)', (nid, n['deprecated_to'], 'deprecated'))
            for t in n.get('shows') or []:
                c.execute('insert or ignore into ui_link values (?,?,?,?)', (nid, 'shows', t, 'object_type'))
            if n.get('nav'):
                c.execute('insert or ignore into ui_link values (?,?,?,?)', (n['nav'], 'opens', nid, 'ui'))
    for sid, n in D.S.items():
        if n.get('parent'):
            c.execute('insert or ignore into ui_link values (?,?,?,?)', (n['parent'], 'contains', sid, 'ui'))
    for fid, n in D.F.items():
        c.execute('insert or ignore into ui_link values (?,?,?,?)', (n['screen'], 'contains', fid, 'ui'))
    ns = 0
    if shots_dir and os.path.isdir(shots_dir):
        rows = shot_links(shots_dir); c.executemany('insert or ignore into ui_shot values (?,?,?)', rows); ns = len(rows)
    c.execute("insert or replace into meta values ('ui_index', ?)", (V + ' (BE-39, 2026-12-24): UI screens and focus areas with selectors, aliases, navigation and data types shown',))
    c.commit()
    res = {t: c.execute(f'select count(*) from {t}').fetchone()[0] for t in ('ui_node', 'ui_alias', 'ui_link', 'ui_shot')}
    res['screens'] = c.execute("select count(*) from ui_node where kind='screen'").fetchone()[0]
    res['focus'] = c.execute("select count(*) from ui_node where kind='focus'").fetchone()[0]
    res['shots_linked_files'] = c.execute('select count(distinct file) from ui_shot').fetchone()[0]
    c.close()
    return res

if __name__ == '__main__':
    db = sys.argv[1]
    shots = sys.argv[sys.argv.index('--shots') + 1] if '--shots' in sys.argv else os.path.join(ROOT, 'shots')
    print(json.dumps(build(db, shots)))

"""Quality gates for the one-time build: golden-set accuracy, integrity (no dangling ids, provenance complete), and evidence pass rates.
Writes ontology/eval/report.json (no ESV text)."""
import json, sqlite3, collections
from pathlib import Path
from common import *
OUT = Path(__file__).parent / 'eval'; OUT.mkdir(exist_ok=True)

def main():
    o = sqlite3.connect(ONTO_DB); o.execute("attach ? as p", (str(ESV_DB),))
    vord = {r[0]: r[1] for r in sqlite3.connect(BIBLE_DB).execute('select osis, ord from verse')}
    def V(x): return vord.get(x.replace('verse:', ''))
    def edges(rel, layer='any'):
        q = "select src, dst, ref_start, ref_end, props from %s.edge where rel=?"
        rows = []
        if layer in ('any', 'open', 'grok'): rows += [r + ('open',) for r in o.execute(q % 'main', (rel,))]
        if layer in ('any', 'private'): rows += [r + ('private',) for r in o.execute(q % 'p', (rel,))]
        return rows
    cache = {}
    def E(rel):
        if rel not in cache: cache[rel] = edges(rel)
        return cache[rel]
    def covers(st, en, x):
        a, b, v = V(st or ''), V(en or st or ''), V(x)
        return a is not None and v is not None and a <= v <= (b if b is not None else a)
    def any_edge(src, rel, dst):
        return o.execute('select props from edge where src=? and rel=? and dst=? union all select props from p.edge where src=? and rel=? and dst=?', (src, rel, dst) * 2).fetchall()
    res = []; reg = []
    gl = [(json.loads(l), res) for l in open(Path(__file__).parent / 'golden' / 'golden.jsonl')]
    rp = Path(__file__).parent / 'golden' / 'regression.jsonl'
    if rp.exists(): gl += [(json.loads(l), reg) for l in open(rp) if l.strip()]
    for g, sink in gl:
        got = False; c = g['check']
        if c == 'edge':
            got = bool(o.execute('select 1 from edge where src=? and rel=? and dst=? union select 1 from p.edge where src=? and rel=? and dst=?', (g['src'], g['rel'], g['dst']) * 2).fetchone())
        elif c == 'sym':
            got = bool(o.execute('select 1 from edge where rel=? and ((src=? and dst=?) or (src=? and dst=?))', (g['rel'], g['a'], g['b'], g['b'], g['a'])).fetchone())
        elif c == 'pair':
            for src, dst, rs, re_, props, lay in E(g['rel']):
                pr = json.loads(props) if props else {}
                tend = pr.get('target_end') or pr.get('ot_end') or dst.replace('verse:', '')
                if (covers(rs, re_, g['a']) and covers(dst.replace('verse:', ''), tend, g['b'])) or (g['rel'] == 'parallel_to' and covers(rs, re_, g['b']) and covers(dst.replace('verse:', ''), tend, g['a'])):
                    got = True; break
        elif c == 'fulfils':
            for pid, rs, re_ in o.execute("select src, ref_start, ref_end from edge where rel='promises'"):
                if covers(rs, re_, g['promise']):
                    for a, b in o.execute("select ref_start, ref_end from edge where rel='fulfills' and dst=?", (pid,)):
                        if covers(a, b, g['fulfil']): got = True
        elif c == 'divine_anchor':
            got = bool(o.execute("select 1 from edge where rel='occurs_in' and src like 'divine:%' and ref_start=?", (g['osis'],)).fetchone())
        elif c == 'covenant':
            for cid, in o.execute("select dst from edge where rel='party_to' and src=?", (g['party'],)):
                for a, b in o.execute("select ref_start, ref_end from edge where rel='described_in' and src=?", (cid,)):
                    if covers(a, b, g['anchor']): got = True
        elif c == 'covenant_text':
            got = any(covers(a, b, g['anchor']) for a, b in o.execute("select ref_start, ref_end from edge where rel='described_in' and src like 'covenant:%'"))
        elif c == 'object':
            got = bool(o.execute('select 1 from object where id=? and type=?', (g['obj'], g['type'])).fetchone())
        elif c == 'count':
            got = len(any_edge(g['src'], g['rel'], g['dst'])) == g['n']
        elif c == 'occurs':
            got = bool(o.execute("select 1 from edge where src=? and rel='occurs_in' and ref_start=?", (g['src'], g['osis'])).fetchone())
        elif c == 'mention_ref':
            got = any(covers(a, b, g['osis']) for a, b in o.execute('select ref_start, ref_end from p.edge where rel=? and dst=?', (g['rel'], g['dst'])))
        elif c == 'prop':
            got = any(json.loads(pr or '{}').get(g['key']) == g['value'] for pr, in any_edge(g['src'], g['rel'], g['dst']))
        elif c == 'edge_ref':
            got = bool(o.execute('select 1 from edge where src=? and rel=? and dst=? and ref_start=?', (g['src'], g['rel'], g['dst'], g['osis'])).fetchone())
        sink.append({'id': g['id'], 'check': c, 'rel': g.get('rel', c), 'expect': g['expect'], 'got': got, 'pass': got == g['expect']})
    pos = [r for r in res if r['expect']]; neg = [r for r in res if not r['expect']]
    by = collections.defaultdict(lambda: [0, 0])
    for r in res: by[r['rel']][0] += r['pass']; by[r['rel']][1] += 1
    # integrity
    ids = {r[0] for r in o.execute('select id from object union select id from p.object')}
    def dangling(db):
        n = 0; ex = []
        for i, s, d in o.execute('select id, src, dst from %s.edge' % db):
            for x in (s, d):
                if x not in ids: n += 1; ex.append(x) if len(ex) < 10 else None
        return n, ex
    dm, exm = dangling('main'); dp, exp = dangling('p')
    prov_missing = o.execute("select count(*) from edge where source_id is null or method is null or confidence is null or version is null").fetchone()[0] + o.execute("select count(*) from p.edge where source_id is null or method is null or confidence is null or version is null").fetchone()[0]
    obj_prov_missing = o.execute("select count(*) from object where source_id is null or method is null").fetchone()[0]
    bad_rel = o.execute("select count(*) from edge where rel not in (select rel from relation)").fetchone()[0] + o.execute("select count(*) from p.edge where rel not in (select rel from main.relation)").fetchone()[0]
    esv_leak = o.execute("select count(*) from object where source_id='src:esvsb'").fetchone()[0] + o.execute("select count(*) from edge where source_id='src:esvsb'").fetchone()[0]
    # Grok quotes vs the independent ESV SB chart (agreement where both exist)
    chart = {(V(r[2]), V(r[1].replace('verse:', ''))) for r in o.execute("select src, dst, ref_start from p.edge where rel='quotes'")}
    grokq = [(V(r[0]), V(r[1].replace('verse:', '')), V(r[2]), V(r[3])) for r in o.execute("select ref_start, dst, ref_start, ref_end from edge where rel='quotes' and method='grok extraction'")]
    agree = 0
    for a, d, s, e in grokq:
        if any(s - 2 <= x <= (e or s) + 2 and abs(y - d) <= 3 for x, y in chart): agree += 1
    chart_hit = 0
    for x, y in chart:
        if any((s or 0) - 2 <= x <= (e or s or 0) + 2 and abs(d - y) <= 3 for a, d, s, e in grokq): chart_hit += 1
    # attribution gate on interpretive edges (audit 4e): every prefigures / author_of / fulfills edge and every disputed same_as carries an attribution;
    # prefigures must name a text (Book.c.v or "Book c:v") or a named tradition, never the generic label
    import re
    INTERP = ('prefigures', 'author_of', 'fulfills')
    unattr = {db: o.execute("select rel, count(*) from %s.edge where rel in ('prefigures','author_of','fulfills') and (attribution is null or trim(attribution)='') group by rel" % db).fetchall() for db in ('main', 'p')}
    disputed_unattr = sum(o.execute("select count(*) from %s.edge where rel='same_as' and props like '%%disputed%%' and (attribution is null or attribution='')" % db).fetchone()[0] for db in ('main', 'p'))
    refpat = re.compile(r'\b[1-3]?[A-Z][a-z]+\.\d+\.\d+|\b[1-3]? ?[A-Z][a-z]+\.? \d+:\d+|tradition \(|Jerome|Bava Batra')
    pre_generic = sum(1 for db in ('main', 'p') for a, in o.execute("select attribution from %s.edge where rel='prefigures'" % db) if not refpat.search(a or '') or a == 'traditional attribution (interpretation)')
    from vocab import METHODS
    bad_method = sum(o.execute("select count(*) from %s.edge where method not in (%s)" % (db, ','.join("'%s'" % m for m in METHODS))).fetchone()[0] for db in ('main', 'p'))
    attribution_gate = {'interpretive_edges_without_attribution': {('open' if k == 'main' else 'private'): dict(v) for k, v in unattr.items()},
                        'disputed_same_as_without_attribution': disputed_unattr, 'prefigures_without_specific_text_or_tradition': pre_generic, 'edges_with_unknown_method': bad_method,
                        'pass': not any(v for v in unattr.values()) and disputed_unattr == 0 and pre_generic == 0 and bad_method == 0}
    regression = {'total': len(reg), 'pass': sum(r['pass'] for r in reg), 'failures': [r for r in reg if not r['pass']]}
    runs = [dict(zip(('id', 'items', 'rejected'), (r[0], r[1], r[2]))) for r in o.execute('select id, items_in, items_rejected from run')]
    rep = {'build': BUILD_VERSION, 'golden_total': len(res), 'golden_pass': sum(r['pass'] for r in res), 'positives': len(pos), 'positive_recall': round(sum(r['got'] for r in pos) / len(pos), 3),
           'negatives': len(neg), 'false_positive_rate': round(sum(r['got'] for r in neg) / max(1, len(neg)), 3), 'accuracy': round(sum(r['pass'] for r in res) / len(res), 3),
           'by_relation': {k: '%d/%d' % tuple(v) for k, v in sorted(by.items())}, 'failures': [r for r in res if not r['pass']],
           'integrity': {'dangling_open': dm, 'dangling_open_examples': exm, 'dangling_private': dp, 'dangling_private_examples': exp, 'edges_missing_provenance': prov_missing, 'objects_missing_provenance': obj_prov_missing, 'edges_outside_vocab': bad_rel, 'esv_rows_in_open_db': esv_leak},
           'attribution_gate': attribution_gate, 'audit_regression': regression, 'grok_quotes_vs_esvsb_chart': {'grok_quotes': len(grokq), 'also_in_chart': agree, 'precision_vs_chart': round(agree / max(1, len(grokq)), 3), 'chart_pairs': len(chart), 'chart_pairs_found_by_grok': chart_hit, 'recall_vs_chart': round(chart_hit / max(1, len(chart)), 3)}, 'runs': runs}
    (OUT / 'report.json').write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: v for k, v in rep.items() if k not in ('failures', 'runs')}, indent=1))
    for f in rep['failures']: print('FAIL', f)

if __name__ == '__main__': main()

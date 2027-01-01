"""Coverage numbers for the one-time build -> ontology/eval/coverage.json (counts only, no ESV text)."""
import json, sqlite3, collections
from common import *
from pathlib import Path
def main():
    o = sqlite3.connect(ONTO_DB); o.execute('attach ? as p', (str(ESV_DB),))
    out = {}
    for db in ('main', 'p'):
        out[db] = {'objects': dict(o.execute('select type, count(*) from %s.object group by type order by 2 desc' % db).fetchall()),
                   'edges': {'%s [%s]' % (r, m): n for r, m, n in o.execute('select rel, method, count(*) from %s.edge group by rel, method order by 3 desc' % db)}}
    out['main']['lemma_verse_rows'] = o.execute('select count(*) from lemma_verse').fetchone()[0]
    vb = collections.Counter(r[0] for r in o.execute("select substr(id,7,instr(substr(id,7),'.')-1) from object where type='Verse'"))
    def per_book(sql):
        c = collections.Counter()
        for (ref,) in o.execute(sql):
            if ref: c[ref.split('.')[0]] += 1
        return c
    ent = per_book("select distinct ref_start from main.edge where rel='occurs_in' and (src like 'person:%' or src like 'place:%')")
    thm = per_book("select distinct ref_start from main.edge where rel='has_theme'")
    xr = per_book("select distinct ref_start from main.edge where rel='cross_references'")
    note = per_book("select distinct start_osis from p.study_note")
    ev = collections.Counter()
    for src, ref in o.execute("select distinct src, ref_start from main.edge where rel='described_in' and src like 'event:%'"):
        ev[ref.split('.')[0]] += 0
    for b, n in o.execute("select b, count(distinct src) from (select src, substr(ref_start,1,instr(ref_start,'.')-1) b from main.edge where rel='described_in' and src like 'event:%') group by b"): ev[b] = n
    grok = collections.Counter()
    for (ref,) in o.execute("select ref_start from main.edge where method='grok extraction' and ref_start is not null"): grok[ref.split('.')[0]] += 1
    peri = collections.Counter()
    for (pid,) in o.execute("select id from p.object where type='Passage' and subtype='pericope'"): peri[pid.split(':')[1].split('.')[0]] += 1
    books = []
    for osis in OSIS:
        n = vb[osis]
        books.append({'book': osis, 'verses': n, 'pct_verses_with_person_or_place': round(100 * ent[osis] / n, 1), 'pct_verses_with_theme': round(100 * thm[osis] / n, 1),
                      'pct_verses_with_xref': round(100 * xr[osis] / n, 1), 'study_notes': note[osis], 'pericopes': peri[osis], 'events': ev[osis], 'grok_items': grok[osis]})
    out['books'] = books
    tot = sum(vb[b] for b in OSIS)
    out['totals'] = {'verses': tot, 'books_with_grok_items': sum(1 for b in books if b['grok_items']), 'books_with_events': sum(1 for b in books if b['events']),
                     'pct_verses_with_person_or_place': round(100 * sum(ent.values()) / tot, 1), 'pct_verses_with_theme': round(100 * sum(thm.values()) / tot, 1),
                     'pct_verses_with_xref': round(100 * sum(xr.values()) / tot, 1)}
    Path(__file__).parent.joinpath('eval', 'coverage.json').write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ('main', 'p', 'totals')}, indent=1))
    print('thin books:', [(b['book'], b['grok_items'], b['events']) for b in books if b['grok_items'] < 5 or not b['events']])
if __name__ == '__main__': main()

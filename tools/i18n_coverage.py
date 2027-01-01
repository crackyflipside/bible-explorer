#!/usr/bin/env python3
"""BE-47: UI localization coverage check.

Checks, per language:
  - every English catalog key has a non-empty entry (English itself: every key maps to itself or a value)
  - every UI index screen/control (ui_node) has a key "ui:<id>" and, for the language, a translation
  - headings: panel/tab titles, column headers and menu labels found in the catalog
  - book names: all 66 books have a display name for the language (English uses the source names)
  - data labels: ontology objects (Person, Place, Event, Theme, Group, DivineName, Covenant, Prophecy) with a localized display name
Reports missing keys per language. Exit code 1 if en or es has missing UI keys.
Usage: i18n_coverage.py [--root APP_ROOT] [--lang es ...] [--json]
"""
import argparse, json, sqlite3, sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument('--root', default=str(Path(__file__).resolve().parent.parent))
ap.add_argument('--lang', action='append')
ap.add_argument('--json', action='store_true')
a = ap.parse_args()
ROOT = Path(a.root)
sys.path.insert(0, str(ROOT / 'app'))
import i18n as I18NMOD

private = ROOT / 'data-private'
I = I18NMOD.I18N(private, ROOT / 'data' / 'ontology.sqlite')
en = I.english()
langs = a.lang or ['en', 'es']
onto = ROOT / 'data' / 'ontology.sqlite'
ui = []
labels = []
books = []
if onto.is_file():
    c = sqlite3.connect('file:%s?mode=ro' % onto, uri=True)
    ui = [r[0] for r in c.execute('select id from ui_node')]
    labels = [(r[0], r[1]) for r in c.execute("select id, label from object where type in ('Person','Place','Event','Theme','Group','DivineName','Covenant','Prophecy')")]
    c.close()
bdb = ROOT / 'data' / 'bible.sqlite'
if bdb.is_file():
    c = sqlite3.connect('file:%s?mode=ro' % bdb, uri=True)
    books = [r[0] for r in c.execute('select osis from book order by ord')]
    c.close()

HEADING_KEYS = ['Reader', 'Books', 'Cross references', 'Study notes', 'Commentary', 'Maps & media', 'People · places · events', 'Articles', 'Alternate language',
                'Ask (local AI)', 'Verse', 'Tools', 'View', 'Settings', 'Help', 'Reference', 'Gallery', 'Timeline', 'Passage guide', 'Topics']
report = {}
fail = False
for lang in langs:
    cat = I.catalog(lang)
    tr = set(cat['translated'])
    missing = sorted(k for k in en if k not in tr)
    ui_missing_keys = [i for i in ui if 'ui:' + i not in en]
    ui_untranslated = [i for i in ui if 'ui:' + i in en and 'ui:' + i not in tr]
    head_missing = [h for h in HEADING_KEYS if h not in en]
    head_untr = [h for h in HEADING_KEYS if h in en and h not in tr]
    bk = I.books(lang)
    book_missing = [] if lang == 'en' or lang.startswith('en') else [b for b in books if b not in bk]
    dl = I.labels(lang)
    dl_done = sum(1 for i, _ in labels if i in dl)
    report[lang] = {
        'keys': len(en), 'translated': len(en) - len(missing), 'missing': len(missing), 'missing_keys': missing[:50],
        'ui_index_entries': len(ui), 'ui_index_without_key': ui_missing_keys, 'ui_index_untranslated': len(ui_untranslated),
        'heading_keys_missing_from_catalog': head_missing, 'headings_untranslated': head_untr,
        'books': len(books), 'books_without_display_name': book_missing,
        'data_labels': len(labels), 'data_labels_localized': dl_done if lang != 'en' else len(labels),
        'machine_drafts_pending': len(cat['drafts']),
    }
    if lang in ('en', 'es') and (missing or ui_missing_keys or head_missing or book_missing):
        fail = True
if a.json:
    print(json.dumps(report, ensure_ascii=False, indent=1))
else:
    for lang, r in report.items():
        print('%s: %d keys, %d translated, %d missing; UI index %d entries, %d without key, %d untranslated; headings untranslated %d; books missing %d; data labels localized %d/%d; drafts pending %d' % (
            lang, r['keys'], r['translated'], r['missing'], r['ui_index_entries'], len(r['ui_index_without_key']), r['ui_index_untranslated'],
            len(r['headings_untranslated']), len(r['books_without_display_name']), r['data_labels_localized'], r['data_labels'], r['machine_drafts_pending']))
        if r['missing']: print('   missing sample:', ' | '.join(r['missing_keys'][:10]))
sys.exit(1 if fail else 0)

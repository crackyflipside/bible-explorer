#!/usr/bin/env python3
"""GitHub copy: Content Library, document ingest agent, user relationships, anchoring and Reader markers.
Uses a generated public-domain PDF and a stub classifier (no network, no model). Run: python3 app/tests/test_library.py
Skips cleanly when the open data (data/bible.sqlite) is not built yet."""
import json, os, shutil, sys, tempfile, threading, unittest, urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
ROOT = APP.parent
sys.path.insert(0, str(APP)); sys.dont_write_bytecode = True
BIBLE = ROOT / 'data' / 'bible.sqlite'

def make_pdf(path):
    pages = [
        ["Public-domain sample study notes (generated for testing)", "John 3:16",
         "Note: this made-up public-domain note says the verse speaks of God's love for the world.", "",
         "A second paragraph with no reference of its own, carried from the previous note."],
        ["Romans 8:28", "Note: this made-up note says all things work together for good for them that love God.", "",
         "Genesis 1:1", "Note: this made-up note mentions the beginning of creation."],
        ["Appendix without any verse reference", "This page is deliberately left without a reference so it stays unanchored."]]
    objs = []
    def add(o): objs.append(o); return len(objs)
    font = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    pids = []
    for lines in pages:
        content = "BT /F1 12 Tf 50 750 Td 16 TL\n" + "\n".join("(%s) Tj T*" % l.replace('(', '\\(').replace(')', '\\)') for l in lines) + "\nET"
        cid = add("<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content))
        pids.append((add(None), cid))
    pages_id = add(None)
    for pid, cid in pids:
        objs[pid - 1] = "<< /Type /Page /Parent %d 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>" % (pages_id, font, cid)
    objs[pages_id - 1] = "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join("%d 0 R" % p for p, _ in pids), len(pids))
    cat = add("<< /Type /Catalog /Pages %d 0 R >>" % pages_id)
    s = "%PDF-1.4\n"; offs = []
    for i, o in enumerate(objs, start=1):
        offs.append(len(s)); s += "%d 0 obj\n%s\nendobj\n" % (i, o)
    x = len(s)
    s += "xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + "".join("%010d 00000 n \n" % o for o in offs)
    s += "trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, cat, x)
    Path(path).write_bytes(s.encode('latin-1'))


@unittest.skipUnless(BIBLE.is_file(), 'open data not built (data/bible.sqlite missing)')
class LibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import sqlite3
        cls.tmp = Path(tempfile.mkdtemp(prefix='be-library-test-', dir=str(ROOT / 'tmp') if (ROOT / 'tmp').mkdir(exist_ok=True) is None else None))
        cls.pdf = cls.tmp / 'sample-pd.pdf'
        make_pdf(cls.pdf)
        import library as L, doc_ingest as D
        d = sqlite3.connect('file:%s?mode=ro' % BIBLE.as_posix(), uri=True)
        order = {r[0]: r[1] for r in d.execute('select osis, rowid from verse order by rowid')}
        d.close()
        cls.L, cls.D = L, D
        cls.lib = L.Library(cls.tmp / 'priv', ROOT / 'data' / 'ontology.sqlite', order)
        cls.stub_calls = []

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_01_empty_library(self):
        s = self.lib.summary()
        self.assertEqual(s['documents'], 0)
        self.assertEqual(self.lib.documents(), [])
        self.assertEqual(self.lib.coverage(), [])

    def test_02_ingest_generated_pdf_with_stub(self):
        calls = self.stub_calls
        def stub(prompt):
            calls.append(prompt)
            return '{"kind": "note", "entities": ["God"], "refs": []}'
        doc = self.D.ingest_pdf(self.lib, self.pdf, title='Sample notes', doc_type='commentary', license_='public domain (generated test)',
                                call_model=stub, backend='stub', model='stub', onto_path=ROOT / 'data' / 'ontology.sqlite')
        type(self).doc = doc['id']
        self.assertEqual(doc['page_count'], 3)
        self.assertEqual(doc['chunk_count'], 5)
        self.assertTrue(calls, 'stub classifier was not called')
        ch = self.lib.chunks(doc['id'])['chunks']
        self.assertTrue(all(c['kind'] == 'note' for c in ch))
        self.assertEqual(ch[0]['provenance']['page'], 1)
        self.assertEqual(ch[0]['provenance']['license'], 'public domain (generated test)')

    def test_03_unanchored_detection_and_anchoring(self):
        ch = self.lib.chunks(self.doc)['chunks']
        un = [c for c in ch if c['anchor_status'] != 'anchored']
        self.assertEqual(len(un), 1)
        self.assertEqual(un[0]['page'], 3)
        c = self.lib.anchor_chunk(un[0]['id'], 'Ps.23.1')
        self.assertEqual(c['anchor_status'], 'anchored')
        self.assertEqual(c['start_osis'], 'Ps.23.1')
        self.assertEqual([x for x in self.lib.chunks(self.doc)['chunks'] if x['anchor_status'] != 'anchored'], [])
        c = self.lib.unanchor_chunk(un[0]['id'])
        self.assertEqual(c['anchor_status'], 'unanchored')

    def test_04_browse_pages_search_and_verse_lookup(self):
        pages = self.lib.chunks(self.doc)['pages']
        self.assertEqual(pages, [1, 2, 3])
        p2 = self.lib.chunks(self.doc, page=2)['chunks']
        self.assertTrue(p2 and all(c['page'] == 2 for c in p2))
        hits = self.lib.search('made-up')
        self.assertTrue(hits)
        v = self.lib.chunks_for_verse('John.3.16')
        self.assertTrue(v and v[0]['start_osis'] == 'John.3.16')

    def test_05_tags_collections_rename(self):
        d = self.lib.tag_document(self.doc, 'favorites', True)
        self.assertIn('favorites', d['tags'])
        cid = self.lib.add_collection('Study folder')
        d = self.lib.set_collection(self.doc, cid, True)
        self.assertIn(cid, d['collections'])
        self.assertEqual([x['id'] for x in self.lib.documents(tag='favorites')], [self.doc])
        self.assertEqual([x['id'] for x in self.lib.documents(collection=cid)], [self.doc])
        d = self.lib.update_document(self.doc, title='Renamed notes', doc_type='book', license_='personal use')
        self.assertEqual((d['title'], d['doc_type'], d['license']), ('Renamed notes', 'book', 'personal use'))
        self.assertEqual(self.lib.documents(sort='title', desc=False)[0]['title'], 'Renamed notes')

    def test_06_coverage(self):
        cov = self.lib.coverage(self.doc)[0]
        self.assertEqual(cov['chunks'], 5)
        self.assertEqual(cov['unanchored'], 1)
        self.assertEqual(cov['anchored_pct'], 80.0)
        self.assertEqual(set(cov['books']), {'Gen', 'John', 'Rom'})

    def test_07_user_relations_links_rollup_export_import(self):
        import sqlite3
        onto = ROOT / 'data' / 'ontology.sqlite'
        before = None
        if onto.is_file():
            d = sqlite3.connect('file:%s?mode=ro' % onto.as_posix(), uri=True)
            before = d.execute('select * from relation order by rel').fetchall(); d.close()
        builtin = {b['rel'] for b in self.lib.builtin_relations()}
        maps = 'prefigures' if 'prefigures' in builtin else sorted(builtin)[0]
        t = self.lib.save_relation_type({'name': 'foreshadows', 'inverse_name': 'foreshadowed by', 'directed': True, 'maps_to': maps})
        self.assertEqual(t['created_by'], 'user')
        with self.assertRaises(self.L.LibraryError):
            self.lib.save_relation_type({'name': maps})
        chunk = [c for c in self.lib.chunks(self.doc)['chunks'] if c['start_osis'] == 'John.3.16'][0]
        l1 = self.lib.add_link(t['id'], 'chunk', chunk['id'], 'verse', 'John.3.16', 'my note')
        self.assertEqual(l1['anchor_status'], 'anchored')
        self.assertEqual(l1['label'], 'your link')
        l2 = self.lib.add_link('builtin:parallel_to' if 'parallel_to' in builtin else 'builtin:' + sorted(builtin)[0], 'verse', 'Rom.8.28', 'verse', 'Gen.1.1')
        # unanchored link: chunk on page 3 has no anchor
        un = [c for c in self.lib.chunks(self.doc)['chunks'] if c['anchor_status'] != 'anchored'][0]
        l3 = self.lib.add_link(t['id'], 'chunk', un['id'], 'document', self.doc)
        self.assertEqual(l3['anchor_status'], 'unanchored')
        roll = self.lib.rollup('John', 3)
        self.assertGreaterEqual(roll['links'], 1)
        self.assertGreaterEqual(roll['by_mapped_relation'].get(maps, 0), 1)
        marks = self.lib.verse_markers(['John.3.16', 'John.3.17'])
        self.assertGreaterEqual(marks['John.3.16']['links'], 1)
        self.assertGreaterEqual(marks['John.3.16']['chunks'], 1)
        exp = self.lib.export_relations()
        self.assertEqual(exp['format'], 'bible-explorer-user-relations')
        self.assertNotIn('made-up', json.dumps(exp))
        self.lib.delete_link(l1['id'], True)
        res = self.lib.import_relations(exp)
        self.assertGreaterEqual(res['links_added'], 1)
        with self.assertRaises(self.L.LibraryError):
            self.lib.delete_relation_type(t['id'], False)
        r = self.lib.delete_relation_type(t['id'], True)
        self.assertGreaterEqual(r['links_deleted'], 1)
        if before is not None:
            d = sqlite3.connect('file:%s?mode=ro' % onto.as_posix(), uri=True)
            after = d.execute('select * from relation order by rel').fetchall(); d.close()
            self.assertEqual(before, after, 'built-in relation types changed')
        type(self).links_left = len(self.lib.links())

    def test_07b_links_attach_at_endpoints_not_between(self):
        builtin = {b['rel'] for b in self.lib.builtin_relations()}
        rel = 'builtin:cross_references' if 'cross_references' in builtin else 'builtin:' + sorted(builtin)[0]
        l = self.lib.add_link(rel, 'verse', 'John.3.16', 'verse', 'Rom.8.28')
        m = self.lib.verse_markers(['John.3.16', 'John.3.20', 'Rom.8.28', 'Acts.1.1'])
        self.assertGreaterEqual(m.get('John.3.16', {}).get('links', 0), 1)
        self.assertGreaterEqual(m.get('Rom.8.28', {}).get('links', 0), 1)
        self.assertEqual(m.get('John.3.20', {}).get('links', 0), 0)
        self.assertEqual(m.get('Acts.1.1', {}).get('links', 0), 0)
        self.lib.delete_link(l['id'], True)

    def test_08_delete_document_cleanly(self):
        with self.assertRaises(self.L.LibraryError):
            self.lib.delete_document(self.doc, False)
        r = self.lib.delete_document(self.doc, True)
        self.assertEqual(r['chunks'], 5)
        self.assertEqual(self.lib.documents(), [])
        self.assertEqual(self.lib.q('select count(*) n from library_chunk')[0]['n'], 0)
        self.assertEqual(self.lib.q("select count(*) n from object where type in ('LibraryChunk','LibraryDocument')")[0]['n'], 0)
        self.assertEqual([l for l in self.lib.links() if self.doc in (l['src_id'], l['dst_id'])], [])


if __name__ == '__main__':
    unittest.main(verbosity=2)

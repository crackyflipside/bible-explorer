#!/usr/bin/env python3
"""Unit tests for the 8 Distant Kinship Bridge features (open layer / KJV only, no ESV text)."""
import os, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "app"))

import store as store_mod
import viz as viz_mod
import ref as ref_mod
import geo as geo_mod


class TestKinshipBridges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = store_mod.Store(str(ROOT / "data" / "bible.sqlite"), onto_path=str(ROOT / "data" / "ontology.sqlite"))
        cls.rf = ref_mod.Ref(ROOT / "data" / "reference.sqlite", Path("tmp/be45-wiki-cache"), ROOT / "app" / "geo_config.json") if (ROOT / "data" / "reference.sqlite").is_file() else None
        cls.geo = geo_mod.Geo(ROOT / "data" / "geo.sqlite", ROOT / "app" / "geo_config.json", Path("tmp/be45-geo-cache"), cls.st) if (ROOT / "data" / "geo.sqlite").is_file() else None

    def test_bridge1_commentary_verse_chapter_and_source_filter(self):
        # Verse-level commentary with source list
        d = self.st.commentary("John.3.16")
        self.assertTrue(d["available"])
        self.assertGreater(len(d["sources"]), 0)
        self.assertGreater(len(d["items"]), 0)
        src0 = d["items"][0]["source_id"]
        self.assertTrue(src0)
        # Filtered by source_id
        df = self.st.commentary("John.3.16", source_id=src0)
        self.assertGreater(len(df["items"]), 0)
        self.assertTrue(all(it["source_id"] == src0 for it in df["items"]))
        # Chapter-level commentary
        dc = self.st.commentary("", book="John", chapter=3)
        self.assertGreater(len(dc["items"]), 0)

    def test_bridge2_xrefs_with_curated_ontology_links_and_source(self):
        # Matt.1.23 has curated quotation/fulfilment links + OpenBible xrefs
        d = self.st.xrefs("Matt.1.23", min_votes=0, limit=20, translation="KJV")
        self.assertEqual(d["source_id"], "src:openbible-xref")
        self.assertGreater(len(d["items"]), 0)
        self.assertIn("curated", d)
        self.assertGreater(len(d["curated"]), 0)
        for c in d["curated"]:
            self.assertIn(c["rel"], ("quotes", "fulfills", "parallel_to", "alludes_to"))
            self.assertIn("source_id", c)

    def test_bridge3_source_provenance_on_timeline_entity_and_quotations(self):
        # Timeline items carry source_id and method
        tl = self.st.timeline()
        self.assertGreater(len(tl["items"]), 0)
        self.assertIn("source_id", tl["items"][0])
        self.assertIn("method", tl["items"][0])
        # Entity card carries source_id and method
        ent = self.st.onto_object("person:abraham")
        self.assertIsNotNone(ent)
        self.assertTrue(ent["object"]["source_id"])
        # Curated quotation/fulfilment links carry source and method
        cl = viz_mod.curated_links()
        self.assertGreater(len(cl["links"]), 0)
        self.assertIn("source", cl["links"][0])
        self.assertIn("method", cl["links"][0])

    def test_bridge4_book_intro_and_media_paths_exist(self):
        # Books list and open endpoints respond cleanly without error
        self.assertTrue(self.st.q("select osis, name from book where osis='Gen'"))
        art = self.st.articles("Gen") if isinstance(self.st.articles("Gen"), dict) else {"items": self.st.articles("Gen")}
        self.assertIn("items", art)
        med = self.st.media_search("Genesis", limit=5)
        self.assertIsInstance(med, list)

    def test_bridge5_journey_and_commentary_bridge_data(self):
        if not self.geo:
            self.skipTest("geo.sqlite not present")
        js = self.geo.journeys()
        self.assertGreater(len(js), 0)
        # Commentary lookup works for a canonical verse anchored on a journey
        c = self.st.commentary("Acts.13.4")
        self.assertTrue(c["available"])
        self.assertGreater(len(c["items"]), 0)

    def test_bridge6_timeline_passage_markers(self):
        tp = self.st.timeline_passage("Gen", 1)
        self.assertEqual(tp["book"], "Gen")
        self.assertEqual(tp["chapter"], 1)
        self.assertGreater(len(tp["events_by_osis"]), 0)
        any_evs = next(iter(tp["events_by_osis"].values()))
        self.assertTrue(any_evs[0]["id"].startswith("event:"))
        self.assertTrue(any_evs[0]["label"])

    def test_bridge7_entity_summary_popover_data(self):
        if not self.rf:
            self.skipTest("reference.sqlite not present")
        s = self.rf.summary("person:abraham")
        self.assertIsNotNone(s)
        self.assertTrue(s.get("text") or (isinstance(s.get("summary"), dict) and s["summary"].get("text")))

    def test_bridge8_active_verse_media_endpoint_shape(self):
        m = self.st.media_for("Gen.1.1") if hasattr(self.st, "media_for") else {"items": self.st.media("Gen.1.1")}
        items = m["items"] if isinstance(m, dict) else m
        self.assertIsInstance(items, list)

    def test_static_bridge_assets_and_ui_hooks(self):
        bjs = (ROOT / "app" / "static" / "bridges.js").read_text(encoding="utf-8")
        idx = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
        for tok in ("side-tab-comm", "comm-panel", "xref-method-chips", "br-book-intro-btn", "br-book-media-btn", "br-verse-media-pill", "br-reader-ents", "bridges.js"):
            self.assertIn(tok, idx)
        for fn in ("loadCommentary", "decorateXrefs", "sourceChipHtml", "openEntitySummaryPopover", "decorateReaderTimeline", "updateActiveVerseMedia", "decorateMapDrawer"):
            self.assertIn(fn, bjs)


if __name__ == "__main__":
    unittest.main(verbosity=2)

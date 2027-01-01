# Audit corrections (fix-1.0.0, 2026-12-08)
Source: the accuracy reviewer's audit (audit/audit-report.md and sample.csv, read-only). It sampled 103 facts and found 4 wrong (about 96% correct).
- `apply_fixes.py` makes every correction in one transaction, after `grok_load.py` and before `eval.py`. It refuses to run twice; to redo it, rebuild first.
- It uses plain sqlite3 with a rollback journal. **Never** use common.connect here: journal_mode=off corrupts the database on rollback.
- `resolver.py` is the context-aware name resolver. It weighs the exact evidence verse, nearby verses, chapter and book, era, co-mentioned entities, and parent links or "son of" for kings, and it treats ties as ambiguous instead of guessing. It does not use raw mention counts.
- `changelog.jsonl` has one line per change: audit_ref, category, action, db (open/private), old row, new row, method=correction. It contains no ESV text (ids, refs, relations and attributions only). `summary.json` holds the counts.
- Every corrected row has method='correction' and version 'onto-1.0.0+fix-1.0.0', and props.orig_method keeps the method it had before.
- Regression set: `../golden/regression.jsonl` (54 checks built from the audit's wrong facts). `eval.py` also runs an attribution gate.

# Contested readings (interp-1.0.0, 2026-12-08)
Source: the accuracy reviewer's `contested-tags/tags.jsonl` (477 tags; copy `interp-tags.accuracy-review-2026-12-08.jsonl`, sha256 recorded in the `src:accuracy-review` source row). The accuracy reviewer wrote its citations from memory; this pass checks them.
- `apply_interp.py` (plain sqlite3, one transaction per db, safe to rerun: it writes only rows whose new props differ; `--dry`, `--geo-only`). Back up first (`runs/be7-backup/`). Log: `changelog-interp.jsonl` (no ESV text; the second block of 477 lines records the source-check results being added). Edge tags are keyed by (src, rel, dst, ref_start) in `interp-edge-keys.json`; 0 edges needed re-keying and 0 tags were unresolved.
- `interp_verify.py` + `interp_manual.py` check each unique citation (824): Bible verses against bible.sqlite, geo candidates against geo.sqlite, CCC paragraphs on vatican.va, Talmud/Rashi/Targum on Sefaria, fathers on newadvent.org, confessions on opc.org, books on Open Library and Crossref, documents on Wikipedia. Result per citation in `interp-source-checks.json`: `source_verified` true or "unchecked" and a `level` (passage = matched text, locator = the section exists, work = the work exists, dataset). Nothing is marked false unless a check failed; none failed. "unchecked" stays visible in the app. Checking existence is not checking that the source says what the reading claims.
- `interp-ref-report.json`: every key verse checked against bible.sqlite (2,900 refs, 0 missing; 3 deuterocanonical refs are not in the Bible db and stay plain strings).
- Not done here: the 1,014 private ESV typology (prefigures) edges are not re-tagged; later pass.

# Contested readings v2 (BE-30, 2026-12-13)
- `apply_interp.py` now reads `interp-tags.accuracy-review-v2-2026-12-13.jsonl` (copy of `audit/contested-tags/tags.v2.jsonl`, sha256 dd5e872b707f...). v2 sources are objects; their `citation` is matched against `interp-source-checks.json` as before, and `check_status`, flags, notes and `original_locator` are copied into the stored source. Run 2026-12-13: 477 rows changed, 0 unresolved; second run 0 changes. `--v1` restores the old input. Log: `changelog-interp.jsonl` (477 new lines).

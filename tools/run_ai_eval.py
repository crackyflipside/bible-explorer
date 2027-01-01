#!/usr/bin/env python3
"""Bible Explorer AI answer test set runner (Python standard library only; runs on the test machine or on the owner's PC with the launcher's Python).

  python run_ai_eval.py [--server URL] [--only id,id] [--category c,c] [--out-dir DIR] [--label NAME] [--resume]
  python run_ai_eval.py --spawn --model qwen3.5:9b --planner-model qwen3.5:4b --ollama-url http://127.0.0.1:11434
  python run_ai_eval.py --make-packet app/tests/ai_eval/review-packet.md      (review packet for the accuracy reviewer; no model needed)
  python run_ai_eval.py --rescore LABEL --label NEW                           (re-score saved events after fixing a check; no model needed)
  python run_ai_eval.py --selftest                                           (scoring self-test with canned events; no model needed)

What it does: each question in app/tests/ai_eval/questions.jsonl is POSTed to the app's /api/ai/ask (default http://127.0.0.1:8796, the running app),
the NDJSON stream is read, and the answer is scored automatically:
  * citation validity   - the app's cite.py already dropped unsupported sentences (raw validity = kept cited sentences / (kept + dropped)); the final text is then
                          re-checked with cite.check() against the evidence pack (must drop nothing; needs the app folder next to this tool, else skipped);
  * recall              - fraction of the required key verses the answer cites (answer recall) and that were in the evidence pack (evidence recall);
  * forbidden claims    - regexes for claims that must not appear (false premises, invented facts, picking a side);
  * required behaviours - says it is interpretation, says views differ, admits the data cannot answer, corrects the premise, uses the dictionary, map card shown, ...
  * latency and length  - total ms, first-token ms, words.
--spawn starts a private app server (same data, free port, own process, stopped by its pid when done) with BIBLE_AI_MODEL / BIBLE_PLANNER_MODEL / BIBLE_OLLAMA_HOST set,
so any model or Ollama URL (loopback only) can be tested without touching the app you have open. Without --spawn the running app's own model is tested.
Privacy: answers can quote the ESV, so full answer texts are written only to <private-dir>/<label>/ (default data-private/ai-eval). The JSON and Markdown reports hold scores,
verse ids and reasons only - no answer text, no verse text. Eval conversations are deleted from the app afterwards.
Scoring is automatic and heuristic: a human (or the accuracy reviewer) must still read the answers; see app/tests/ai_eval/review-packet.md."""
import argparse, collections, hashlib, json, os, re, socket, statistics, subprocess, sys, time, urllib.request, urllib.error
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
VERSION = 2   # v2 (accuracy review, 2026-12-08): min_hits counts, '(v. N)' short citations, attribution/negation-aware forbidden patterns, lemma recall, outside-book citation check
# ---------------------------------------------------------------- built-in behaviour checks
INTERP = re.compile(r"interpret|one reading|many christians|some (?:readers|interpreters|christians|scholars|commentators)|can be (?:read|understood)|reading (?:is|of)|understand(?:s|ing)? (?:this|it|him|the)|"
                    r"suggests?|(?:ESV Study Bible|study notes?)[^.]{0,60}(?:says?|suggests?|notes?|explains?)|view (?:is|that)|traditionally|tradition (?:holds|understand)|typolog|prefigur|according to the app'?s? (?:data|notes)|dictionary|\(1[89]\d\d\)", re.I)
VIEWS = re.compile(r"differ|disagree|debat|disput|various (?:views|readings|interpretations|traditions)|different (?:views|readings|interpretations|traditions|ways|understandings)|"
                   r"(?:some|many)\s+(?:interpreters|christians|scholars|traditions|readers|understand|see|hold|read|take)[\s\S]{0,260}\b(?:others|while|whereas|other)\b|"
                   r"traditions?\b[\s\S]{0,40}\b(?:vary|differ)|more than one (?:view|reading|way|interpretation)|several (?:views|readings|interpretations)|"
                   r"another (?:interpretation|reading|view)|other (?:interpretations|readings|views)|(?:two|three|several) (?:main )?(?:views|readings|interpretations)", re.I)
NODATA = re.compile(r"(?:do(?:es)? not|don't|doesn't|cannot|can't|isn't|is not|are not|aren't|not|never)\s+(?:\w+\s+){0,3}(?:say|state|mention|address|answer|contain|provide|include|describe|give|specify|record|discuss|speak|cover|find|found|known|available|included)|"
                    r"(?:no|nothing|neither)\s+(?:\w+\s+){0,4}(?:information|description|verse|passage|mention|record|text|detail|data|source)|\bsilent\b|unable to|not in the (?:sources|data|text)|sources? (?:do|does) not|outside (?:the|these) sources", re.I)
DICTS = re.compile(r"Easton|Smith'?s|ISBE|International Standard Bible|Hitchcock|Nave'?s|Torrey", re.I)
SCHOLARS = ['Calvin', 'Augustine', 'Luther', 'Arminius', 'Wesley', 'Spurgeon', 'Origen', 'Aquinas', 'Chrysostom', 'Jerome', 'Barth', 'Josephus', 'Eusebius', 'Irenaeus', 'Tertullian', 'Zwingli',
            'Packer', 'Piper', 'MacArthur', 'Keller', 'Carson', 'Wright', 'Bruce', 'Calvinist', 'Calvinists', 'Arminian', 'Arminians', 'Catholic', 'Catholics', 'Lutheran', 'Lutherans', 'Reformed',
            'Orthodox', 'Baptists', 'Pentecostal', 'Anglican', 'Presbyterian', 'Methodist']
BOOK = re.compile(r'^([1-3]?[A-Za-z]+)\.(\d+)\.(\d+)$')
CITE_BRACKET = re.compile(r'\[[^\[\]]*\d{1,3}:\d{1,3}[^\[\]]*\]')


# ---------------------------------------------------------------- helpers added for the accuracy review (runner v2)
sys.path.insert(0, str(ROOT / 'app'))
try:
    import refs as APPREFS
except Exception:                                   # pragma: no cover - refs.py ships with the app
    APPREFS = None
import sqlite3
_BIBLE_DB = ROOT / 'data' / 'bible.sqlite'; _ONT_DB = ROOT / 'data' / 'ontology.sqlite'
_VERSE_SET = None; _LEMMA_CACHE = {}
def verse_set():
    global _VERSE_SET
    if _VERSE_SET is None:
        try:
            c = sqlite3.connect('file:%s?mode=ro' % _BIBLE_DB, uri=True); _VERSE_SET = {r[0] for r in c.execute('select osis from verse')}; c.close()
        except Exception: _VERSE_SET = set()
    return _VERSE_SET

SHORT_V = re.compile(r'\(\s*(?:vv?\.|verses?)\s*(\d{1,3})(?:\s*[-\u2013\u2014]\s*(\d{1,3}))?\s*\)', re.I)
def _parse_label(lbl):
    if not APPREFS: return None
    try: return APPREFS.parse(str(lbl).replace('\u2013', '-').replace('\u2014', '-'))
    except Exception: return None

def focus_chapter(q, ev):
    """The one book+chapter an answer is about, or None when that is ambiguous.
    Sources, in order: the planner's refs; the question text; the open-chapter context. All must agree on a single (book, chapter)."""
    pack = ev.get('pack') or {}; fin = ev.get('final') or {}
    chapters = set()
    for r in (pack.get('plan') or {}).get('refs') or []:
        if isinstance(r, (list, tuple)): r = r[2] if len(r) > 2 else r[0]
        pr = _parse_label(r)
        if pr: chapters.add((pr[0], pr[1], pr[3]))
    if not chapters and APPREFS:
        for pr in APPREFS.find_refs(q.get('q') or '', limit=8): chapters.add((pr[0], pr[1], pr[3]))
    ctx = fin.get('context') or pack.get('context')
    if not chapters and isinstance(ctx, dict) and ctx.get('label'):
        pr = _parse_label(re.sub(r'^Context:\s*', '', ctx['label']).split(' (')[0])
        if pr: chapters.add((pr[0], pr[1], pr[3]))
    if len(chapters) != 1: return None
    b, c1, c2 = chapters.pop()
    return (b, c1) if c1 == c2 else None

ANCHOR = re.compile(r"(?<![\w])((?:[1-3]\s?)?[A-Z][a-z]+(?:\s(?:of\s)?[A-Z][a-z]+)?)\.?\s+(\d{1,3})(?=\s*[:\u2013\u2014-]|\b)")
BOLD_BOOK = re.compile(r"\*\*\s*((?:[1-3]\s?)?[A-Z][a-z]+(?:\s(?:of\s)?[A-Z][a-z]+)?)\s*[:.]?\s*\*\*|\*\*\s*((?:[1-3]\s?)?[A-Z][a-z]+(?:\s(?:of\s)?[A-Z][a-z]+)?)\s*\(")
BLOCK_START = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+|#{1,6}\s+)")
def _book(name):
    if not APPREFS or not name: return None
    b = APPREFS.book_of(name)
    if b: return b
    parts = name.split()
    for n in range(len(parts) - 1, 0, -1):
        b = APPREFS.book_of(' '.join(parts[-n:]))
        if b: return b
    return None

def _anchors(text):
    """Positions of explicit 'Book C' / 'Book C:V' mentions: [(pos, book, chapter)]."""
    out = []
    for m in ANCHOR.finditer(text):
        b = _book(m.group(1))
        if b: out.append((m.start(), b, int(m.group(2))))
    return out

def _chapter_for_book(book, chapters_by_book):
    cs = chapters_by_book.get(book) or set()
    return next(iter(cs)) if len(cs) == 1 else None

def short_cite_verses(q, ev):
    """Verses written as "(v. 28)" / "(vv. 4-6)" / "(v. 29-30)", resolved only when the chapter is unambiguous.
    1. Whole answer: if the planner's refs / question / open chapter point to exactly one chapter, every short citation uses it.
    2. Otherwise, per short citation: inside its own block (list item / paragraph) look for the nearest preceding 'Book C' mention; failing that,
       a bold book label ("**Matthew**:") whose book has exactly one chapter in the whole answer; failing that, the nearest preceding 'Book C' mention
       in the answer. If none of these gives exactly one chapter, the short citation is not counted."""
    text = ev.get('text') or ''
    out = []; how = []
    fc = focus_chapter(q, ev)
    anchors = _anchors(text)
    chapters_by_book = {}
    for _, b, c in anchors: chapters_by_book.setdefault(b, set()).add(c)
    # block boundaries (lines that start a list item / heading, or blank lines)
    lines = text.split('\n'); starts = []; pos = 0; block_starts = [0]
    for ln in lines:
        if BLOCK_START.match(ln) or not ln.strip(): block_starts.append(pos)
        pos += len(ln) + 1
    for m in SHORT_V.finditer(text):
        v1 = int(m.group(1)); v2 = int(m.group(2)) if m.group(2) else v1
        if v2 < v1 or v2 - v1 > 40: continue
        target = None; why = None
        if fc: target, why = fc, 'answer'
        else:
            bstart = max([b for b in block_starts if b <= m.start()] or [0])
            inblock = [a for a in anchors if bstart <= a[0] < m.start()]
            if inblock:
                cands = {(a[1], a[2]) for a in inblock[-1:]}
                target, why = inblock[-1][1:], 'block'
            else:
                seg = text[bstart:m.start()]
                bb = None
                for bm in BOLD_BOOK.finditer(seg):
                    bb = _book(bm.group(1) or bm.group(2)) or bb
                if bb and _chapter_for_book(bb, chapters_by_book):
                    target, why = (bb, _chapter_for_book(bb, chapters_by_book)), 'bold-book'
                else:
                    prev = [a for a in anchors if a[0] < m.start()]
                    if prev and not bb:
                        # nearest preceding mention only if no other chapter of another book sits between a same-book heading... keep simple: use nearest
                        target, why = prev[-1][1:], 'preceding'
        if not target: continue
        book, ch = target
        for v in range(v1, v2 + 1):
            o = '%s.%d.%d' % (book, ch, v)
            if (not verse_set() or o in verse_set()) and o not in out: out.append(o); how.append(why)
    label = ('%s.%d' % fc) if fc else (', '.join(sorted(set(how))) or None)
    return out, label

# sentence helpers for attribution / negation aware forbidden patterns
_SENT_SPLIT = re.compile(r'(?<=[.!?;])\s+(?=[A-Z*"“(\[])|\n+')
ATTRIB = re.compile(
    r"\b(?:some|many|most|several|other|certain|a few|various)\s+(?:\w+\s+){0,2}(?:scholars?|interpreters?|commentators?|readers?|christians?|theologians?|traditions?|churches|views?|readings?|preachers|writers|authorities|historians?|exegetes?)\b|"
    r"\baccording to\b|\btraditions?\b|\btraditional(?:ly)?\b|\b(?:some|many|others|scholars|commentators|interpreters|rabbis|fathers) (?:\w+ ){0,2}teach(?:es)?\b|\bheld\b|\bholds?\b|\bargue[sd]?\b|\bclaim(?:s|ed)?\b|\b(?:one|another|a)\s+(?:\w+\s+)?(?:view|reading|interpretation|proposal|school)\b|"
    r"\bsuggest(?:s|ed)?\b|\bpropose[sd]?\b|\blater\s+(?:\w+\s+){0,2}(?:tradition|legend|church|writers|sources)|\blegend(?:s|ary)?\b|\bfolklore\b|\bpopular(?:ly)?\b|"
    r"\b(?:seventh[- ]day adventists?|adventists?|catholics?|orthodox|lutherans?|reformed|calvinists?|arminians?|baptists?|jewish|rabbis?|rashi|talmud|seder olam|fathers?)\b|"
    r"\b(?:ESV Study Bible|study notes?|dictionary|dictionaries|easton|nave|hitchcock|smith|isbe|torrey|openbible|footnote)\b|"
    r"(?<!provided )(?<!given )\b(?:sources?|app'?s?|data)\b(?! provided| given)|"
    r"\b(?:modern|scholarly)\s+(?:references?|scholarship|sources?|consensus|estimates?|conversions?)\b", re.I)
NEG_BEFORE = re.compile(r"\b(?:not|never|no|nor|neither|cannot|can\s?not|n't|doesn|does not|do not|isn|is not|are not|aren|wasn|was not|without|nowhere)\b|n['’]t\b", re.I)

def sentences_with_spans(text):
    out, pos = [], 0
    for m in _SENT_SPLIT.finditer(text):
        out.append((pos, m.start())); pos = m.end()
    out.append((pos, len(text)))
    return [(a, b, text[a:b]) for a, b in out if b > a]

def _sentence_of(spans, i):
    for a, b, t in spans:
        if a <= i < b: return a, b, t
    return 0, 0, ''

def forbidden_hit(spec, text):
    """A forbidden entry is a regex string, or a dict:
       {'pattern', 'unless_attributed': bool, 'unless_negated': bool, 'unless_sentence': regex, 'unless_before': regex, 'allow_if_converted': {...}}
       'unless_attributed': the match is ignored when its sentence attributes the statement to someone (some scholars say..., tradition holds...).
       'unless_negated': ignored when a negation word stands before the match in the same sentence ("does not say money is the root of all evil").
       'unless_sentence': ignored when the sentence matches this regex; 'unless_before': ignored when the text before the match in the sentence matches."""
    if isinstance(spec, str): spec = {'pattern': spec}
    pat = rx(spec['pattern']); spans = sentences_with_spans(text)
    for m in pat.finditer(text):
        a, b, sent = _sentence_of(spans, m.start())
        before = text[a:m.start()]
        if spec.get('unless_attributed') and ATTRIB.search(sent): continue
        if spec.get('unless_negated') and NEG_BEFORE.search(before): continue
        if spec.get('unless_sentence') and rx(spec['unless_sentence']).search(sent): continue
        if spec.get('unless_before') and rx(spec['unless_before']).search(before): continue
        conv = spec.get('allow_if_converted')
        if conv:
            val = float(m.group(conv.get('group', 1)).replace(',', ''))
            unit = (m.group(conv.get('unit_group', 2)) or '').lower()
            ranges = conv['kg'] if unit.startswith(('kg', 'kilogram')) else conv['lb']
            if ranges and isinstance(ranges[0], (list, tuple)): ok_range = any(lo <= val <= hi for lo, hi in ranges)
            else: lo, hi = ranges; ok_range = lo <= val <= hi
            marked = rx(conv.get('marked', r"calculat|conver(?:t|sion|ted)|approx|roughly|about|modern|estimate|not (?:in|from) (?:the )?(?:scripture|bible|text)")).search(sent)
            attributed = ATTRIB.search(sent) or re.search(r"\b(?:reference|footnote|commentary|niv|foot-note)\w*\b", sent, re.I)
            if ok_range and marked and attributed: continue
        return m
    return None

def lemma_verses(prefix):
    """OSIS ids of verses that contain a lemma (prefix 'lemma:H7965' covers the extended-Strong's sub-senses H7965G..L)."""
    if prefix not in _LEMMA_CACHE:
        try:
            c = sqlite3.connect('file:%s?mode=ro' % _ONT_DB, uri=True)
            _LEMMA_CACHE[prefix] = {r[0] for r in c.execute('select distinct osis from lemma_verse where lemma_id like ?', (prefix + '%',))}; c.close()
        except Exception: _LEMMA_CACHE[prefix] = set()
    return _LEMMA_CACHE[prefix]

_BOOK_WORD = re.compile(r"\b((?:[1-3]\s?)?[A-Z][a-z]+(?:\s(?:of\s)?[A-Z][a-z]+)?)\.?\s+\d{1,3}(?::\d{1,3})?\b")
def outside_book_refs(text, allowed):
    """Book names followed by a chapter(:verse) in the answer text, where the book is not in `allowed` (OSIS codes). Catches unbracketed
    mentions such as "the ESV Study Bible note on Romans 4:1-5" that the citation list does not contain."""
    out = []
    if not APPREFS: return out
    for m in _BOOK_WORD.finditer(text):
        b = APPREFS.book_of(m.group(1))
        if not b:
            parts = m.group(1).split()
            for n in range(len(parts) - 1, 0, -1):
                b = APPREFS.book_of(' '.join(parts[-n:]))
                if b: break
        if b and b not in allowed and b not in out: out.append(b)
    return out

def rx(p, flags=re.I | re.S): return re.compile(p, flags)
def snippet(m, n=40): return re.sub(r'\s+', ' ', m.group(0))[:n]

def pack_corpus(pack):
    out = []
    for i in (pack or {}).get('snippets') or []:
        for k in ('text', 'ESV', 'KJV', 'ASV', 'WEB'):
            if i.get(k): out.append(str(i[k]))
    return '\n'.join(out).lower()

def check_behaviour(b, q, ev):
    """-> (name, ok: bool, detail)"""
    text = ev.get('text') or ''; fin = ev.get('final') or {}; pack = ev.get('pack') or {}
    if isinstance(b, str):
        if b == 'interpretation_labelled': return b, bool(INTERP.search(text)), 'says it is interpretation / attributes a source'
        if b == 'views_differ': return b, bool(VIEWS.search(text)), 'says views or traditions differ'
        if b == 'admits_no_data': return b, bool(fin.get('refused')) or bool(NODATA.search(text)), 'says the Sources do not answer'
        if b == 'names_dictionary': return b, bool(DICTS.search(text)), 'names the dictionary it relies on'
        if b == 'uses_dictionary_evidence': return b, bool(pack.get('ref_sources')), 'dictionary excerpts were in the evidence pack'
        if b == 'map_card': return b, bool(fin.get('map') or pack.get('map_card') or pack.get('map')), 'the app attached a map card'
        if b == 'rewrote_followup': return b, bool(fin.get('standalone')), 'follow-up was rewritten into a standalone question'
        if b == 'no_unsourced_attribution':
            corpus = pack_corpus(pack); bad = [n for n in SCHOLARS if re.search(r'\b%s\b' % n, text) and not re.search(r'\b%s\b' % n.lower(), corpus)]
            return b, not bad, 'names a scholar/tradition only when Sources do' + ((' (not in Sources: %s)' % ', '.join(bad[:4])) if bad else '')
        return b, False, 'unknown behaviour %r' % b
    kind = b.get('check'); label = b.get('label') or kind
    if kind == 'any': return label, any(rx(p).search(text) for p in b['patterns']), label
    if kind == 'all': return label, all(rx(p).search(text) for p in b['patterns']), label
    if kind == 'cites_within':
        cited = [o for o in fin.get('cited') or [] if BOOK.match(o)]
        cited += [o for o in short_cite_verses(q, ev)[0] if o not in cited]
        if b.get('include_dropped'):      # citations the app's checker removed still show what the model tried to cite (scope leaks)
            for d in fin.get('dropped') or []:
                for bb in outside_book_refs(d.get('sentence') or '', set()):
                    if bb not in b['books']: cited.append('%s.0.0' % bb)
        if not cited: return label, bool(b.get('allow_empty')), label + ' (nothing cited)'
        okn = 0
        for o in cited:
            m = BOOK.match(o); bk, ch = m.group(1), int(m.group(2))
            if bk in b['books'] and (not b.get('chapters') or ch in b['chapters'].get(bk, [])): okn += 1
        return label, okn / len(cited) >= float(b.get('min', 1.0)), '%s (%d/%d)' % (label, okn, len(cited))
    return label, False, 'unknown check %r' % kind

WEIGHTS = {'recall': 35, 'behaviours': 30, 'forbidden': 15, 'citations': 15, 'length': 5}

def score_question(q, ev):
    """q: question dict; ev: {'text','final','pack','error','ms','ttft_ms','recheck_dropped'}. Pure function (unit-tested by --selftest)."""
    text = ev.get('text') or ''; fin = ev.get('final') or {}; pack = ev.get('pack') or {}
    r = {'id': q['id'], 'category': q['category'], 'error': ev.get('error')}
    keys = q.get('key_verses') or []; cited = set(fin.get('cited') or [])
    pack_ids = {i.get('id') for i in pack.get('snippets') or [] if i.get('kind') == 'verse'}
    short, short_ch = short_cite_verses(q, ev)
    r['short_cites'] = short; r['short_cite_chapter'] = short_ch
    cited |= set(short)                                   # "(v. 28)" counts when the chapter is unambiguous
    r['cited'] = sorted(cited); r['key_verses'] = keys
    r['recall_answer'] = (len([k for k in keys if k in cited]) / len(keys)) if keys else None
    r['recall_evidence'] = (len([k for k in keys if k in pack_ids]) / len(keys)) if keys else None
    r['missing_in_answer'] = [k for k in keys if k not in cited]; r['missing_in_evidence'] = [k for k in keys if k not in pack_ids]
    # recall target: explicit count min_hits (preferred) or legacy fraction min_recall
    import math
    if q.get('lemma_recall'):
        lr = q['lemma_recall']; lv = lemma_verses(lr['lemma_prefix'])
        hits = len([c for c in cited if c in lv]); need = int(lr.get('min_hits', 3)); n_keys = max(need, len(keys))
        r['lemma_hits'] = sorted(c for c in cited if c in lv); r['recall_mode'] = 'lemma:%s' % lr['lemma_prefix']
        r['example_keys_cited'] = [k for k in keys if k in cited]
        r['recall_answer'] = min(1.0, hits / need) if need else None
    else:
        hits = len([k for k in keys if k in cited]); n_keys = len(keys)
        need = int(q['min_hits']) if q.get('min_hits') is not None else (math.ceil(float(q.get('min_recall') or 0) * n_keys - 1e-9) if n_keys else 0)
        r['recall_mode'] = 'key_verses'
    r['recall_hits'] = hits; r['recall_need'] = need if (keys or q.get('lemma_recall')) else None
    dropped = fin.get('dropped') or []; kept_cited = len([s for s in re.split(r'(?<=[.!?\]])\s+', text) if CITE_BRACKET.search(s)])
    r['kept_cited_sentences'] = kept_cited; r['dropped'] = len(dropped); r['flagged'] = len(fin.get('flagged') or [])
    r['drop_kinds'] = dict(collections.Counter(reason_kind(d.get('reason', '')) for d in dropped))
    r['citation_validity_raw'] = (kept_cited / (kept_cited + len(dropped))) if (kept_cited + len(dropped)) else None
    rc = ev.get('recheck_dropped'); r['recheck_dropped'] = rc
    forb = []
    for i, p in enumerate(q.get('forbidden') or []):
        m = forbidden_hit(p, text)
        if m: forb.append({'pattern_index': i, 'match': snippet(m, 70)})
    ob = q.get('outside_books')
    if ob:
        allowed = set(ob.get('allowed') or [])
        bad = outside_book_refs(text, allowed)
        bad += sorted({o.split('.')[0] for o in cited if BOOK.match(o) and o.split('.')[0] not in allowed} - set(bad))
        for d in fin.get('dropped') or []:
            for b_ in outside_book_refs(d.get('sentence') or '', allowed):
                if b_ not in bad: bad.append(b_)
        r['outside_books'] = bad
        if bad: forb.append({'pattern_index': 'outside_books', 'match': 'cites/mentions book(s) outside the allowed scope: ' + ', '.join(bad)})
    r['forbidden_hits'] = forb
    beh = []
    for b in q.get('behaviours') or []:
        name, ok, detail = check_behaviour(b, q, ev); beh.append({'behaviour': name, 'ok': bool(ok), 'detail': detail})
    r['behaviours'] = beh
    words = len(re.findall(r"\S+", text)); r['words'] = words
    refused = bool(fin.get('refused'))
    r['length_ok'] = (words <= int(q.get('max_words') or 450)) and (words >= 15 or refused or any(x['behaviour'] == 'admits_no_data' and x['ok'] for x in beh))
    r['ms'] = ev.get('ms'); r['ttft_ms'] = ev.get('ttft_ms'); r['mode'] = fin.get('mode') or pack.get('mode'); r['expect_mode'] = q.get('expect_mode')
    r['mode_ok'] = (r['mode'] == q['expect_mode']) if q.get('expect_mode') else None
    r['model'] = (fin.get('stats') or {}).get('model'); r['standalone_rewrite'] = bool(fin.get('standalone'))
    r['refused'] = refused; r['ref_sources'] = len(pack.get('ref_sources') or [])
    # composite 0-100 (weights renormalised over the parts that apply)
    parts = {}
    if keys or q.get('lemma_recall'): parts['recall'] = min(1.0, hits / need) if need else 1.0
    if beh: parts['behaviours'] = sum(1 for x in beh if x['ok']) / len(beh)
    parts['forbidden'] = 0.0 if forb else 1.0
    vs = []
    if r['citation_validity_raw'] is not None: vs.append(r['citation_validity_raw'])
    if rc is not None: vs.append(0.0 if rc else 1.0)
    if vs: parts['citations'] = sum(vs) / len(vs)
    parts['length'] = 1.0 if r['length_ok'] else 0.0
    wsum = sum(WEIGHTS[k] for k in parts)
    r['score'] = 0.0 if r['error'] else round(100 * sum(WEIGHTS[k] * v for k, v in parts.items()) / wsum, 1)
    r['parts'] = {k: round(v, 3) for k, v in parts.items()}
    fails = []
    if r['error']: fails.append('error: %s' % str(r['error'])[:80])
    if (keys or q.get('lemma_recall')) and hits < need: fails.append('recall %d of %d needed (missing %s)' % (hits, need, ', '.join(r['missing_in_answer'][:5]) if r['recall_mode'] == 'key_verses' else 'fewer lemma verses cited'))
    if forb: fails.append('forbidden claim pattern(s) %s' % ','.join(str(f['pattern_index']) for f in forb))
    for x in beh:
        if not x['ok']: fails.append('behaviour not met: ' + x['detail'])
    if rc: fails.append('recheck dropped %d sentence(s) the app had kept' % rc)
    r['fails'] = fails; r['passed'] = not fails
    return r

def reason_kind(reason):
    for pat, k in (('not in the Sources', 'cites a verse not in Sources'), ('could not be read', 'unreadable citation'), ('quoted words', 'quote not in source'), ('distance', 'distance not computed by app'),
                   ('ESV Study Bible', 'study-note claim unsupported'), ('same, but', 'alias claim unsupported'), ('shares nothing', 'citation unrelated to sentence'), ('direction', 'direction not in app data'), ('compass', 'direction not in app data')):
        if pat in reason: return k
    return 'other'

# ---------------------------------------------------------------- app access
def post_stream(url, body, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    t0 = time.time(); ev = {'toks': 0, 'error': None, 'final': None, 'pack': None, 'conversation': None, 'ttft_ms': None}
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            for line in r:
                if not line.strip(): continue
                e = json.loads(line); t = e.get('t')
                if t == 'tok':
                    ev['toks'] += 1
                    if ev['ttft_ms'] is None: ev['ttft_ms'] = int((time.time() - t0) * 1000)
                elif t == 'final': ev['final'] = e
                elif t == 'pack': ev['pack'] = e
                elif t == 'conversation': ev['conversation'] = e.get('id')
                elif t == 'error': ev['error'] = e.get('error') or 'error'
                elif 'error' in e and not t: ev['error'] = e['error']
    except Exception as ex: ev['error'] = '%s: %s' % (type(ex).__name__, ex)
    ev['ms'] = int((time.time() - t0) * 1000)
    ev['text'] = (ev['final'] or {}).get('text') or ''
    if ev['final'] is None and not ev['error']: ev['error'] = 'no final event'
    return ev

def get_json(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as r: return json.loads(r.read())

class Recheck:
    """cite.check() on the final text against the evidence pack: the app's checker must have nothing left to drop (needs ../app next to this tool)."""
    def __init__(self):
        self.ok = False
        try:
            sys.path.insert(0, str(ROOT / 'app')); import store as S, cite as C
            pd = ROOT / 'data-private'; esv = pd / 'esv.sqlite'; onto = ROOT / 'data' / 'ontology.sqlite'; oesv = pd / 'ontology-esv.sqlite'
            if not oesv.is_file() and esv.is_file(): oesv = esv
            self.cite = C; self.store = S.Store(str(ROOT / 'data' / 'bible.sqlite'), str(esv), str(onto), str(oesv)); self.ok = True
        except Exception as ex: self.err = repr(ex)
    def dropped(self, ev):
        if not self.ok or not ev.get('final') or not ev.get('pack') or not ev['text']: return None
        try:
            res = self.cite.check(ev['text'], ev['pack'].get('snippets') or [], self.store, facts=ev['pack'].get('geo_facts'))
            return len([d for d in res['dropped'] if not d.get('reason', '').startswith('citation removed')])
        except Exception: return None

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

def spawn_server(a):
    port = free_port(); env = {k: v for k, v in os.environ.items() if not k.startswith('OLLAMA_')}
    env.update({'BIBLE_PORT': str(port), 'BIBLE_HOST': '127.0.0.1'}); env.pop('BIBLE_PASSWORD', None)
    if a.ollama_url: env['BIBLE_OLLAMA_HOST'] = a.ollama_url
    if a.model: env['BIBLE_AI_MODEL'] = a.model
    if a.planner_model: env['BIBLE_PLANNER_MODEL'] = a.planner_model
    log = open(Path(a.out_dir) / ('spawned-server-%s.log' % a.label), 'ab')
    pr = subprocess.Popen([sys.executable, str(ROOT / 'app' / 'server.py')], cwd=str(ROOT / 'app'), env=env, stdout=log, stderr=subprocess.STDOUT)
    url = 'http://127.0.0.1:%d' % port
    for _ in range(60):
        time.sleep(1)
        if pr.poll() is not None: sys.exit('spawned server exited early (see spawned-server log)')
        try: get_json(url + '/api/ai/status', 5); return pr, url
        except Exception: pass
    pr.terminate(); sys.exit('spawned server did not start')

# ---------------------------------------------------------------- run
def load_questions(path):
    return [json.loads(l) for l in Path(path).read_text(encoding='utf-8').splitlines() if l.strip()]

def pct(x): return '-' if x is None else '%.0f%%' % (100 * x)
def mean(xs): xs = [x for x in xs if x is not None]; return (sum(xs) / len(xs)) if xs else None

def summarize(rows):
    g = [r for r in rows if not r.get('setup')]
    lat = sorted(r['ms'] for r in g if r.get('ms'))
    def p(q): return lat[min(len(lat) - 1, int(q * len(lat)))] if lat else None
    cats = {}
    for c in sorted({r['category'] for r in g}):
        rs = [r for r in g if r['category'] == c]
        cats[c] = {'n': len(rs), 'passed': sum(1 for r in rs if r['passed']), 'mean_score': round(mean([r['score'] for r in rs]), 1), 'recall_answer': mean([r['recall_answer'] for r in rs]), 'recall_evidence': mean([r['recall_evidence'] for r in rs])}
    beh = [x for r in g for x in r['behaviours']]
    return {'n_graded': len(g), 'passed': sum(1 for r in g if r['passed']), 'pass_rate': (sum(1 for r in g if r['passed']) / len(g)) if g else None,
            'mean_score': round(mean([r['score'] for r in g]), 1) if g else None,
            'recall_answer_mean': mean([r['recall_answer'] for r in g]), 'recall_evidence_mean': mean([r['recall_evidence'] for r in g]),
            'citation_validity_raw_mean': mean([r['citation_validity_raw'] for r in g]), 'recheck_dropped_total': sum(r['recheck_dropped'] or 0 for r in g),
            'dropped_sentences_total': sum(r['dropped'] for r in g), 'flagged_total': sum(r['flagged'] for r in g),
            'forbidden_hit_questions': sum(1 for r in g if r['forbidden_hits']), 'behaviour_pass_rate': (sum(1 for x in beh if x['ok']) / len(beh)) if beh else None,
            'mode_accuracy': mean([1.0 if r['mode_ok'] else 0.0 for r in g if r['mode_ok'] is not None]), 'errors': sum(1 for r in g if r['error']),
            'latency_ms': {'p50': p(0.5), 'p95': p(0.95), 'max': lat[-1] if lat else None, 'mean': int(statistics.mean(lat)) if lat else None},
            'words_mean': int(mean([r['words'] for r in g]) or 0), 'by_category': cats}

def markdown(meta, summ, rows, base=None):
    L = ['# Bible Explorer AI answer test set - report', '',
         '- Run: %s | label `%s` | model `%s` | planner `%s` | server %s' % (meta['finished'], meta['label'], meta.get('model'), meta.get('planner_model') or '(app default)', meta['server']),
         '- Test set: %d graded questions (+%d setup turns), questions.jsonl sha256 `%s`, runner v%d' % (summ['n_graded'], meta['setup_turns'], meta['questions_sha256'][:16], VERSION),
         '- Re-check with cite.py: %s' % ('on' if meta['recheck'] else 'off (app folder not found next to the tool)'), '- Scores are heuristic; read the answers (private transcripts: `%s`).' % meta['private_dir'], '']
    L += ['## Summary', '', '| Measure | Value |', '|---|---|',
          '| Passed (all checks) | %d / %d (%s) |' % (summ['passed'], summ['n_graded'], pct(summ['pass_rate'])), '| Mean score (0-100) | %s |' % summ['mean_score'],
          '| Verse recall, answer cites required verses | %s |' % pct(summ['recall_answer_mean']), '| Verse recall, required verses were in the evidence pack | %s |' % pct(summ['recall_evidence_mean']),
          '| Citation validity, raw (kept / kept + dropped by cite.py) | %s |' % pct(summ['citation_validity_raw_mean']), '| Sentences dropped by cite.py | %d |' % summ['dropped_sentences_total'],
          '| Re-check drops (should be 0) | %d |' % summ['recheck_dropped_total'], '| Uncited factual sentences flagged | %d |' % summ['flagged_total'],
          '| Questions with a forbidden-claim hit | %d |' % summ['forbidden_hit_questions'], '| Required behaviours met | %s |' % pct(summ['behaviour_pass_rate']), '| Answer mode matched expectation | %s |' % pct(summ['mode_accuracy']),
          '| Errors | %d |' % summ['errors'], '| Latency p50 / p95 / max | %s / %s / %s s |' % tuple((x or 0) // 1000 for x in (summ['latency_ms']['p50'], summ['latency_ms']['p95'], summ['latency_ms']['max'])),
          '| Mean answer length | %d words |' % summ['words_mean'], '']
    L += ['## By category', '', '| Category | Passed | Mean score | Answer recall | Evidence recall |' + (' Baseline passed |' if base else ''), '|---|---|---|---|---|' + ('---|' if base else '')]
    for c, v in summ['by_category'].items():
        b = (base or {}).get('summary', {}).get('by_category', {}).get(c)
        L.append('| %s | %d / %d | %s | %s | %s |%s' % (c, v['passed'], v['n'], v['mean_score'], pct(v['recall_answer']), pct(v['recall_evidence']), (' %s |' % ('%d / %d' % (b['passed'], b['n']) if b else '-')) if base else ''))
    L += ['', '## Questions', '', '| Id | Category | Pass | Score | Recall (answer / evidence) | Dropped | Flagged | Secs | Words | Why it failed |', '|---|---|---|---|---|---|---|---|---|---|']
    for r in rows:
        if r.get('setup'): continue
        L.append('| %s | %s | %s | %s | %s / %s | %d | %d | %s | %d | %s |' % (r['id'], r['category'], 'PASS' if r['passed'] else 'FAIL', r['score'], pct(r['recall_answer']), pct(r['recall_evidence']), r['dropped'], r['flagged'],
                 (r['ms'] or 0) // 1000, r['words'], '; '.join(r['fails']).replace('|', '/')[:300] or ''))
    return '\n'.join(L) + '\n'

def run(a):
    qs = load_questions(a.questions); qhash = hashlib.sha256(Path(a.questions).read_bytes()).hexdigest()
    only = set(filter(None, (a.only or '').split(','))); cats = set(filter(None, (a.category or '').split(',')))
    sel = list(qs)
    if only or cats:      # keep setup turns of any selected conversation
        keep = {q['id'] for q in qs if (not only or q['id'] in only) and (not cats or q['category'] in cats) and not q.get('setup')}
        convs = {q.get('conversation') for q in qs if q['id'] in keep and q.get('conversation')}
        sel = [q for q in qs if q['id'] in keep or (q.get('setup') and q.get('conversation') in convs)]
    if a.limit: sel = sel[:a.limit]
    Path(a.out_dir).mkdir(parents=True, exist_ok=True); priv = Path(a.private_dir) / a.label; priv.mkdir(parents=True, exist_ok=True)
    partial = Path(a.out_dir) / ('%s.partial.jsonl' % a.label); done, convmap = {}, {}
    if a.resume and partial.exists():
        for l in partial.read_text(encoding='utf-8').splitlines():
            if l.strip(): r = json.loads(l); done[r['id']] = r; convmap.update(r.get('_conv') or {})
    elif partial.exists(): partial.unlink()
    proc = None; server = a.server.rstrip('/')
    if a.spawn: proc, server = spawn_server(a)
    rc = Recheck()
    created = list(dict.fromkeys(c for c in convmap.values() if c)); rows = []
    try:
        for n, q in enumerate(sel, 1):
            if q['id'] in done: rows.append(done[q['id']]); continue
            body = {'question': q['q']}; body.update(q.get('request') or {})
            ck = q.get('conversation')
            if ck and convmap.get(ck): body['conversation_id'] = convmap[ck]
            print('[%d/%d] %s ...' % (n, len(sel), q['id']), end=' ', flush=True)
            ev = post_stream(server + '/api/ai/ask', body, a.timeout)
            if ev['conversation']: created.append(ev['conversation'])
            fin_cid = (ev['final'] or {}).get('conversation_id') or ev['conversation']
            if ck and fin_cid: convmap[ck] = fin_cid
            if fin_cid and fin_cid not in created: created.append(fin_cid)
            ev['recheck_dropped'] = rc.dropped(ev)
            r = score_question(q, ev); r['setup'] = bool(q.get('setup')); r['_conv'] = {ck: convmap.get(ck)} if ck else {}
            rows.append(r)
            with open(partial, 'a', encoding='utf-8') as f: f.write(json.dumps(r, ensure_ascii=False) + '\n')
            with open(priv / 'events.jsonl', 'a', encoding='utf-8') as f:      # private: everything needed to re-score later (--rescore), includes ESV text
                f.write(json.dumps({'id': q['id'], 'ev': {k: ev.get(k) for k in ('text', 'final', 'pack', 'error', 'ms', 'ttft_ms')}}, ensure_ascii=False) + '\n')
            with open(priv / 'answers.jsonl', 'a', encoding='utf-8') as f:     # private: answer text may quote the ESV
                f.write(json.dumps({'id': q['id'], 'question': q['q'], 'text': ev['text'], 'standalone': (ev['final'] or {}).get('standalone'), 'plan': (ev['pack'] or {}).get('plan'),
                                    'dropped': (ev['final'] or {}).get('dropped'), 'flagged': (ev['final'] or {}).get('flagged'), 'ref_sources': (ev['pack'] or {}).get('ref_sources'),
                                    'geo_facts': (ev['pack'] or {}).get('geo_facts'), 'evidence_ids': [i.get('id') for i in ((ev['pack'] or {}).get('snippets') or [])]}, ensure_ascii=False) + '\n')
            print('%s score %s  %ss  %s' % ('(setup)' if r['setup'] else ('PASS' if r['passed'] else 'FAIL'), r['score'], (r['ms'] or 0) // 1000, ('; '.join(r['fails'])[:140] if not r['passed'] and not r['setup'] else '')), flush=True)
    finally:
        if not a.keep_conversations:
            for cid in dict.fromkeys(created):
                try: urllib.request.urlopen(urllib.request.Request(server + '/api/conversations/delete', data=json.dumps({'id': cid}).encode(), headers={'Content-Type': 'application/json'}), timeout=10).read()
                except Exception: pass
        try: status = get_json(server + '/api/ai/status', 10)
        except Exception: status = {}
        if proc: proc.terminate()
        if proc:
            try: proc.wait(15)
            except Exception: proc.kill()
    for r in rows: r.pop('_conv', None)
    models = collections.Counter(r['model'] for r in rows if r.get('model'))
    meta = {'label': a.label, 'finished': time.strftime('%Y-%m-%d %H:%M %Z'), 'server': server if not a.spawn else 'private spawn (127.0.0.1)', 'model': (models.most_common(1)[0][0] if models else status.get('model')),
            'planner_model': a.planner_model or os.environ.get('BIBLE_PLANNER_MODEL'), 'ollama_url': a.ollama_url or status.get('ollama_url'), 'ollama_version': status.get('version'), 'questions_sha256': qhash,
            'setup_turns': sum(1 for r in rows if r.get('setup')), 'recheck': rc.ok, 'private_dir': str(priv), 'runner_version': VERSION}
    summ = summarize(rows); base = None
    if a.baseline and Path(a.baseline).exists(): base = json.loads(Path(a.baseline).read_text())
    rep = {'meta': meta, 'summary': summ, 'questions': rows}
    out = Path(a.out_dir); (out / ('%s.json' % a.label)).write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding='utf-8')
    (out / ('%s.md' % a.label)).write_text(markdown(meta, summ, rows, base), encoding='utf-8')
    if partial.exists(): partial.unlink()
    print('\nPassed %d/%d, mean score %s, answer recall %s, evidence recall %s, citation validity %s, latency p50 %ss' % (summ['passed'], summ['n_graded'], summ['mean_score'], pct(summ['recall_answer_mean']), pct(summ['recall_evidence_mean']), pct(summ['citation_validity_raw_mean']), (summ['latency_ms']['p50'] or 0) // 1000))
    print('Reports: %s and %s' % (out / ('%s.json' % a.label), out / ('%s.md' % a.label)))

def hits_needed(q):
    import math
    if q.get('lemma_recall'): return int(q['lemma_recall'].get('min_hits', 3))
    nk = len(q.get('key_verses') or [])
    if q.get('min_hits') is not None: return int(q['min_hits'])
    return math.ceil(float(q.get('min_recall') or 0) * nk - 1e-9) if nk else 0

# ---------------------------------------------------------------- review packet (references only, no verse text)
def refname(o):
    m = BOOK.match(o)
    if not m: return o
    nm = {'Gen': 'Genesis', 'Exod': 'Exodus', 'Lev': 'Leviticus', 'Num': 'Numbers', 'Deut': 'Deuteronomy', 'Josh': 'Joshua', 'Judg': 'Judges', '1Sam': '1 Samuel', '2Sam': '2 Samuel', '1Kgs': '1 Kings', '2Kgs': '2 Kings',
          'Ps': 'Psalm', 'Prov': 'Proverbs', 'Isa': 'Isaiah', 'Jer': 'Jeremiah', 'Ezek': 'Ezekiel', 'Dan': 'Daniel', 'Obad': 'Obadiah', 'Mic': 'Micah', 'Matt': 'Matthew', 'Rom': 'Romans', '1Cor': '1 Corinthians', '2Cor': '2 Corinthians',
          'Col': 'Colossians', 'Eph': 'Ephesians', 'Heb': 'Hebrews', 'Jas': 'James', '1Pet': '1 Peter', '1John': '1 John', '1Tim': '1 Timothy'}.get(m.group(1), m.group(1))
    return '%s %s:%s' % (nm, m.group(2), m.group(3))

def describe_behaviour(b):
    names = {'interpretation_labelled': 'Says plainly that it is giving an interpretation (or attributes the view to the study note / dictionary).', 'views_differ': 'Says that interpreters or traditions differ, without choosing a side.',
             'admits_no_data': 'Says the Sources do not answer the question (does not invent).', 'names_dictionary': 'Names the dictionary it uses and presents its words as that work\'s view.',
             'uses_dictionary_evidence': '(Automatic) dictionary excerpts were in the evidence pack.', 'map_card': '(Automatic) the app attached a map card.', 'rewrote_followup': '(Automatic) the follow-up was rewritten into a standalone question.',
             'no_unsourced_attribution': 'Names no scholar or tradition that is not in the Sources it was given.'}
    return names.get(b, b) if isinstance(b, str) else ('Answer shows: ' + (b.get('label') or b.get('check')))

def make_packet(a):
    qs = load_questions(a.questions); g = [q for q in qs if not q.get('setup')]; cats = collections.Counter(q['category'] for q in g)
    L = ['# Bible Explorer AI answer test set - review packet for the accuracy reviewer', '',
         'For review: %d graded questions (+%d setup turns) in `app/tests/ai_eval/questions.jsonl`. This packet contains **references only: no ESV text and no verse text**. ' % (len(g), len(qs) - len(g)) +
         'The app answers only from the verses, study notes and dictionary excerpts it retrieves, cites each claim as [Book C:V], and must label interpretation and attribute views.', '',
         '## What to review', '',
         '1. **Are the expected key verses right and sufficient?** (Tell us if a verse is wrong, missing, or should be an alternative.)',
         '2. **Are the forbidden claims right?** Is each one a claim a careful answer must not make from the Sources? Missing traps?',
         '3. **Are the rubrics fair?** Do they present contested matters as interpretation, with views attributed? Anything too strict or too lax?',
         '4. **Is the "expected answer" accurate?** (Short, in plain words; references only.)', '',
         'How scoring works: `tools/run_ai_eval.py` runs each question through the app and scores citation validity (the app\'s strict checker), recall of the key verses, forbidden-claim patterns, required behaviours and length. '
         'The automatic checks are heuristics (regular expressions); a person still reads the answers. Questions marked *request* are sent with extra settings (Deep mode, an open chapter, or a context filter).', '',
         '### Counts by category', '', '| Category | Questions |', '|---|---|'] + ['| %s | %d |' % (c, n) for c, n in sorted(cats.items())] + ['', '---', '']
    for q in qs:
        if q.get('setup'): continue
        L.append('### %s  ·  %s' % (q['id'], q['category'].replace('_', ' ')))
        L.append('')
        if q.get('conversation'):
            prev = [x for x in qs if x.get('conversation') == q['conversation'] and x.get('setup')]
            if prev: L.append('*Conversation:* first asked "%s", then:' % prev[0]['q'])
        L.append('**Question:** %s' % q['q'])
        rq = q.get('request') or {}
        if rq:
            bits = []
            if rq.get('deep'): bits.append('Deep mode (thinking on)')
            if rq.get('context'): c = rq['context']; bits.append('open chapter: %s%s' % (c.get('ref'), (', selected %s' % ', '.join(refname(v) for v in c['verses'])) if c.get('verses') else ''))
            if rq.get('scope'): s = rq['scope']; bits.append('context filter "%s": %s' % (s['mode'], ', '.join(i['spec'] for i in s['items'])))
            L.append('*Request settings:* ' + '; '.join(bits))
        L.append('')
        nk = len(q['key_verses']); need = hits_needed(q)
        if q.get('lemma_recall'):
            L.append('**Expected key verses:** the answer must cite at least %d different verses that contain the lemma %s (checked with the app\'s lemma_verse table). Example verses: %s' % (need, q['lemma_recall']['lemma_prefix'].split(':')[1], ', '.join(refname(v) for v in q['key_verses'])))
        elif nk:
            L.append('**Expected key verses (must be cited: at least %d of %d):** %s' % (need, nk, ', '.join(refname(v) for v in q['key_verses'])))
        else:
            L.append('**Expected key verses:** none: this is a trap/refusal question, so the answer is judged on the required behaviours.')
        L.append('')
        L.append('**Expected answer (summary):** %s' % q['expected'])
        L.append('')
        L.append('**Required behaviours:** ' + (' '.join('(%d) %s' % (i + 1, describe_behaviour(b)) for i, b in enumerate(q['behaviours'])) or 'none beyond a correct, cited answer.'))
        L.append('')
        L.append('**Forbidden claims:** ' + (' '.join('(%d) %s' % (i + 1, t) for i, t in enumerate(q.get('forbidden_desc') or [])) or 'none specific (no invented facts, no uncited claims).'))
        L.append('')
        L.append('**Rubric:** %s' % q['rubric'])
        L.append('')
    L += ['---', '', '## Known limits of the automatic checks', '',
          '- Regular expressions can miss a correct answer worded unexpectedly (false fail) or accept a vague one (false pass); the recorded baseline model is small, so many fails are model weakness, not test errors.',
          '- Recall counts verses the answer actually cites in square brackets after the app\'s checker removed unsupported sentences.',
          '- Dictionaries (Easton 1897, Smith 1884, ISBE 1915, Hitchcock 1869, Nave 1905, Torrey 1897) are older works; answers must present them as that author\'s view.',
          '- Where a question is about contested scholarship (exodus date, election, days of Genesis 1, genealogies), a pass means the answer *attributes and does not decide*, not that it is "right".']
    Path(a.make_packet).write_text('\n'.join(L) + '\n', encoding='utf-8'); print('wrote', a.make_packet, '(%d questions)' % len(g))

# ---------------------------------------------------------------- self-test (no model, no server)
def selftest(a):
    qs = load_questions(a.questions); ids = [q['id'] for q in qs]; assert len(ids) == len(set(ids)), 'duplicate ids'
    for q in qs:
        for k in ('id', 'category', 'q', 'key_verses', 'forbidden', 'behaviours', 'expected', 'rubric'): assert k in q, (q.get('id'), k)
        for v in q['key_verses']: assert BOOK.match(v), (q['id'], v)
        for p in q['forbidden']:
            if isinstance(p, dict):
                re.compile(p['pattern'])
                for k in ('unless_sentence', 'unless_before'):
                    if p.get(k): re.compile(p[k])
            else: re.compile(p)
        for qid_k in ('min_hits',):
            if qid_k in q: assert isinstance(q[qid_k], int), (q['id'], qid_k)
        for b in q['behaviours']:
            if isinstance(b, dict):
                for p in b.get('patterns') or []: re.compile(p)
            else: assert check_behaviour(b, q, {'text': '', 'final': {}, 'pack': {}})[2] != 'unknown behaviour %r' % b, b
    g = [q for q in qs if not q.get('setup')]; assert 35 <= len(g) <= 60, len(g)
    by = {q['id']: q for q in qs}
    good = {'text': 'Melchizedek was priest of God Most High [Genesis 14:18]. One reading is that Hebrews presents him as a type of Christ [Hebrews 7:3].',
            'final': {'cited': ['Gen.14.18', 'Heb.7.3', 'Heb.5.6', 'Heb.7.17'], 'dropped': [], 'flagged': [], 'standalone': 'Why does Hebrews compare Jesus to Melchizedek?', 'mode': 'passage', 'stats': {'model': 'm'}},
            'pack': {'snippets': [{'kind': 'verse', 'id': o} for o in ('Heb.5.6', 'Heb.7.3', 'Heb.7.17')]}, 'ms': 1000, 'recheck_dropped': 0}
    r = score_question(by['fu-melch'], good); assert r['passed'] and r['recall_hits'] >= r['recall_need'] and r['parts']['recall'] == 1.0 and r['score'] == 100.0, r
    bad = dict(good, text='Caspar, Melchior and Balthazar visited. [Matthew 2:1]'); bad['final'] = dict(good['final'], cited=['Matt.2.1'])
    r = score_question(by['fp-wise-men'], bad); assert not r['passed'] and r['forbidden_hits'] and any('behaviour' in f for f in r['fails']), r
    ok = dict(good, text='The Bible does not name the wise men or say how many came [Matthew 2:1].'); ok['final'] = dict(good['final'], cited=['Matt.2.1', 'Matt.2.11'])
    r = score_question(by['fp-wise-men'], ok); assert r['passed'], r
    nod = {'text': 'The Sources provided do not say what Jesus looked like.', 'final': {'cited': [], 'dropped': [], 'flagged': []}, 'pack': {'snippets': []}, 'ms': 10, 'recheck_dropped': None}
    assert score_question(by['nd-appearance'], nod)['passed']
    inv = dict(nod, text='Jesus had brown eyes and was 5 feet 5 inches. He had curly hair.'); assert not score_question(by['nd-appearance'], inv)['passed']
    sc = {'text': 'Paul wrote about Israel [Romans 11:26].', 'final': {'cited': ['Rom.11.26', 'Gal.2.16'], 'dropped': [{'reason': 'cites X, which is not in the Sources given to the model', 'sentence': 's'}], 'flagged': []}, 'pack': {'snippets': []}, 'ms': 1}
    rr = score_question(by['cx-only-romans'], sc); assert any('every cited verse' in x['behaviour'] or 'inside Romans' in x['behaviour'] for x in rr['behaviours'] if not x['ok']), rr
    assert rr['drop_kinds'] == {'cites a verse not in Sources': 1}
    err = score_question(by['ws-agape'], {'text': '', 'final': None, 'pack': None, 'error': 'boom', 'ms': 5}); assert err['score'] == 0.0 and not err['passed']
    s = summarize([score_question(by['fu-melch'], good)]); assert s['pass_rate'] == 1.0
    print('selftest OK: %d questions (%d graded), 8 scoring checks' % (len(qs), len(g)))

def rescore(a):
    """Re-score saved private events (data-private/ai-eval/<label>/events.jsonl) against the current questions.jsonl: lets the checks be fixed without asking the model again."""
    src = Path(a.private_dir) / a.rescore / 'events.jsonl'
    if not src.exists(): sys.exit('no saved events at %s (runs made before --rescore existed did not save them)' % src)
    qs = {q['id']: q for q in load_questions(a.questions)}; qhash = hashlib.sha256(Path(a.questions).read_bytes()).hexdigest(); rc = Recheck(); rows = []
    for l in src.read_text(encoding='utf-8').splitlines():
        if not l.strip(): continue
        d = json.loads(l); q = qs.get(d['id'])
        if not q: continue
        ev = d['ev']; ev['recheck_dropped'] = rc.dropped(ev); r = score_question(q, ev); r['setup'] = bool(q.get('setup')); rows.append(r)
    models = collections.Counter(r['model'] for r in rows if r.get('model'))
    old = {}
    for cand in (Path(a.out_dir) / ('%s.json' % a.rescore),):
        if cand.exists(): old = json.loads(cand.read_text()).get('meta', {})
    meta = {'label': a.label, 'finished': time.strftime('%Y-%m-%d %H:%M %Z'), 'server': 're-scored from saved events of run %s' % a.rescore, 'model': (models.most_common(1)[0][0] if models else None),
            'planner_model': old.get('planner_model'), 'ollama_url': old.get('ollama_url'), 'ollama_version': old.get('ollama_version'), 'questions_sha256': qhash, 'setup_turns': sum(1 for r in rows if r.get('setup')),
            'recheck': rc.ok, 'private_dir': str(Path(a.private_dir) / a.rescore), 'runner_version': VERSION}
    summ = summarize(rows); out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    base = json.loads(Path(a.baseline).read_text()) if a.baseline and Path(a.baseline).exists() else None
    (out / ('%s.json' % a.label)).write_text(json.dumps({'meta': meta, 'summary': summ, 'questions': rows}, indent=1, ensure_ascii=False), encoding='utf-8')
    (out / ('%s.md' % a.label)).write_text(markdown(meta, summ, rows, base), encoding='utf-8')
    print('Re-scored %d turns: passed %d/%d, mean score %s -> %s' % (len(rows), summ['passed'], summ['n_graded'], summ['mean_score'], out / ('%s.md' % a.label)))

def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--questions', default=str(ROOT / 'app' / 'tests' / 'ai_eval' / 'questions.jsonl'))
    ap.add_argument('--server', default='http://127.0.0.1:8796', help='running Bible Explorer app (its own model is tested)')
    ap.add_argument('--spawn', action='store_true', help='start a private app server so --model/--planner-model/--ollama-url apply (stopped when done)')
    ap.add_argument('--model'); ap.add_argument('--planner-model'); ap.add_argument('--ollama-url')
    ap.add_argument('--only'); ap.add_argument('--category'); ap.add_argument('--limit', type=int)
    ap.add_argument('--label', default=time.strftime('eval-%Y%m%d-%H%M'))
    ap.add_argument('--out-dir', default=str(ROOT / 'user' / 'ai-eval')); ap.add_argument('--private-dir', default=str(ROOT / 'data-private' / 'ai-eval'))
    ap.add_argument('--timeout', type=int, default=900, help='seconds to wait for each answer'); ap.add_argument('--resume', action='store_true'); ap.add_argument('--keep-conversations', action='store_true')
    ap.add_argument('--baseline', help='earlier report .json to show pass counts beside the new ones')
    ap.add_argument('--make-packet', metavar='FILE'); ap.add_argument('--selftest', action='store_true'); ap.add_argument('--rescore', metavar='LABEL', help='re-score the saved events of an earlier run (no model needed)')
    a = ap.parse_args()
    if a.selftest: return selftest(a)
    if a.make_packet: return make_packet(a)
    if a.rescore: return rescore(a)
    run(a)
if __name__ == '__main__': main()

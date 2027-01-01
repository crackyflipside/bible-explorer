"""Contested readings for the AI (interp-1.0.0, accuracy reviewer review 2026-12-08).
When the evidence for a question includes an object or verse that carries props.interpretive_status, its readings (tradition, position, key verses, source and
whether the source was verified) go into the evidence pack as a DATA line, the key verses are added to Sources so they can be cited, and the answer is checked:
it must say the point is disputed, name at least two traditions/views, and flag a textual variant. If the model did not, the app appends a short block built
from the stored readings (not from the model) and marks it as such. Interpretation, never fact."""
import re
import refs

DISPUTE = re.compile(r"disput|differ|debat|contest|uncertain|vary|varies|divid|disagree|not agreed|no consensus|several (?:views|readings|interpretations|proposals)|more than one|competing|other (?:views|readings)|another (?:view|reading)", re.I)
VARIANT = re.compile(r"manuscript|variant|textual|omit|omitted|later addition|not (?:in|found in) the (?:earliest|oldest|earlier)|earliest (?:copies|witnesses|manuscripts)|oldest|critical text|textus receptus|majority text|byzantine|originally|added later|not original|late (?:greek|manuscripts)|vulgate", re.I)
RULE = ('INTERPRETATION RULE: DATA lines headed "contested readings" show that traditions or scholars differ on this point. In your answer say plainly that it is disputed or uncertain, '
        'give at least two of the listed readings, each attributed by name (for example "Catholic teaching holds ...; most Reformed readers ..."), and never state one reading as plain fact. '
        'If the DATA line says the text varies, mention the manuscript difference first. Cite verses only as [Book 1:1] in square brackets, for example [Isaiah 14:12], using the key verses given in Sources; never put a reading or a quotation inside square brackets.')

def tradition_keys(t):
    """'Catholic (CCC 499)' -> 'catholic'; 'Rabbinic Jewish' -> 'rabbinic'; keeps the first distinctive word"""
    w = re.findall(r"[A-Za-z][A-Za-z\-']+", t or '')
    skip = {'the', 'of', 'a', 'an', 'in', 'and', 'traditional', 'some', 'many', 'most', 'modern', 'early', 'later', 'classical', 'common', 'general'}
    w = [x for x in w if x.lower() not in skip]
    return w[0].lower() if w else (t or '').lower()

def lab(o):
    try: return refs.label(o)
    except Exception: return o.replace('.', ' ', 1).replace('.', ':')

class Interp:
    def __init__(self, store): self.s = store
    def available(self):
        try: return self.s.interp_ok()
        except Exception: return False
    def candidates(self, question, plan, snippet_ids, extra_entity_ids=()):
        """-> ranked [(score, id)] of tagged ids that the evidence touches"""
        ids, score = {}, {}
        for e in plan.get('entities') or []:
            if e.get('id'): ids[e['id']] = 3.0
        for i in extra_entity_ids: ids.setdefault(i, 1.0)
        for o in snippet_ids: ids.setdefault('verse:' + o, 2.0)
        got = self.s.interp_lookup(list(ids))
        qs = {w[:5] for w in re.findall(r'[a-z]{4,}', (question or '').lower())}
        out = []
        for k, ix in got.items():
            if ix['kind'] == 'edge' or ix['n_readings'] < 2 or ix['inherited_from']: continue
            lab = {w[:5] for w in re.findall(r'[a-z]{4,}', (ix['label'] or '').lower())}
            sc = ids[k] + 1.5 * len(qs & lab) + (0.5 if ix['textual_variant'] else 0)
            if k.startswith('verse:') and (ix['label'] or '').lower() in (question or '').lower(): sc += 3.0       # the verse itself is named in the question
            out.append((sc, k))
        out.sort(key=lambda x: (-x[0], x[1]))
        return out
    @staticmethod
    def _src_txt(rd):
        # BE-30: red/yellow flagged sources (tags v2 source check) are never described as checked
        srcs = [s for s in rd.get('sources') or [] if isinstance(s, dict)]
        red = [s for s in srcs if s.get('flag') == 'red']; yel = [s for s in srcs if s.get('flag') == 'yellow']
        ok = [s for s in srcs if s.get('source_verified') is True and not s.get('flag')]; un = [s for s in srcs if s.get('source_verified') != True and not s.get('flag')]
        fp = ['RED FLAG, not verified (%s): %s' % ('wrong attribution' if 'wrong' in (s.get('flag_reason') or '') else 'source could not be verified', s['citation']) for s in red[:2]]
        fp += ['partly supported only: %s' % s['citation'] for s in yel[:2]]
        parts = []
        if ok: parts.append('source checked: ' + '; '.join(s['citation'] for s in ok[:2]))
        if un and not ok: parts.append('source not yet verified: ' + un[0]['citation'])
        return ' '.join(fp + parts)
    def evidence_for(self, question, plan, snippet_ids, extra_entity_ids=(), max_items=3, max_readings=5):
        if not self.available(): return None
        cands = self.candidates(question, plan, snippet_ids, extra_entity_ids)
        items, facts, verses, seen = [], [], [], set()
        top = cands[0][0] if cands else 0
        for sc, k in cands:
            if len(items) >= max_items or sc < top - 2.0: break                   # keep only items about as relevant as the best one
            d = self.s.interp_detail(k)
            if not d or len(d.get('readings') or []) < 2: continue
            sig = (d.get('summary') or '')[:80]
            if sig in seen: continue                                              # neighbouring verses that carry the same tag (e.g. Mark 16:9-20): show once
            seen.add(sig)
            rds = d['readings'][:max_readings]
            lines = []
            for rd in rds:
                kr = [r for r in rd.get('key_refs') or [] if re.match(r'^[1-3A-Za-z]+\.\d+\.\d+', r)][:3]
                lines.append('%s: %s%s%s' % (rd['tradition'], rd['position'], (' (verses: %s)' % ', '.join(lab(r.split('-')[0]) for r in kr)) if kr else '', (' (' + self._src_txt(rd) + ')') if self._src_txt(rd) else ''))
                for r in kr:
                    o = r.split('-')[0]
                    if o not in verses: verses.append(o)
            tv = d['status'] == 'textual_variant' or 'text-critical' in (d.get('dimensions') or [])
            text = '%s [%s%s]: %s Readings: %s' % (d['label'], d['status_label'], '; the text varies between manuscripts' if tv else '', d.get('summary') or '', ' | '.join(lines))
            facts.append({'kind': 'fact', 'id': 'interp:' + k, 'text': text, 'why': 'contested readings (interpretation data, accuracy review; attributed views)'})
            items.append({'id': k, 'label': d['label'], 'status': d['status'], 'status_label': d['status_label'], 'summary': d.get('summary'), 'textual_variant': tv,
                          'readings': [{'tradition': rd['tradition'], 'position': rd['position'], 'key_refs': rd.get('key_refs') or [], 'sources': [{'citation': s['citation'], 'verified': s.get('source_verified'), **({'flag': s['flag'], 'flag_reason': s.get('flag_reason'), 'flag_evidence': s.get('flag_evidence')} if s.get('flag') else {})} for s in rd.get('sources') or []]} for rd in rds]})
            items[-1]['has_red_flag'] = any(s.get('flag') == 'red' for rd in rds for s in rd.get('sources') or [] if isinstance(s, dict))
        if not items: return None
        have = {r['osis'] for r in self.s.q('select osis from verse where osis in (%s)' % ','.join('?' * len(verses)), *verses)} if verses else set()
        return {'items': items, 'facts': facts, 'verses': [v for v in verses if v in have][:10], 'rule': RULE}   # deuterocanonical refs are not in the Bible db: shown as text only
    def check_answer(self, text, items):
        """-> (ok, problems). ok = the answer says the point is disputed, names >= 2 of the traditions given, and mentions a textual variant when the data says so"""
        probs, low = [], text.lower()
        if not DISPUTE.search(text): probs.append('does not say the point is disputed')
        for it in items[:1]:                                  # the main item decides
            keys = list(dict.fromkeys(tradition_keys(r['tradition']) for r in it['readings']))
            named = [k for k in keys if k and k in low]
            if len(named) < 2: probs.append('names fewer than two of the readings (%s)' % ', '.join(keys[:5]))
            if it['textual_variant'] and not VARIANT.search(text): probs.append('does not flag the textual variant')
        return (not probs), probs
    @staticmethod
    def flags_for(items):
        # BE-30: every red/yellow flagged source on the contested readings given to the model
        out = []
        for it in items or []:
            for rd in it.get('readings') or []:
                for s in rd.get('sources') or []:
                    if isinstance(s, dict) and s.get('flag') in ('red', 'yellow'):
                        out.append({'id': it['id'], 'label': it['label'], 'tradition': rd['tradition'], 'citation': s['citation'], 'flag': s['flag'],
                                    'reason': s.get('flag_reason') or '', 'evidence': re.sub(r'^\s*:\s*', '', s.get('flag_evidence') or '')})
        out.sort(key=lambda f: f['flag'] != 'red')
        return out
    @staticmethod
    def flag_lines(flags):
        # attribution lines added by the app under an answer that used a flagged reading
        if not flags: return ''
        L = []
        for f in flags:
            if f['flag'] == 'red':
                wrong = 'wrong' in (f.get('reason') or '')
                L.append('- ⚑ Red flag: %s — %s (%s): %s. Do not treat this source as verified.%s' % ('Wrong attribution' if wrong else 'Source could not be verified',
                         f['label'], f['tradition'], f['citation'], (' ' + f['evidence']) if f.get('evidence') else ''))
            else:
                L.append('- ⚑ Yellow flag: Partly supported — %s (%s): %s%s' % (f['label'], f['tradition'], f['citation'], ('. ' + f['reason']) if f.get('reason') else ''))
        return '\n\n**Source flags on the contested readings used here** (from the accuracy reviewer source check, 2026-12-13; added by the app):\n' + '\n'.join(L)
    def appendix(self, items, problems):
        it = items[0]; lines = ['**Interpretations differ on this point** (added by the app from its stored, attributed readings; not written by the model, and not established fact):', (it['summary'] or '').strip()]
        for r in it['readings'][:4]:
            kr = [x for x in r['key_refs'] if re.match(r'^[1-3A-Za-z]+\.\d+\.\d+', x)][:2]
            lines.append('- **%s:** %s%s' % (r['tradition'], r['position'], (' (' + ', '.join(lab(x.split('-')[0]) for x in kr) + ')') if kr else ''))
        if it['textual_variant']: lines.append('Textual note: manuscripts and editions differ at this point; see the verses listed.')
        fl = self.flag_lines([f for f in self.flags_for([it])])
        if fl: lines.append(fl.strip())                                   # BE-30: flags stay visible in the appended readings too
        return '\n\n' + '\n'.join(l for l in lines if l)

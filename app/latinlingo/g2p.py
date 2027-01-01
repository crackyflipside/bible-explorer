"""
g2p.py
======
Restored Classical Latin deterministic Grapheme-to-Phoneme (IPA) frontend and
prosodic duration guardrails for Kokoro-82M and Paradee-8M Classical Latin TTS.

Rules follow Allen's *Vox Latina*:
  - Long vowels preserved with IPA length mark ('ː'): ā->aː, ē->eː, ī->iː, ō->oː, ū->uː, ȳ->yː
  - Diphthongs: ae->ai, oe->oi, au->au, eu->eu (Greek stems / interjections), cui/huic->ui
  - Consonants: c->k, g->ɡ (U+0261), v->w, qu->kw, ngu+V->ŋɡw, x->ks, z->dz, rh->r
  - Nasal assimilation: gn->ŋn, n before velars (c, k, g, q)->ŋ
  - Consonantal i: initial i+V->j, intervocalic i->j
  - Greek aspirates mapped cleanly to single acoustic targets: ch->k, ph->f, th->t
  - Geminates affect syllable weight prior to collapsing into crisp singletons
"""

from __future__ import annotations

import re
import sys

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

_SHORT_VOWEL_CHARS = set("aeiouy")
_LONG_TO_BASE = {
    "ā": "a", "ē": "e", "ī": "i", "ō": "o", "ū": "u", "ȳ": "y",
    "Ā": "a", "Ē": "e", "Ī": "i", "Ō": "o", "Ū": "u", "Ȳ": "y",
}
_EU_DIPHTHONG_ROOTS = (
    "europ", "eurōp", "euru", "euboe", "euph", "eug", "eun", "eut", "euseb",
    "seu", "neu", "heu", "neut", "orph", "thes", "odys", "prometh", "euand",
)
_MUTA_CHARS = set("pbtdkɡf")
_LIQUIDA_CHARS = set("rl")
_ALLOWED_PUNCT = set(";:,.!?")


def _normalize_latin_token(text: str) -> str:
    """Normalizes ligatures, diaereses, and breves for Latin IPA parsing."""
    repls = {
        "æ": "ae", "Æ": "Ae", "œ": "oe", "Œ": "Oe",
        "ë": "e", "ï": "i", "ü": "u", "ä": "a", "ö": "o",
        "Ë": "E", "Ï": "I", "Ü": "U", "Ä": "A", "Ö": "O",
        "ă": "a", "ĕ": "e", "ĭ": "i", "ŏ": "o", "ŭ": "u",
        "Ă": "A", "Ĕ": "E", "Ĭ": "I", "Ŏ": "O", "Ŭ": "U",
    }
    for k, v in repls.items():
        if k in text:
            text = text.replace(k, v)
    return text


def _is_lat_vowel(ch: str) -> bool:
    return ch.lower() in ("a", "e", "i", "o", "u", "y", "ā", "ē", "ī", "ō", "ū", "ȳ")


def word_to_ipa_v2_macron(word: str, include_stress: bool = False) -> str:
    """
    Converts a single Classical Latin word into Kokoro/Paradee-compatible IPA
    with explicit macron vowel length ('ː', token_id=158).

    By default (`include_stress=False`), suprasegmental stress marks ('ˈ') are omitted
    so duration predictors with `clamp(min=1)` do not vocalize phantom onset glides.
    """
    word_norm = _normalize_latin_token(word)
    if word_norm.lower().strip() in ("prp.", "prp"):
        word_norm = "praepositiō"

    m_start = re.match(r"^([^a-zA-ZāēīōūȳĀĒĪŌŪȲ]*)", word_norm)
    m_end = re.search(r"([^a-zA-ZāēīōūȳĀĒĪŌŪȲ]*)$", word_norm)
    prefix = m_start.group(1) if m_start else ""
    suffix = m_end.group(1) if m_end else ""
    core = word_norm[len(prefix) : len(word_norm) - len(suffix)]
    prefix = "".join(c for c in prefix if c in _ALLOWED_PUNCT)
    suffix = "".join(c for c in suffix if c in _ALLOWED_PUNCT)
    if not core:
        return prefix + suffix

    core_norm = core.replace("J", "I").replace("j", "i")
    chars = list(core_norm)
    n = len(chars)
    lower_core = core_norm.lower()
    allow_eu_diph = any(lower_core.startswith(r) or r in lower_core for r in _EU_DIPHTHONG_ROOTS)

    units = []
    i = 0
    while i < n:
        c_raw = chars[i]
        c = c_raw.lower()
        is_long_v = c in _LONG_TO_BASE
        base_c = _LONG_TO_BASE.get(c, c)

        # 'qu' -> kw
        if base_c == "q" and i + 1 < n and chars[i + 1].lower() in ("u", "ū"):
            units.append(("kw", "C", False))
            i += 2
            continue

        # 'gu' after 'n' before vowel -> ŋ + ɡw
        if (
            base_c == "g"
            and len(units) > 0
            and units[-1][0] in ("ŋ", "n")
            and i + 1 < n
            and chars[i + 1].lower() == "u"
            and i + 2 < n
            and _is_lat_vowel(chars[i + 2])
        ):
            if units[-1][0] == "n":
                units[-1] = ("ŋ", "C", False)
            units.append(("ɡw", "C", False))
            i += 2
            continue

        # Greek aspirates + rh -> r
        if base_c in ("c", "p", "t", "r") and i + 1 < n and chars[i + 1].lower() == "h":
            mapped = {"c": "k", "p": "f", "t": "t", "r": "r"}[base_c]
            units.append((mapped, "C", False))
            i += 2
            continue

        if base_c == "h":
            units.append(("h", "C", False))
            i += 1
            continue

        if i == 0 and c == "i" and i + 1 < n and _is_lat_vowel(chars[i + 1]):
            units.append(("j", "C", False))
            i += 1
            continue

        if (
            c == "i"
            and i > 0
            and i + 1 < n
            and _is_lat_vowel(chars[i - 1])
            and _is_lat_vowel(chars[i + 1])
            and not (i >= 2 and chars[i - 2].lower() == "q" and chars[i - 1].lower() == "u")
            and lower_core not in ("diēs", "dies", "diēī", "diei", "piī", "pii", "pia", "pium", "pius")
        ):
            units.append(("j", "C", True))
            i += 1
            continue

        if i + 1 < n:
            c2 = chars[i + 1].lower()
            pair = c + c2
            if pair in ("ae", "oe", "au"):
                diph_map = {"ae": "ai", "oe": "oi", "au": "au"}
                units.append((diph_map[pair], "V", True))
                i += 2
                continue
            if pair == "eu" and (allow_eu_diph or lower_core in ("eu", "euge")):
                units.append(("eu", "V", True))
                i += 2
                continue
            if pair == "ui" and lower_core in ("cui", "huic"):
                units.append(("ui", "V", True))
                i += 2
                continue

        if base_c == "g" and i + 1 < n and chars[i + 1].lower() == "n":
            units.append(("ŋ", "C", False))
            units.append(("n", "C", False))
            i += 2
            continue

        if base_c == "n" and i + 1 < n and chars[i + 1].lower() in ("c", "k", "g", "q"):
            units.append(("ŋ", "C", False))
            i += 1
            continue

        if base_c in _SHORT_VOWEL_CHARS:
            ipa_v = f"{base_c}ː" if is_long_v else base_c
            units.append((ipa_v, "V", is_long_v))
            i += 1
            continue

        if base_c == "x":
            units.append(("k", "C", False))
            units.append(("s", "C", False))
        elif base_c == "z":
            units.append(("d", "C", False))
            units.append(("z", "C", False))
        elif base_c == "c":
            units.append(("k", "C", False))
        elif base_c == "g":
            units.append(("ɡ", "C", False))
        elif base_c == "v":
            units.append(("w", "C", False))
        elif base_c in "bdfklmnprst":
            units.append((base_c, "C", False))
        i += 1

    nuclei = [idx for idx, u in enumerate(units) if u[1] == "V"]
    num_syl = len(nuclei)

    stressed_syl = -1
    if num_syl == 2:
        stressed_syl = 0
    elif num_syl >= 3:
        penult_idx = nuclei[-2]
        ult_idx = nuclei[-1]
        penult_long = units[penult_idx][2]
        inter_cons = [units[k] for k in range(penult_idx + 1, ult_idx) if units[k][0] != "h"]
        if penult_long:
            stressed_syl = num_syl - 2
        elif len(inter_cons) == 0:
            stressed_syl = num_syl - 3
        elif len(inter_cons) == 1:
            stressed_syl = (num_syl - 2) if inter_cons[0][2] else (num_syl - 3)
        elif len(inter_cons) == 2:
            c1, c2 = inter_cons[0][0], inter_cons[1][0]
            stressed_syl = (num_syl - 3) if (c1 in _MUTA_CHARS and c2 in _LIQUIDA_CHARS) else (num_syl - 2)
        else:
            stressed_syl = num_syl - 2

    stress_unit_idx = -1
    if stressed_syl == 0:
        stress_unit_idx = 0
    elif stressed_syl > 0:
        prev_v_idx = nuclei[stressed_syl - 1]
        curr_v_idx = nuclei[stressed_syl]
        inter_idxs = list(range(prev_v_idx + 1, curr_v_idx))
        if not inter_idxs:
            stress_unit_idx = curr_v_idx
        elif len(inter_idxs) == 1:
            stress_unit_idx = inter_idxs[0]
        else:
            c_last = units[inter_idxs[-1]][0]
            c_prev = units[inter_idxs[-2]][0]
            if c_prev in _MUTA_CHARS and c_last in _LIQUIDA_CHARS and c_prev != c_last:
                stress_unit_idx = inter_idxs[-2]
            else:
                stress_unit_idx = inter_idxs[-1]

    out_parts = []
    idx = 0
    while idx < len(units):
        tok, kind, _heavy = units[idx]
        if include_stress and idx == stress_unit_idx:
            out_parts.append("ˈ")
        if kind == "C" and idx + 1 < len(units) and units[idx + 1][1] == "C" and units[idx + 1][0] == tok and tok not in ("kw", "ɡw"):
            if include_stress and idx + 1 == stress_unit_idx and (not out_parts or out_parts[-1] != "ˈ"):
                out_parts.append("ˈ")
            out_parts.append(tok)
            j = idx + 1
            while j < len(units) and units[j][1] == "C" and units[j][0] == tok:
                j += 1
            idx = j
            continue
        out_parts.append(tok)
        idx += 1

    return prefix + "".join(out_parts) + suffix


def apply_latin_duration_caps(pred_dur, ipa: str, dur_mod=None, raw_dur=None) -> None:
    """
    Applies Classical Latin duration guardrails in-place to predicted acoustic frame counts:
      1. Preserves long macron duration contrast ([V + 'ː'] >= 6 frames when `raw_dur` supplied).
      2. Caps single voiced stops (`b, d, ɡ`) <= 3 frames (75ms) to prevent epenthetic glitches.
      3. Bounds utterance-final release frames to prevent trailing breath / paragogic vowels.
    """
    T = int(pred_dur.shape[0])
    if T < 3 or len(ipa) + 2 != T:
        return

    if raw_dur is not None:
        bos_fr = max(12, int(round(float(raw_dur[0].item()))))
        eos_fr = max(12, int(round(float(raw_dur[-1].item()))))
        pred_dur[0] = bos_fr
        pred_dur[-1] = eos_fr
        if dur_mod is not None:
            dur_mod[0] = max(12.0, float(raw_dur[0].item()))
            dur_mod[-1] = max(12.0, float(raw_dur[-1].item()))

    for t_i in range(1, T - 1):
        ch = ipa[t_i - 1]
        if ch == "ː" and raw_dur is not None and t_i > 1:
            v_frames = max(3, int(round(float(raw_dur[t_i - 1].item()))))
            c_frames = max(2, int(round(float(raw_dur[t_i].item()))))
            if v_frames + c_frames < 6:
                c_frames = max(2, 6 - v_frames)
            pred_dur[t_i - 1] = v_frames
            pred_dur[t_i] = c_frames
            if dur_mod is not None:
                dur_mod[t_i - 1] = float(v_frames)
                dur_mod[t_i] = float(c_frames)
        elif ch == " ":
            sp = max(2, int(pred_dur[t_i].item()))
            pred_dur[t_i] = sp
            if dur_mod is not None:
                dur_mod[t_i] = float(sp)
        elif ch in ("b", "d", "ɡ"):
            capped = min(int(pred_dur[t_i].item()), 3)
            pred_dur[t_i] = capped
            if dur_mod is not None:
                dur_mod[t_i] = min(float(dur_mod[t_i].item()), 3.0)

    last_ch = ipa[-1]
    if last_ch in ("t", "d", "p", "b", "k", "ɡ"):
        cap = 3
    elif last_ch in ("m", "n"):
        cap = 5
    elif last_ch == "ː" and T >= 5:
        v_cap = min(int(pred_dur[-3].item()), 5)
        c_cap = min(int(pred_dur[-2].item()), 4)
        pred_dur[-3] = v_cap
        pred_dur[-2] = c_cap
        if dur_mod is not None:
            dur_mod[-3] = min(float(dur_mod[-3].item()), 5.0)
            dur_mod[-2] = min(float(dur_mod[-2].item()), 4.0)
        return
    elif last_ch in ("a", "e", "i", "o", "u", "y"):
        cap = 5
    else:
        return

    pred_dur[-2] = min(int(pred_dur[-2].item()), cap)
    if dur_mod is not None:
        dur_mod[-2] = min(float(dur_mod[-2].item()), float(cap))


def latin_to_ipa_v2_macron(text: str, strip_trailing_punct: bool = False, include_stress: bool = False) -> str:
    """
    Converts Classical Latin text into IPA with explicit vowel length ('ː').
    """
    if not text:
        return ""
    cleaned = text.replace("‘", "'").replace("’", "'").replace("`", "'").replace("“", '"').replace("”", '"')
    cleaned = cleaned.replace("'", "").replace("‐", " ").replace("‑", " ").replace("–", " ").replace("—", " ").replace("-", " ")
    if strip_trailing_punct:
        cleaned = cleaned.strip().rstrip(".!? ")
    tokens = cleaned.split()
    converted = [word_to_ipa_v2_macron(w, include_stress=include_stress) for w in tokens if w]
    return " ".join(tok for tok in converted if tok)

"""
long_form.py
============
Hierarchical clause-chunked Classical Latin TTS synthesis for Kokoro-82M FT v3
Paradee-8M FT v3 (INT8 ONNX) path only.
Copied from Tlousky/classical-latin-tts (MIT, Copyright (c) 2026 Tlousky); Kokoro/PyTorch code removed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

import numpy as np

from .g2p import latin_to_ipa_v2_macron

SAMPLE_RATE = 24000
MAX_CHUNK_IPA_CHARS = 135  # Well below Kokoro's 510-token ref_s ceiling and ~520-frame window
MIN_TRIM_SAMPLES = int(0.12 * SAMPLE_RATE)

# Public-domain classical Latin speech excerpt (Marcus Tullius Cicero, 63 BC)
CICERO_IN_CATILINAM_I = """Quō usque tandem abūtēre, Catilīna, patientiā nostrā? Quam diū etiam furor iste tuus nōs ēlūdet? Quem ad fīnem sēsē effrēnāta iactābit audācia?

Nihilne tē nocturnum praesidium Palātī, nihil urbis vigiliae, nihil timor populī, nihil concursus bonōrum omnium, nihil hic mūnītissimus habendī senātūs locus, nihil hōrum ōra vultūsque mōvērunt? Patēre tua cōnsilia nōn sentīs, cōnstrictam iam hōrum omnium scientiā tenērī coniūrātiōnem tuam nōn vidēs? Quid proximā, quid superiōre nocte ēgerīs, ubi fuerīs, quōs convocāverīs, quid cōnsilī cēperīs, quem nostrum ignōrāre arbitrāris?

Ō tempora, Ō mōrēs! Senātus haec intellegit. Cōnsul videt; hic tamen vīvit. Vīvit? Immō vērō etiam in senātum venit, fit pūblicī cōnsilī particeps, notat et dēsignat oculīs ad caedem ūnum quemque nostrum. Nōs autem fortēs virī satis facere reī pūblicae vidēmur, sī istīus furōrem ac tēla vītēmus."""

PAUSE_BY_DELIM = {
    "paragraph": 0.72,
    "?": 0.48,
    "!": 0.48,
    ".": 0.44,
    ";": 0.30,
    ":": 0.30,
    "—": 0.28,
    ",": 0.18,
    "split": 0.10,
}


@dataclass
class SpeechChunk:
    index: int
    latin_text: str
    ipa_text: str
    pause_after_s: float
    boundary_type: str
    token_count: int


def _clean_segment(text: str) -> str:
    t = text.strip().strip("'\"“”‘’()[]")
    t = t.replace("‘", "'").replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", t).strip()


def _split_oversize_chunk(chunk_text: str, terminal_delim: str, max_ipa: int) -> List[Tuple[str, str]]:
    """Splits a long sentence on minor punctuation or whitespace if IPA length exceeds `max_ipa`."""
    ipa = latin_to_ipa_v2_macron(chunk_text, strip_trailing_punct=True)
    if len(ipa) <= max_ipa:
        return [(chunk_text, terminal_delim)]

    parts = re.split(r"([,;:\—])", chunk_text)
    if len(parts) > 1:
        sub_segs: List[Tuple[str, str]] = []
        buf = ""
        last_delim = terminal_delim
        for i in range(0, len(parts), 2):
            piece = parts[i].strip()
            pdelim = parts[i + 1] if i + 1 < len(parts) else terminal_delim
            if not piece:
                continue
            candidate = f"{buf}, {piece}".strip(", ") if buf else piece
            if len(latin_to_ipa_v2_macron(candidate, strip_trailing_punct=True)) <= max_ipa:
                buf = candidate
                last_delim = pdelim
            else:
                if buf:
                    sub_segs.append((buf, last_delim))
                if len(latin_to_ipa_v2_macron(piece, strip_trailing_punct=True)) > max_ipa:
                    sub_segs.extend(_split_oversize_chunk(piece, pdelim, max_ipa))
                    buf = ""
                else:
                    buf = piece
                    last_delim = pdelim
        if buf:
            sub_segs.append((buf, terminal_delim))
        if sub_segs:
            return sub_segs

    words = chunk_text.split()
    out: List[Tuple[str, str]] = []
    cur: List[str] = []
    for w in words:
        cand = " ".join(cur + [w])
        if cur and len(latin_to_ipa_v2_macron(cand, strip_trailing_punct=True)) > max_ipa:
            out.append((" ".join(cur), "split"))
            cur = [w]
        else:
            cur.append(w)
    if cur:
        out.append((" ".join(cur), terminal_delim))
    return out


def chunk_classical_latin(text: str, use_pauses: bool = True, max_ipa_chars: int = MAX_CHUNK_IPA_CHARS) -> List[SpeechChunk]:
    """
    Hierarchically splits Latin text on paragraphs -> terminal punctuation -> rhetorical stops
    -> commas while keeping each synthesized clause safely inside the acoustic context window.
    """
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", text.strip()) if p.strip()]
    chunks: List[SpeechChunk] = []

    for p_idx, para in enumerate(paragraphs):
        raw_parts = re.split(r"([.?!;:\—]+(?:\s+|$)|,\s+)", para.replace("\n", " "))
        para_segs: List[Tuple[str, str]] = []
        for i in range(0, len(raw_parts), 2):
            seg = _clean_segment(raw_parts[i])
            delim_raw = raw_parts[i + 1].strip() if i + 1 < len(raw_parts) else ""
            if not seg:
                continue
            delim = delim_raw[-1] if delim_raw else ""
            seg_for_ipa = f"{seg}?" if delim == "?" else (f"{seg}!" if delim == "!" else seg)
            if use_pauses or len(latin_to_ipa_v2_macron(seg_for_ipa, strip_trailing_punct=True)) > max_ipa_chars:
                para_segs.extend(_split_oversize_chunk(seg_for_ipa, delim or "split", max_ipa_chars))
            else:
                para_segs.append((seg_for_ipa, delim))

        for s_idx, (seg_txt, delim) in enumerate(para_segs):
            is_last_in_para = s_idx == len(para_segs) - 1
            is_last_overall = (p_idx == len(paragraphs) - 1) and is_last_in_para
            ipa = latin_to_ipa_v2_macron(seg_txt, strip_trailing_punct=True)
            if not ipa:
                continue
            if is_last_overall:
                btype = "end"
                pause_s = 0.0
            elif is_last_in_para:
                btype = "paragraph"
                pause_s = PAUSE_BY_DELIM["paragraph"] if use_pauses else 0.35
            else:
                btype = delim if delim in PAUSE_BY_DELIM else "split"
                pause_s = PAUSE_BY_DELIM.get(btype, 0.15) if use_pauses else 0.08
            chunks.append(
                SpeechChunk(
                    index=len(chunks) + 1,
                    latin_text=seg_txt,
                    ipa_text=ipa,
                    pause_after_s=pause_s,
                    boundary_type=btype,
                    token_count=len(ipa),
                )
            )
    return chunks


def trim_trailing_silence(audio: np.ndarray, threshold: float = 0.006, sr: int = SAMPLE_RATE) -> np.ndarray:
    non_silent = np.where(np.abs(audio) > threshold)[0]
    if len(non_silent) > 0:
        last_idx = min(len(audio), int(non_silent[-1]) + int(0.035 * sr))
        trimmed = audio[:last_idx].copy()
        fade_len = min(len(trimmed), int(0.020 * sr))
        if fade_len > 0:
            trimmed[-fade_len:] *= np.linspace(1.0, 0.0, fade_len, dtype=np.float32)
        return trimmed
    return audio


def slice_bos_and_trim(wav: np.ndarray, bos_frames: int, eos_frames: int = 0) -> np.ndarray:
    if eos_frames > 0:
        speech_end = max(MIN_TRIM_SAMPLES, len(wav) - int(eos_frames) * 600)
        eos_fade = int(0.020 * SAMPLE_RATE)
        f0_s = max(0, speech_end - eos_fade // 2)
        f1_s = min(len(wav), f0_s + eos_fade)
        if f1_s > f0_s:
            wav = wav[:f1_s].copy()
            wav[f0_s:f1_s] *= np.linspace(1.0, 0.0, f1_s - f0_s, dtype=np.float32)
    start_sample = max(0, (int(bos_frames) - 1) * 600)
    if start_sample < len(wav) - int(0.12 * SAMPLE_RATE):
        wav = wav[start_sample:].copy()
    fade_len = min(len(wav) // 6, int(0.006 * SAMPLE_RATE))
    if fade_len > 0:
        wav[:fade_len] *= np.linspace(0.0, 1.0, fade_len, dtype=np.float32)
    return trim_trailing_silence(wav, threshold=0.006, sr=SAMPLE_RATE)


def synth_paradee_chunk(ort_session, vocab: dict, ipa: str, speed: float = 0.75) -> np.ndarray:
    tids = [vocab[c] for c in ipa if c in vocab]
    if not tids:
        return np.zeros(0, dtype=np.float32)
    ids_np = np.array([[0, *tids, 0]], dtype=np.int64)
    wav = ort_session.run(
        None,
        {
            "input_ids": ids_np,
            "speed": np.array([float(speed)], dtype=np.float32),
            "voice": np.array([0], dtype=np.int64),
        },
    )[0].squeeze().astype(np.float32)
    fade_in = min(len(wav) // 8, int(0.006 * SAMPLE_RATE))
    if fade_in > 0:
        wav[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
    return trim_trailing_silence(wav, threshold=0.006, sr=SAMPLE_RATE)


def synthesize_long_latin(
    text: str,
    synth_chunk_fn: Callable[[str, float], np.ndarray],
    speed: float = 0.75,
    use_pauses: bool = True,
    progress_cb: Optional[Callable[[int, int, SpeechChunk], None]] = None,
) -> Tuple[np.ndarray, List[SpeechChunk]]:
    """
    Synthesizes Classical Latin prose clause-by-clause with RMS loudness normalization
    and calibrated rhetorical pause stitching.
    """
    chunks = chunk_classical_latin(text, use_pauses=use_pauses)
    if not chunks:
        return np.zeros(int(0.4 * SAMPLE_RATE), dtype=np.float32), []

    parts: List[np.ndarray] = []
    target_rms = 0.12
    for idx, ch in enumerate(chunks):
        if progress_cb:
            progress_cb(idx, len(chunks), ch)
        wav = synth_chunk_fn(ch.ipa_text, speed)
        if len(wav) == 0:
            continue
        active = wav[np.abs(wav) > 0.015]
        if len(active) > 120:
            rms = float(np.sqrt(np.mean(active ** 2)))
            if rms > 0.01:
                gain = np.clip(target_rms / rms, 0.75, 1.45)
                wav = wav * float(gain)
        parts.append(wav)
        if ch.pause_after_s > 0:
            parts.append(np.zeros(int(ch.pause_after_s * SAMPLE_RATE), dtype=np.float32))

    if not parts:
        return np.zeros(int(0.4 * SAMPLE_RATE), dtype=np.float32), chunks
    full = np.concatenate(parts).astype(np.float32)
    peak = float(np.max(np.abs(full)))
    if peak > 0.90:
        full *= 0.90 / peak
    return full, chunks

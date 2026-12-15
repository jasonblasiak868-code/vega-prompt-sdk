"""Discard waste: pleasantries, hedges, filler words, duplicate sentences. Never touches code fences or quoted text."""
import re

from vega_prompt.decompose import TASK_VERBS

_PHRASES = [
    (r"\bi hope (?:this|you)[^.!?]*[.!?]\s*", "", "pleasantry"),
    (r"\b(?:thank(?:s| you)(?: so much| very much| in advance| a lot)?)\b[.!]?", "", "pleasantry"),
    (r"\bif you don'?t mind,?\s*", "", "hedge"),
    (r"\bit would be (?:great|nice|helpful|wonderful) if you (?:could|can|would)\s*", "", "hedge"),
    (r"\bi was wondering if you (?:could|can|would)\s*", "", "hedge"),
    (r"\b(?:i (?:would like|'d like|need|want)) you to\s*", "", "hedge"),
    (r"\b(?:can|could|would|will) you(?: possibly| please| kindly)?\s+(?=(?:" + "|".join(TASK_VERBS) + r")\b)", "", "hedge"),
    (r"\bas an ai(?: language model)?,?\s*", "", "self-reference"),
    (r"\bin order to\b", "to", "verbose"),
    (r"\b(?:please|kindly)\b,?\s*", "", "pleasantry"),
    (r"\b(?:just|basically|actually|really|simply|literally)\b\s*", "", "filler-word"),
    (r"^(?:hi|hello|hey)(?: there)?[,!.]?\s*", "", "greeting"),
]
_PHRASES = [(re.compile(p, re.I), r, why) for p, r, why in _PHRASES]
_PROTECT = re.compile(r"```.*?```|\"[^\"\n]+\"|`[^`\n]+`|'[^'\n]{12,}'", re.S)


def _norm(s):
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def _tidy(s):
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = re.sub(r"([,;:])\s*([,.;:!?])", r"\2", s)
    s = re.sub(r"[ \t]{2,}", " ", s).strip(" ,;")
    return s[:1].upper() + s[1:] if s else s


def clean_sentence(sentence):
    """Return (cleaned, removals). Protected spans are masked so quotes and code survive byte for byte."""
    masks = []

    def hide(m):
        masks.append(m.group(0))
        return "\x00%d\x00" % (len(masks) - 1)

    work = _PROTECT.sub(hide, sentence)
    removals = []
    for rx, repl, why in _PHRASES:
        def sub(m, repl=repl, why=why):
            if m.group(0).strip():
                removals.append((why, m.group(0).strip()))
            return repl
        work = rx.sub(sub, work)
    work = _tidy(work)
    for i, original in enumerate(masks):
        work = work.replace("\x00%d\x00" % i, original)
    return work, removals


def discard_waste(segments):
    """Clean every non-data segment, drop pure filler and duplicate sentences. Returns (segments, removals)."""
    from vega_prompt.decompose import Segment

    out, removals, seen = [], [], set()
    for seg in segments:
        if seg.kind == "data":
            out.append(seg)
            continue
        if seg.kind == "filler":
            removals.append(("filler-sentence", seg.text))
            continue
        text, rem = clean_sentence(seg.text)
        removals.extend(rem)
        if not text:
            continue
        key = _norm(text)
        if key and key in seen:
            removals.append(("duplicate", seg.text))
            continue
        seen.add(key)
        out.append(Segment(seg.kind, text, seg.idx))
    return out, removals

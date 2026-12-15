"""Find ambiguity before any output exists, and turn it into the fewest questions that would settle it."""
import re
from dataclasses import dataclass

from vega_prompt.decompose import TASK_VERBS

COMMON_ACRONYMS = set("""
AI API URL HTTP HTTPS JSON YAML XML CSV SQL HTML CSS JS TS PDF CPU GPU RAM USB OS UI UX CLI SDK IDE USA UK EU US UN
ID OK FAQ AWS GCP SSH TLS SSL DNS IP TCP UDP REST CRUD ETL LLM NLP ML GPT RAG PR CI CD QA SEO CEO CTO CFO ROI KPI B2B B2C ZIP ISO ASCII UTF PNG JPG GIF MP3 MP4 SVG TCP UDP VPN LAN WAN
""".split())

_VAGUE_QUALITY = r"better|good|nice|great|best|improved|proper|properly|appropriate|decent|optimal|cool|awesome|perfect|faster|slower|cleaner|simpler|easier|smarter|engaging|compelling|polished"
_VAGUE_QTY = r"some|a few|several|many|a bit|a lot|short|brief|long|lengthy|quick|quickly|soon|big|small|large"
_DEICTIC = r"it|this|that(?=\s*[.,?!]|$)|these|those|them|the above|the following|the attached|the code|the file|the document|the text|the article|the thing"
_CONFLICTS = [
    (r"\b(short|brief|concise|one sentence|tl;?dr)\b", r"\b(detailed|comprehensive|in-depth|thorough|exhaustive)\b", "short", "detailed"),
    (r"\b(formal|professional)\b", r"\b(casual|slang|informal)\b", "formal", "casual"),
    (r"\b(json|yaml|csv) only\b|\bonly (json|yaml|csv)\b", r"\b(explain|explanation|reasoning|walk me through)\b", "machine-readable only", "explanation"),
    (r"\b(simple|simply|briefly|brief|short|concise)\b", r"\b(every|all|full|complete)\b[^.]{0,20}\b(detail|details|technical|information)\b", "simple", "every detail"),
    (r"\bone sentence\b", r"\b\d{3,}-?\s?word\b", "one sentence", "a long word count"),
]
_GENERIC = r"something|anything|stuff|things|whatever|somehow"
_PRIOR = r"what i (?:asked|said|mentioned|told you)|as discussed|we (?:talked|spoke|discussed)|earlier|yesterday|last time|as before|like before"
_MODIFIED_NEXT = {"", "and", "to", "for", "on", "with", "so", "then", "but", "over"}
_CONTENT_STOP = set("a an the and or of to in on for with is are was were be this that it as at by from your you i we me my our please make write give about into "
                    "have has had not but if then than what which who how why when where do does did can could would should up out some any".split())
_VERB_RX = "|".join(TASK_VERBS)


@dataclass
class Finding:
    kind: str
    weight: float
    question: str
    span: str = ""


def _words(text):
    return len(re.findall(r"\w+", text))


def analyze(segments, lexicon=None, has_attachment=False):
    """Return (score 0..1, findings). Score is the noisy-OR of finding weights.
    has_attachment: the caller sends a file or pasted material outside the prompt text, so 'the attached X' resolves."""
    findings = []
    text = " ".join(s.text for s in segments)
    tasks = [s for s in segments if s.kind == "task"]
    has_quote = bool(re.search(r"['\"][^'\"]{8,}['\"]|https?://|\w+\([^)]*\)|\w+\.\w{1,4}\b", text)) or bool(re.search(r":\s*\S+(?:\s+\S+){3,}", text))
    has_data = has_attachment or has_quote or any(s.kind == "data" for s in segments)
    has_digit = bool(re.search(r"\d", text))
    context_words = sum(_words(s.text) for s in segments if s.kind == "context")
    nwords = _words(text)
    short_unanchored = nwords < 14 and not has_data and not has_digit

    if not tasks and "?" not in text:
        findings.append(Finding("no_task", 0.8, "What do you want done with this? Say the action in one sentence (for example: summarize, fix, compare)."))

    if not tasks and short_unanchored:
        d = re.search(r"\b(" + _DEICTIC + r")\b", text, re.I)
        if d:
            findings.append(Finding("vague_reference", 0.7, "What does '%s' refer to? Paste it or describe it." % d.group(1), d.group(1)))

    pr = re.search(r"\b(" + _PRIOR + r")\b", text, re.I)
    if pr and not has_data:
        findings.append(Finding("prior_context", 0.8, "I cannot see '%s'. Restate what you asked for." % pr.group(1), pr.group(1)))

    g = re.search(r"\b(" + _GENERIC + r")\b", text, re.I)
    if g and short_unanchored:
        findings.append(Finding("generic_object", 0.6, "What specifically do you mean by '%s'?" % g.group(1), g.group(1)))

    if short_unanchored and tasks:
        body = re.sub(r"\b(" + _VERB_RX + r")\b", " ", text, flags=re.I)
        content = [w for w in re.findall(r"[A-Za-z][A-Za-z\-]+", body) if w.lower() not in _CONTENT_STOP]
        if len(content) <= 1:
            findings.append(Finding("thin_task", 0.65, "Say more about what you want: what is the subject, who is it for, and what should it contain?"))
        for m in re.finditer(r"\bthe ([a-z][a-z\-]+)\b\s*([.,?!;]|\w*)", text):
            nxt = m.group(2).lower()
            if nxt in _MODIFIED_NEXT or nxt in "...,?!;":
                findings.append(Finding("dangling_definite", 0.5, "Which '%s' do you mean? Paste it or describe it." % m.group(1), m.group(1)))
                break
        poss = re.search(r"\b(my|our) ([a-z][a-z\-]+)", text, re.I)
        if poss:
            findings.append(Finding("possessive_reference", 0.55, "I cannot see %s %s. Paste it or describe it." % (poss.group(1), poss.group(2)), poss.group(0)))

    for t in tasks:
        tl = t.text.lower()
        m = re.match(r"^(?:please[, ]+)?(?:" + _VERB_RX + r")(?: up)? (it|this|that|them)(?: (better|faster|nicer|good|work|cleaner))?\W*$", tl)
        if m:
            findings.append(Finding("underspecified_object", 0.8, "What exactly is '%s'? Paste it or name it, and say what should change." % m.group(1), m.group(0)))
            continue
        d = re.search(r"\b(" + _DEICTIC + r")\b", tl)
        if d and not has_data and context_words < 8 and _words(text) < 30:
            findings.append(Finding("vague_reference", 0.7, "What does '%s' refer to? Paste it or describe it." % d.group(1), d.group(1)))
            break

    q = re.search(r"\b(" + _VAGUE_QUALITY + r")\b", text, re.I)
    if q and not re.search(r"\d", text) and not re.search(r"\b(so that|because|by|for example|e\.g\.)\b", text, re.I):
        findings.append(Finding("vague_quality", 0.45, "What would '%s' mean here? Name one thing that should measurably differ." % q.group(1), q.group(1)))

    for seg in segments:
        if seg.kind in ("task", "format", "constraint"):
            v = re.search(r"\b(" + _VAGUE_QTY + r")\b", seg.text, re.I)
            if v and not re.search(r"\d", seg.text):
                findings.append(Finding("vague_quantity", 0.3, "How much is '%s'? Give a number (words, items, minutes)." % v.group(1), v.group(1)))
                break

    for a, b, na, nb in _CONFLICTS:
        if re.search(a, text, re.I) and re.search(b, text, re.I):
            findings.append(Finding("conflict", 0.85, "You asked for both %s and %s. Which one wins?" % (na, nb), na + "/" + nb))
    lo = re.search(r"\bat least (\d+) words\b", text, re.I)
    hi = re.search(r"\b(?:under|at most|no more than|fewer than|less than) (\d+) words\b", text, re.I)
    if lo and hi and int(lo.group(1)) > int(hi.group(1)):
        findings.append(Finding("conflict", 0.9, "Length limits clash: at least %s but at most %s words. Which is right?" % (lo.group(1), hi.group(1))))

    nverbs = 0
    for t in tasks:
        nverbs += 1 + len(re.findall(r"(?:,|;|\band\b|\bthen\b|\balso\b)\s+(?:" + _VERB_RX + r")\b", t.text, re.I))
    if nverbs > 3:
        findings.append(Finding("multi_ask", 0.35, "That is %d separate requests. Should I do them in one deliverable, or which comes first?" % nverbs))

    defined = set(re.findall(r"\b([A-Z]{2,6})\b\)|\(([A-Z]{2,6})\)", text))
    defined = {x for pair in defined for x in pair if x}
    for acr in dict.fromkeys(re.findall(r"\b[A-Z]{2,6}\b", text)):
        if acr in COMMON_ACRONYMS or acr in defined:
            continue
        if lexicon is not None and lexicon.canonical(acr):
            continue
        findings.append(Finding("undefined_acronym", 0.5 if nwords < 12 else 0.3, "What does %s stand for here?" % acr, acr))
        break

    if re.search(r"\b(explain|teach|describe|summari[sz]e)\b", text, re.I) and not re.search(r"\b(for|to) (a|an|my|the|beginners?|experts?|kids?|students?|executives?)\b|\baudience\b|\d", text, re.I):
        findings.append(Finding("missing_audience", 0.2, "Who is this for? (beginner, expert, executive)"))

    p = 1.0
    for f in findings:
        p *= 1 - f.weight
    return round(1 - p, 4), findings


def pick_questions(findings, limit=3):
    ranked = sorted(findings, key=lambda f: -f.weight)
    return [("Q%d" % (i + 1), f.question) for i, f in enumerate(ranked[:limit])]

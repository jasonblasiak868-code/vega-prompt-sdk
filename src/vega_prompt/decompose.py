"""Split a prompt into typed segments: role, constraint, format, example, context, task, filler, data."""
import re
from dataclasses import dataclass

TASK_VERBS = (
    "write explain summarize summarise list create build make generate fix debug translate compare analyze analyse "
    "review draft describe convert refactor implement design give show tell find calculate compute rewrite improve "
    "optimize optimise plan suggest recommend classify extract outline help add remove update check test solve answer "
    "provide produce teach propose evaluate rank sort"
).split()
_VERB = "|".join(TASK_VERBS)
_LEAD = r"^(?:(?:and|also|then|so|now|ok|okay)[, ]+)?(?:please[, ]+)?(?:(?:can|could|would|will) you(?: possibly| please| kindly)?[, ]+)?(?:i (?:need|want|would like|'d like) you to[, ]+)?"

RE_FENCE = re.compile(r"```.*?```", re.S)
RE_BOUNDARY = re.compile(r"([.!?])\s+")
_ABBR = {"e.g", "i.e", "etc", "vs", "approx", "no", "fig"}
RULE_VERBS = "use keep cite flag limit prefer avoid stay stick mention reference follow maintain".split()
RE_ROLE = re.compile(r"^(you are|you're|act as|pretend to be|behave as|take the role of|as an? [a-z][a-z \-]{2,40},)\b", re.I)
RE_FILLER = re.compile(r"^(hi|hello|hey|good (morning|afternoon|evening)|thanks?|thank you|i hope[^.!?]*|hope you[^.!?]*)\b[\w ,!.']{0,40}[.!]?$", re.I)
RE_FORMAT = re.compile(
    r"(\b(respond|reply|answer|output|return|format|present|use)\b.{0,40}\b(as|in|with|using)\b.{0,30}\b(json|yaml|markdown|table|bullets?|list|csv|xml|code block|paragraphs?|sentences?|words)\b"
    r"|^format\s*:|\bno more than \d+ (words|sentences|bullets|lines)\b|\b(json|yaml|csv) only\b)", re.I)
RE_CONSTRAINT = re.compile(
    r"\b(must not|must|never|do not|don't|only|at most|at least|no more than|avoid|without|always|ensure|make sure|should not|shouldn't|cannot|can't|could not|couldn't)\b"
    r"|^(?:" + "|".join(RULE_VERBS) + r")\b", re.I)
RE_EXAMPLE = re.compile(r"^(for example|e\.g\.|example\s*:|examples?\b|such as)", re.I)
RE_TASK = re.compile(_LEAD + r"(?:" + _VERB + r")\b", re.I)
RE_TASK_ANY = re.compile(r"\b(can|could|would|will) you\b|\bi (need|want|would like|'d like)\b|\bhelp me\b", re.I)


@dataclass
class Segment:
    kind: str
    text: str
    idx: int = 0


def split_sentences(line):
    """Split on . ! ? followed by an uppercase letter, digit, quote or bullet; also before a lowercase word when the previous word is long (not an abbreviation)."""
    out, start = [], 0
    for m in RE_BOUNDARY.finditer(line):
        nxt = line[m.end():m.end() + 1]
        prev = re.search(r"([A-Za-z.]+)[.!?]$", line[start:m.end()].rstrip())
        word = prev.group(1).lower().rstrip(".") if prev else ""
        if nxt and (nxt.isupper() or nxt.isdigit() or nxt in "\"'(-*•" or (nxt.islower() and len(word) >= 4 and word not in _ABBR)):
            out.append(line[start:m.end()].strip())
            start = m.end()
    out.append(line[start:].strip())
    return [x for x in out if x]


def classify(sentence):
    s = sentence.strip().lstrip("-*• ").strip()
    if RE_ROLE.match(s):
        return "role"
    if RE_FILLER.match(s):
        return "filler"
    if RE_EXAMPLE.match(s):
        return "example"
    if RE_TASK.match(s) or RE_TASK_ANY.search(s):
        return "task"
    if RE_FORMAT.search(s):
        return "format"
    if RE_CONSTRAINT.search(s):
        return "constraint"
    return "context"


def decompose(prompt):
    segs, pos = [], 0
    pieces = []
    for m in RE_FENCE.finditer(prompt):
        pieces.append(("text", prompt[pos:m.start()]))
        pieces.append(("data", m.group(0)))
        pos = m.end()
    pieces.append(("text", prompt[pos:]))
    for kind, chunk in pieces:
        if kind == "data":
            segs.append(Segment("data", chunk.strip()))
            continue
        for line in chunk.split("\n"):
            line = line.strip()
            if not line:
                continue
            for sent in split_sentences(line):
                segs.append(Segment(classify(sent), sent))
    for i, s in enumerate(segs):
        s.idx = i
    return segs

"""The whole pre-output pass: decompose, discard waste, find ambiguity, ask, consult the lexicon, rebuild, log."""
import hashlib
from dataclasses import dataclass, field

from vega_prompt import tokens
from vega_prompt.ambiguity import analyze, pick_questions
from vega_prompt.decompose import Segment, decompose
from vega_prompt.events import EventLog
from vega_prompt.rebuild import rebuild
from vega_prompt.waste import discard_waste


@dataclass
class Result:
    status: str                      # "ready" | "needs_clarification"
    final: str | None
    original: str
    tokens_before: int
    tokens_after: int
    ambiguity: float
    questions: list = field(default_factory=list)
    removals: list = field(default_factory=list)
    gravity: dict | None = None
    prefix_hash: str = ""
    prefix_tokens: int = 0
    run_id: str = ""

    def to_dict(self):
        return self.__dict__.copy()


class Engine:
    def __init__(self, lexicon=None, ambiguity_threshold=0.5, max_questions=3, log=None, canonical_order=True, inject_glossary=False):
        """inject_glossary: add short canonical term labels from the lexicon to the prompt. Off by default: nothing from the
        knowledge graph reaches the outgoing prompt unless the owner turns it on. The lexicon still scores and logs gravity."""
        self.inject_glossary = inject_glossary
        self.lexicon, self.threshold, self.max_q = lexicon, ambiguity_threshold, max_questions
        self.log = log if log is not None else EventLog()
        self.canonical_order = canonical_order

    def process(self, prompt, answers=None, ask=None, attachments=False):
        """answers: {"Q1": "text"}; ask: callable(question)->str for interactive use. Neither given and ambiguous -> needs_clarification.
        attachments: True when a file or pasted material travels with the prompt, so 'the attached ...' is not a dangling reference."""
        run = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]
        before = tokens.count(prompt)
        segs = decompose(prompt)
        self.log.emit(run, "decompose", {"kinds": [s.kind for s in segs]}, 1.0)

        cleaned, removals = discard_waste(segs)
        after_waste = tokens.count(" ".join(s.text for s in cleaned))
        self.log.emit(run, "discard_waste", {"removed": len(removals), "reasons": sorted({r[0] for r in removals})},
                      1 - after_waste / before if before else 0.0)

        score, findings = analyze(cleaned, self.lexicon, attachments)
        self.log.emit(run, "ambiguity", {"findings": [f.kind for f in findings]}, score)
        questions = pick_questions(findings, self.max_q)

        gravity = None
        glossary = []
        if self.lexicon is not None:
            text = " ".join(s.text for s in cleaned)
            gravity = self.lexicon.gravity(text)
            self.log.emit(run, "gravity", gravity, 1 - gravity.get("novelty", 1.0))
            if self.inject_glossary and hasattr(self.lexicon, "canonical_terms"):
                glossary = self.lexicon.canonical_terms(text)

        if score >= self.threshold and questions and not answers:
            if ask is not None:
                answers = {qid: ask(q) for qid, q in questions}
            else:
                self.log.emit(run, "clarify", {"asked": [q for _, q in questions]}, score)
                return Result("needs_clarification", None, prompt, before, after_waste, score, questions, removals, gravity, run_id=run)

        extra = []
        if answers:
            qmap = dict(questions)
            extra = ["Clarified: %s -> %s" % (qmap.get(k, k), v) for k, v in answers.items() if str(v).strip()]
            self.log.emit(run, "clarify", {"answered": len(extra)}, 1.0)
        if glossary:
            extra.append("Known terms: " + "; ".join(glossary))

        built = rebuild(cleaned, self.canonical_order, extra)
        after = built.total_tokens
        self.log.emit(run, "rebuild", {"prefix_hash": built.prefix_hash, "prefix_tokens": built.prefix_tokens, "total_tokens": after},
                      built.prefix_tokens / after if after else 0.0)
        return Result("ready", built.text, prompt, before, after, score, questions, removals, gravity, built.prefix_hash, built.prefix_tokens, run)

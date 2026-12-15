"""Rebuild a prompt so the stable part comes first and is byte-identical across rewordings: that is what prefix caches reward."""
import hashlib
import re
from dataclasses import dataclass

from vega_prompt import tokens

_BULLET = re.compile(r"^[\-\*•]\s*")


def _key(s):
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def _uniq(items, canonical):
    seen, out = set(), []
    for it in items:
        k = _key(it)
        if k and k not in seen:
            seen.add(k)
            out.append(_BULLET.sub("", it.strip()).rstrip(".!?;: ") + ".")
    return sorted(out, key=_key) if canonical else out


@dataclass
class Rebuilt:
    text: str
    prefix: str
    tail: str
    prefix_hash: str
    prefix_tokens: int
    total_tokens: int


def rebuild(segments, canonical_order=True, extra_context=None):
    by = {}
    for s in segments:
        by.setdefault(s.kind, []).append(s.text)
    prefix_parts = []
    if by.get("role"):
        prefix_parts.append("Role: " + " ".join(x[:1].upper() + x[1:] for x in _uniq(by["role"], canonical_order)))
    if by.get("constraint"):
        prefix_parts.append("Rules:\n" + "\n".join("- " + x for x in _uniq(by["constraint"], canonical_order)))
    if by.get("format"):
        prefix_parts.append("Format:\n" + "\n".join("- " + x for x in _uniq(by["format"], canonical_order)))
    if by.get("example"):
        prefix_parts.append("Examples:\n" + "\n".join("- " + x.strip() for x in by["example"]))
    tail_parts = []
    ctx = list(by.get("context", [])) + list(extra_context or [])
    if ctx:
        tail_parts.append("Context: " + " ".join(ctx))
    if by.get("data"):
        tail_parts.append("Data:\n" + "\n".join(by["data"]))
    if by.get("task"):
        tail_parts.append("Task: " + " ".join(by["task"]))
    prefix = "\n\n".join(prefix_parts)
    tail = "\n\n".join(tail_parts)
    text = (prefix + "\n\n" + tail) if prefix else tail
    return Rebuilt(text, prefix, tail, hashlib.sha256(prefix.encode("utf-8")).hexdigest()[:16],
                   tokens.count(prefix) if prefix else 0, tokens.count(text))


class PrefixCacheSim:
    """Provider-style prefix cache: a request hits on the longest token prefix shared with any earlier request, in whole blocks."""

    def __init__(self, block=64):
        self.block = block
        self.seen = []
        self.hit_tokens = 0
        self.total_tokens = 0

    def request(self, text):
        seq = tokens.encode(text)
        best = 0
        for prev in self.seen:
            n = 0
            for a, b in zip(seq, prev):
                if a != b:
                    break
                n += 1
            best = max(best, n)
        hit = (best // self.block) * self.block
        self.hit_tokens += hit
        self.total_tokens += len(seq)
        self.seen.append(seq)
        return hit

    @property
    def hit_rate(self):
        return self.hit_tokens / self.total_tokens if self.total_tokens else 0.0

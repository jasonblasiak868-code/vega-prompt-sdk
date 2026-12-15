"""Token counting. Uses tiktoken (cl100k_base) when present, else a regex approximation."""
import re

_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)
_enc = None
NAME = "regex-approx"
try:  # optional dependency
    import tiktoken

    _enc = tiktoken.get_encoding("cl100k_base")
    NAME = "tiktoken:cl100k_base"
except Exception:  # offline without cached BPE file, or not installed
    _enc = None


def encode(text):
    """Token sequence used both for counting and for prefix comparison."""
    if _enc is not None:
        return _enc.encode(text, disallowed_special=())
    return _RE.findall(text)


def count(text):
    return len(encode(text))

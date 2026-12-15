"""Where the right language comes from. DictLexicon is a plain JSON map; DkgLexicon reads the DKG SQLite store read-only."""
import json
import pathlib
import re
import sqlite3
from dataclasses import dataclass

STOP = set("the a an and or of to in on for with is are was were be this that it as at by from your you i we can could would should "
           "please make write give about into have has had not but if then than what which who how why when where do does did".split())


@dataclass
class Hit:
    node_id: str
    kind: str
    label: str
    snippet: str = ""


def _terms(text, limit=12):
    seen = []
    for w in re.findall(r"[A-Za-z][A-Za-z0-9_\-]{3,}", text):
        lw = w.lower()
        if lw not in STOP and lw not in seen:
            seen.append(lw)
    return seen[:limit]


class DictLexicon:
    """alias -> canonical term. Deterministic, no dependencies."""

    def __init__(self, mapping=None, path=None):
        self.map = {k.lower(): v for k, v in (mapping or {}).items()}
        if path:
            self.map.update({k.lower(): v for k, v in json.loads(pathlib.Path(path).read_text(encoding="utf-8")).items()})

    def canonical(self, term):
        return self.map.get(term.lower())

    def search(self, text, limit=8):
        return [Hit("dict:" + k, "term", v) for k, v in self.map.items() if re.search(r"\b" + re.escape(k) + r"\b", text, re.I)][:limit]

    def gravity(self, text):
        hits = self.search(text, 50)
        terms = _terms(text)
        return {"source": "dict", "hits": len(hits), "terms": len(terms), "novelty": round(1 - min(1, len(hits) / max(1, len(terms))), 3), "kinds": {"term": len(hits)}}


class DkgLexicon:
    """Read-only view of dkg.db. Direct file read: it does NOT pass through the DKG MCP gate."""

    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.db = sqlite3.connect("file:" + self.path.as_posix() + "?mode=ro", uri=True)

    def close(self):
        self.db.close()

    def canonical(self, term):
        r = self.db.execute("select label from nodes where lower(label)=? and kind in ('concept','mechanism') limit 1", (term.lower(),)).fetchone()
        return r[0] if r else None

    def search(self, text, limit=8):
        terms = _terms(text)
        hits = []
        if terms:
            q = " OR ".join('"%s"' % t for t in terms)
            try:
                for nid, label, snip in self.db.execute(
                        "select nid,label,snippet(capsule_fts,2,'','',' ... ',14) from capsule_fts where capsule_fts match ? order by rank limit ?", (q, limit)):
                    hits.append(Hit(nid, "capsule", label, snip))
            except sqlite3.OperationalError:
                pass
        return hits

    def canonical_terms(self, text, limit=3):
        """Short concept/mechanism labels only (never capsule bodies): safe to show to a model if the owner opts in."""
        out = []
        for t in _terms(text):
            r = self.db.execute("select label from nodes where kind in ('concept','mechanism') and lower(label) like ? and length(label) <= 60 limit 1", (t + "%",)).fetchone()
            if r and r[0] not in out:
                out.append(r[0])
            if len(out) >= limit:
                break
        return out

    def gravity(self, text):
        """Which part of the graph does the prompt lean on, and how much of it is unknown to the graph?"""
        terms = _terms(text)
        kinds, matched = {}, 0
        for t in terms:
            rows = self.db.execute("select kind, count(*) from nodes where lower(label) like ? group by kind", ("%" + t + "%",)).fetchall()
            if rows:
                matched += 1
                for k, n in rows:
                    kinds[k] = kinds.get(k, 0) + n
        top = sorted(kinds.items(), key=lambda kv: -kv[1])[:3]
        return {"source": "dkg", "terms": len(terms), "matched_terms": matched, "novelty": round(1 - matched / max(1, len(terms)), 3),
                "kinds": dict(top), "leans_toward": top[0][0] if top else "unknown (new to the graph)"}

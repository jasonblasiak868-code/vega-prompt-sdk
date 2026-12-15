"""Every pipeline step becomes a scored, hash-chained event. Export is plain JSONL nodes and edges: ingesting it into a graph is the caller's decision."""
import hashlib
import json
import pathlib
import time


class EventLog:
    def __init__(self, path=None):
        self.events = []
        self.path = pathlib.Path(path) if path else None
        if self.path and self.path.exists():
            self.events = [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]

    @staticmethod
    def _hash(body):
        return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()

    def emit(self, run_id, stage, data, score):
        prev = self.events[-1]["hash"] if self.events else "0" * 64
        body = {"seq": len(self.events), "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "run": run_id,
                "stage": stage, "data": data, "score": round(float(score), 4), "status": "PROCESSED=SCORED", "prev": prev}
        body["hash"] = self._hash({k: v for k, v in body.items() if k != "hash"})
        self.events.append(body)
        if self.path:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(body, ensure_ascii=False) + "\n")
        return body

    def verify(self):
        prev = "0" * 64
        for i, e in enumerate(self.events):
            if e["prev"] != prev or e["seq"] != i or e["hash"] != self._hash({k: v for k, v in e.items() if k != "hash"}):
                return False, i
            prev = e["hash"]
        return True, len(self.events)

    def to_graph(self):
        nodes, edges, last = [], [], {}
        for e in self.events:
            nid = "ev:%s" % e["hash"][:16]
            nodes.append({"id": nid, "kind": "prompt_event", "label": "%s %s" % (e["run"], e["stage"]), "score": e["score"], "props": e["data"]})
            if e["run"] in last:
                edges.append({"src": last[e["run"]], "dst": nid, "rel": "NEXT"})
            else:
                rid = "run:%s" % e["run"]
                nodes.append({"id": rid, "kind": "prompt_run", "label": e["run"]})
                edges.append({"src": rid, "dst": nid, "rel": "STARTS_WITH"})
            last[e["run"]] = nid
        return {"nodes": nodes, "edges": edges}

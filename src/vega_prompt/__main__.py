import argparse
import json
import sys

from vega_prompt import DkgLexicon, Engine, EventLog

ap = argparse.ArgumentParser(prog="vega_prompt", description="Clean, clarify and cache-shape a prompt before any model sees it.")
ap.add_argument("prompt", nargs="?", help="prompt text (or stdin)")
ap.add_argument("--dkg", help="path to dkg.db (read-only lexicon)")
ap.add_argument("--log", help="JSONL event log path")
ap.add_argument("--glossary", action="store_true", help="add short canonical term labels from the DKG to the prompt (off by default)")
ap.add_argument("--json", action="store_true")
ap.add_argument("--no-ask", action="store_true", help="print questions instead of prompting")
a = ap.parse_args()
text = a.prompt if a.prompt is not None else sys.stdin.read()
eng = Engine(lexicon=DkgLexicon(a.dkg) if a.dkg else None, log=EventLog(a.log), inject_glossary=a.glossary)
res = eng.process(text, ask=None if a.no_ask or not sys.stdin.isatty() else lambda q: input("? %s\n> " % q))
if a.json:
    print(json.dumps(res.to_dict(), indent=1, ensure_ascii=False))
elif res.status == "needs_clarification":
    print("NEEDS CLARIFICATION (ambiguity %.2f)" % res.ambiguity)
    for qid, q in res.questions:
        print(" %s  %s" % (qid, q))
else:
    print(res.final)
    print("\n[tokens %d -> %d | ambiguity %.2f | prefix %d tokens | removed %d]" % (res.tokens_before, res.tokens_after, res.ambiguity, res.prefix_tokens, len(res.removals)))

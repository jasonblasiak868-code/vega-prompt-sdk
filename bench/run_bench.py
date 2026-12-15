"""Run: PYTHONPATH=src python bench/run_bench.py --tag first_run
Scores vega-prompt-sdk against baselines it can be compared with offline. Competitors needing a paid API or a model download are listed as NOT RUN."""
import argparse
import json
import pathlib
import re
import statistics
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from dataset import AMBIGUOUS, AMBIGUOUS_3, AMBIGUOUS_HOLDOUT, CLEAR, CLEAR_3, CLEAR_HOLDOUT, cache_stream, compression_set  # noqa: E402

from vega_prompt import Engine, PrefixCacheSim, tokens  # noqa: E402
from vega_prompt.decompose import decompose  # noqa: E402
from vega_prompt.rebuild import rebuild  # noqa: E402
from vega_prompt.waste import discard_waste  # noqa: E402

STOP = set("a an the and or but if then of to in on at by for with from as is are was were be been being am do does did have has had i you he she it we they me my your our their this that these those please just really basically actually can could would will shall should may might not no nor only so than too very s t don".split())


def naive(text):
    """What a quick 'strip stopwords' compressor does (list includes negations, as common stopword lists do)."""
    return " ".join(w for w in re.findall(r"\S+", text) if re.sub(r"\W", "", w).lower() not in STOP)


def noop(text):
    return text


def vega_clean(text):
    segs, _ = discard_waste(decompose(text))
    return " ".join(s.text for s in segs)


def vega_full(text):
    segs, _ = discard_waste(decompose(text))
    return rebuild(segs).text


def vega_nocanon(text):
    segs, _ = discard_waste(decompose(text))
    return rebuild(segs, canonical_order=False).text


_LL = None


def make_lingua(rate):
    """LLMLingua-2 (Microsoft), token-classification compressor. Needs the .venv-lingua environment and the downloaded model."""
    global _LL
    if _LL is None:
        from llmlingua import PromptCompressor
        _LL = PromptCompressor(model_name="microsoft/llmlingua-2-bert-base-multilingual-cased-meetingbank", use_llmlingua2=True, device_map="cpu")

    def fn(text):
        return _LL.compress_prompt_llmlingua2(text, rate=rate, force_tokens=["\n", ".", "?"], chunk_end_tokens=[".", "\n"])["compressed_prompt"]
    return fn


def compression(methods):
    data = compression_set()
    rows = {}
    for name, fn in methods.items():
        saved, kept, t0 = [], [], time.perf_counter()
        for d in data:
            out = fn(d["text"])
            b, a = tokens.count(d["text"]), tokens.count(out)
            saved.append(1 - a / b)
            kept.append(sum(k.lower() in out.lower() for k in d["must_keep"]) / len(d["must_keep"]))
        rows[name] = {"token_reduction_pct": round(100 * statistics.mean(saved), 1), "must_keep_retained_pct": round(100 * statistics.mean(kept), 1),
                      "ms_per_prompt": round(1000 * (time.perf_counter() - t0) / len(data), 2)}
    return rows


def cache(methods, block=32):
    stream = cache_stream()
    rows = {}
    for name, fn in methods.items():
        sim = PrefixCacheSim(block=block)
        for r in stream:
            sim.request(fn(r))
        rows[name] = {"cache_hit_rate_pct": round(100 * sim.hit_rate, 1), "tokens_billed_fresh": sim.total_tokens - sim.hit_tokens}
    return rows


def prf(preds, labels):
    tp = sum(p and l for p, l in zip(preds, labels))
    fp = sum(p and not l for p, l in zip(preds, labels))
    fn = sum((not p) and l for p, l in zip(preds, labels))
    tn = sum((not p) and (not l) for p, l in zip(preds, labels))
    P = tp / (tp + fp) if tp + fp else 0.0
    R = tp / (tp + fn) if tp + fn else 0.0
    F = 2 * P * R / (P + R) if P + R else 0.0
    return {"precision": round(P, 2), "recall": round(R, 2), "f1": round(F, 2), "accuracy": round((tp + tn) / len(labels), 2), "false_alarms": fp, "misses": fn}


def ambiguity(amb, clear):
    prompts = amb + clear
    labels = [True] * len(amb) + [False] * len(clear)
    eng = Engine()
    scored = []
    for p in prompts:
        r = eng.process(p)
        scored.append(r.status == "needs_clarification")
    short = [len(re.findall(r"\w+", p)) < 8 for p in prompts]
    deictic = [bool(re.search(r"\b(it|this|that|them|these|those)\b", p, re.I)) for p in prompts]
    out = {
        "vega-prompt-sdk": prf(scored, labels),
        "baseline: never ask": prf([False] * len(labels), labels),
        "baseline: always ask": prf([True] * len(labels), labels),
        "baseline: ask if under 8 words": prf(short, labels),
        "baseline: ask if has it/this/that": prf(deictic, labels),
    }
    detail = {"missed": [p for p, s, l in zip(prompts, scored, labels) if l and not s],
              "false_alarms": [p for p, s, l in zip(prompts, scored, labels) if s and not l]}
    return out, detail


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="run")
    ap.add_argument("--lingua", action="store_true", help="also score LLMLingua-2 (run with .venv-lingua)")
    a = ap.parse_args()
    comp_methods = {"no-op": noop, "naive stopword strip": naive, "vega-prompt-sdk (waste only)": vega_clean, "vega-prompt-sdk (full rebuild)": vega_full}
    cache_methods = {"no-op": noop, "naive stopword strip": naive, "vega-prompt-sdk (rebuild, no canonical order)": vega_nocanon, "vega-prompt-sdk (full rebuild)": vega_full}
    if a.lingua:
        for r in (0.7, 0.5):
            comp_methods["LLMLingua-2 (rate %.1f)" % r] = cache_methods["LLMLingua-2 (rate %.1f)" % r] = make_lingua(r)
    amb, detail = ambiguity(AMBIGUOUS, CLEAR)
    amb_h, detail_h = ambiguity(AMBIGUOUS_HOLDOUT, CLEAR_HOLDOUT)
    amb_3, detail_3 = ambiguity(AMBIGUOUS_3, CLEAR_3)
    res = {"tag": a.tag, "token_counter": tokens.NAME, "compression": compression(comp_methods), "cache": cache(cache_methods), "ambiguity_dev": amb, "ambiguity_dev_detail": detail, "ambiguity_holdout": amb_h, "ambiguity_holdout_detail": detail_h, "ambiguity_set3_unbiased": amb_3, "ambiguity_set3_detail": detail_3,
           "not_run": {"DSPy, Anthropic prompt improver, OpenAI prompt optimizer, PromptPerfect": "need a paid model API or account: not scored"}}
    pathlib.Path(__file__).with_name("results_%s.json" % a.tag).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False))

# vega-prompt-sdk

Fix a prompt **before any model sees it**: discard waste, find ambiguity, ask only the questions that matter, reshape it so the stable part comes first (so prefix caches hit), and write every step to a scored, hash-chained event log.

Status: 0.1.0, local and private, not published. Pure Python standard library (tiktoken optional). 13 tests passing.

```bash
pip install -e .
python -m vega_prompt --no-ask "Could you please summarize the Q3 memo for the CFO in 3 bullets? Thanks! Never mention layoffs."
python -m vega_prompt --no-ask "Make it better."        # -> asks up to 3 questions instead of guessing
```

```python
from vega_prompt import Engine
r = Engine().process("Make it better.")                  # r.status == "needs_clarification", r.questions
r = Engine().process("Make it better.", answers={"Q1": "the README intro"})   # r.status == "ready", r.final
```

## What each stage does

| Stage | Does | Scored by |
|---|---|---|
| decompose | splits into role / rules / format / examples / context / data / task | segment kinds |
| discard waste | drops pleasantries, hedges, duplicates; never touches code fences or quoted text | fraction of tokens removed |
| ambiguity | rule-based findings (dangling reference, thin task, conflicts, unknown acronym ...) -> at most 3 questions | noisy-OR score, asks at >= 0.5 |
| lexicon | optional read-only DKG lookup: how much of the prompt the graph already knows, and what it leans on | novelty 0..1 |
| rebuild | stable parts (role, rules, format) first in canonical order, prompt-specific parts last | prefix share of tokens |
| event log | every stage: `PROCESSED=SCORED`, sha256-chained, exportable as graph nodes and edges | per stage |

Nothing from the knowledge graph reaches the outgoing prompt unless you pass `inject_glossary=True`. The DKG lexicon opens `dkg.db` read-only **directly**, so it bypasses the DKG MCP gate.

## Results (reproduce: `PYTHONPATH=src python bench/run_bench.py --tag mine`)

Offline, no model calls. Token counter: tiktoken cl100k_base.

**Compression** (30 generated verbose prompts with filler and repeats; "must keep" = the facts, audience, format and the word "never")

| Method | Tokens saved | Must-keep facts retained |
|---|---|---|
| no-op | 0.0% | 100% |
| naive stopword strip | 25.3% | 92.8% |
| **vega-prompt-sdk, waste only** | **30.2%** | **100%** |
| vega-prompt-sdk, full rebuild | 7.3% | 100% |
| LLMLingua-2, rate 0.7 (Microsoft) | 31.2% | 84.4% |
| LLMLingua-2, rate 0.5 | 49.7% | 66.1% |

At about the same saving (30.2% vs 31.2%) this keeps all the facts and LLMLingua-2 loses roughly one in six; at rate 0.5 it saves more but loses a third. Speed on this CPU: 0.17 ms per prompt here, about 600 ms for LLMLingua-2. Fairness note: LLMLingua-2 is built for long documents and was run on short prompts it was not designed for, so it is at a disadvantage; this repo's rules are tuned for short chat-style prompts and would do worse on long documents. The naive stripper deletes negations ("not", "no"); the rebuilt form adds structure labels, which is why it saves less.

**Prefix-cache hits** (48 requests: 8 templates x 6 rewordings, block size 32 tokens, simulated provider cache)

| Method | Cache hit rate | Tokens billed fresh |
|---|---|---|
| no-op | 0.0% | 3,464 |
| naive stopword strip | 0.0% | 2,898 |
| rebuild without canonical ordering | 5.0% | 3,670 |
| **vega-prompt-sdk, full rebuild** | **46.4%** | **2,070** |
| LLMLingua-2, rate 0.7 | 0.0% | 2,513 |
| LLMLingua-2, rate 0.5 | 0.0% | 1,764 |

LLMLingua-2 rate 0.5 bills fewer fresh tokens (1,764) than this repo (2,070), but only by dropping a third of the facts (table above). It has no cache logic: its output differs per request, so nothing is reusable.

Caveat that matters: the rewordings vary exactly what the rebuild normalises (rule order, punctuation, bullets, filler). The canonical ordering is what does the work (5.0% without it). Real traffic will gain less. Canonical ordering also re-sorts rules, which can change emphasis for a model that weights earlier rules more.

**Ambiguity detection** (should-ask vs should-not-ask; hand-written prompts, 20-24 per class)

| Set | vega-prompt-sdk F1 | "ask if under 8 words" F1 |
|---|---|---|
| dev (rules were tuned on this) | 0.98 | 0.80 |
| hold-out (rules designed while I could see it, so no longer clean) | 0.95 | 0.88 |
| **set 3 (written after the fixes, run once)** | **0.87** | **0.92** |

Before the fixes the hold-out F1 was 0.50 against the same 0.88 baseline (`bench/results_before_fix.json`). **On the only unbiased set, a one-line word-count rule is as good or better.** My ambiguous prompts skew short, which flatters that rule; a set with long ambiguous prompts would favour this one. That set does not exist yet.

## Not scored

| Competitor | Why not |
|---|---|
| DSPy, Anthropic prompt improver, OpenAI prompt optimizer, PromptPerfect | need a paid model API or an account; they also optimise with an LLM, so they measure something different |

LLMLingua-2 was run (isolated `.venv-lingua`, model `microsoft/llmlingua-2-bert-base-multilingual-cased-meetingbank`, 713 MB). No claim is made that this beats the unscored ones.

## Limits

- Cannot steer a hosted model while it generates; it works before the request is sent.
- Ambiguity is heuristic, English-only, and short-prompt oriented. Known misses: contradictions expressed without keywords, long multi-step requests that never use the listed verbs.
- Sentence classification is rule-based; an unusual rule sentence can land in the volatile tail and lower cache hits.
- DKG glossary labels are noisy (code symbols appear), which is why it is off by default.
- Licensing: see LICENSE (Vega SDK Strict Source-Available Licence, V2).

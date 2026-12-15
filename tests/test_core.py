import json
import pathlib
import sqlite3

import pytest

from vega_prompt import DictLexicon, DkgLexicon, Engine, EventLog, PrefixCacheSim
from vega_prompt.ambiguity import analyze
from vega_prompt.decompose import decompose
from vega_prompt.rebuild import rebuild
from vega_prompt.waste import clean_sentence, discard_waste

@pytest.fixture()
def dkg_db(tmp_path):
    """Minimal dkg-format store built in the test's own tmp directory (no external paths)."""
    db = sqlite3.connect(tmp_path / "dkg.db")
    db.execute("create table nodes (nid text primary key, kind text, label text)")
    db.executemany("insert into nodes values (?,?,?)",
                   [("n1", "concept", "hash chain commitment ledger capsule"),
                    ("n2", "mechanism", "capsule head")])
    db.commit()
    db.close()
    return tmp_path / "dkg.db"


def kinds(p):
    return [s.kind for s in decompose(p)]


def test_decompose_kinds():
    k = kinds("You are a tax expert. Never invent figures. Respond in JSON. Summarize the memo below.")
    assert k == ["role", "constraint", "format", "task"]


def test_code_fence_is_data_and_untouched():
    p = "Please fix this:\n```py\nprint('just  really')\n```"
    segs, rem = discard_waste(decompose(p))
    assert [s.kind for s in segs][-1] == "data"
    assert "print('just  really')" in segs[-1].text


def test_quotes_survive_cleaning():
    out, rem = clean_sentence('Could you please write a poem that says "just really nice" please?')
    assert '"just really nice"' in out and "please" not in out.lower().replace('"just really nice"', "")


def test_waste_removes_pleasantries_and_duplicates():
    p = "Hello! Thanks in advance. Could you please summarize the report. Summarize the report."
    segs, rem = discard_waste(decompose(p))
    assert len(segs) == 1 and segs[0].text.lower().startswith("summarize")
    assert {"greeting", "filler-sentence", "duplicate"} & {r[0] for r in rem}


def test_ambiguity_flags_vague_and_clears_specific():
    s1, f1 = analyze(decompose("Fix it."))
    s2, f2 = analyze(decompose("Summarize the attached 2-page memo for the CFO in 3 bullet points."), has_attachment=True)
    s3, f3 = analyze(decompose("Summarize the attached 2-page memo for the CFO in 3 bullet points."))
    assert s1 >= 0.5 and "underspecified_object" in {f.kind for f in f1}
    assert s2 < 0.5
    assert "vague_reference" in {f.kind for f in f3}   # nothing attached: the reference dangles


def test_conflict_detected():
    s, f = analyze(decompose("Write a short but comprehensive guide."))
    assert "conflict" in {x.kind for x in f}


def test_lexicon_resolves_acronym():
    s, f = analyze(decompose("Explain how PEAK works to a new engineer."), DictLexicon({"PEAK": "post-execution capture"}))
    assert "undefined_acronym" not in {x.kind for x in f}
    s, f = analyze(decompose("Explain how PEAK works to a new engineer."))
    assert "undefined_acronym" in {x.kind for x in f}


def test_rebuild_prefix_identical_across_rewordings():
    a = "Never invent figures. Respond in JSON. You are a tax expert. Summarize memo A."
    b = "You are a tax expert. Respond in JSON. Never invent figures! Summarize memo B."
    ra = rebuild(discard_waste(decompose(a))[0]).prefix_hash
    rb = rebuild(discard_waste(decompose(b))[0]).prefix_hash
    assert ra == rb


def test_prefix_cache_sim_hits_on_shared_prefix():
    sim = PrefixCacheSim(block=4)
    sim.request("a b c d e f g h i")
    assert sim.request("a b c d e f g h X") >= 4


def test_event_chain_detects_tamper():
    log = EventLog()
    log.emit("r", "a", {}, 1)
    log.emit("r", "b", {}, 0.5)
    assert log.verify()[0]
    log.events[0]["score"] = 0.0
    assert not log.verify()[0]


def test_pipeline_asks_then_proceeds():
    eng = Engine()
    r = eng.process("Make it better.")
    assert r.status == "needs_clarification" and r.final is None and r.questions
    r2 = eng.process("Make it better.", answers={"Q1": "the README intro"})
    assert r2.status == "ready" and "README intro" in r2.final


def test_pipeline_ready_on_clear_prompt_and_logs_scored_events():
    eng = Engine()
    r = eng.process("Thanks! Could you please summarize the Q3 sales memo for the CFO in 3 bullet points?")
    assert r.status == "ready" and r.tokens_after <= r.tokens_before + 12
    assert eng.log.verify()[0] and all(e["status"] == "PROCESSED=SCORED" for e in eng.log.events)
    g = eng.log.to_graph()
    assert g["nodes"] and g["edges"]


def test_dkg_lexicon_reads_store_read_only(dkg_db):
    lex = DkgLexicon(dkg_db)
    g = lex.gravity("hash chain commitment ledger capsule")
    assert g["terms"] > 0 and g["source"] == "dkg"
    with pytest.raises(Exception):
        lex.db.execute("create table x(a)")
    lex.close()

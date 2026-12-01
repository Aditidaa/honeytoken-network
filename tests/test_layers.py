"""v2 tests: layers, table-free copies, layer-subset scan, layer-adaptive mutation."""
import random
from pathlib import Path

import pytest

from htn import matcher
from htn.fingerprint import slot_options, symbol
from htn.layers import MorphGenerator, OrderGenerator
from htn.service import Service
from htn.textutil import HT_RE, split_sentences
from htn.variants import default_generator

DATA = Path(__file__).resolve().parent.parent / "data"
DOC = (DATA / "sample_business_plan.txt").read_text() + "\n\n" + (DATA / "sample_risk_report.txt").read_text()
KEY = b"layer-test-key-0123456789abcdef0123"


def cands(gen, text):
    return [(text[c.start:c.end], c.options) for sp in split_sentences(text) for c in gen.candidates(text, sp)]


@pytest.fixture()
def svc():
    s = Service(":memory:", key=KEY, generator=default_generator())
    s.add_document("doc", DOC)
    for i in range(12):
        s.add_recipient(f"R{i}")
    s.distribute(1)
    return s


def test_morph_guards():
    t = "Yes, we are. We are ready. We have a plan. We've also chosen it. We need three tools and $3 million, 3% or 3,000 units. Three people met."
    got = dict(cands(MorphGenerator(), t))
    assert got["We are"] == ["We are", "We're"] and got["We've"] == ["We've", "We have"]
    texts = [a for a, _ in cands(MorphGenerator(), t)]
    assert texts.count("we are") == 0 and "We have" not in texts          # sentence-final / possessive 'have'
    assert "We've" in texts and "three" in texts
    assert "Three" not in texts and "3" not in texts                      # sentence start, $3, 3%, 3,000 untouched


def test_order_guards():
    t = "Plan and execute the work. We need cost and risk reviews. It is a technical and commercial review."
    pairs = [o for _, o in cands(OrderGenerator(), t)]
    assert ["cost and risk", "risk and cost"] in pairs
    assert all("plan" not in o[0].lower() for o in pairs)                 # action sequences are never swapped
    # 'a technical and commercial': both items start with a consonant, so the swap keeps "a" grammatical
    assert ["technical and commercial", "commercial and technical"] in pairs
    # 'an effective and secure': swapping would give "an secure and effective" -> must be refused
    t2 = "It is an effective and secure fix."
    assert not cands(OrderGenerator(), t2)


def test_all_three_layers_present_and_unique_copies(svc):
    _, rev = svc.get_rev(1)
    assert {s["layer"] for s in rev["slots"]} == {"lexical", "morph", "order"}
    texts = [svc.get_version(1, r["id"]) for r in svc.list_recipients()]
    assert len(set(texts)) == len(texts) and all("[[HT:" not in t for t in texts)


def test_no_recipient_to_wording_table_is_stored(svc):
    assert svc.db.one("SELECT COUNT(*) n FROM versions")["n"] == 0        # no per-recipient text
    assert svc.db.one("SELECT COUNT(*) n FROM issued")["n"] == 12         # only who-holds-which-revision
    a = svc.get_version(1, 3)
    assert a == svc.get_version(1, 3)                                     # deterministic recomputation
    assert svc.get_version(1, 999) is None
    for r in svc.list_recipients():
        res = svc.trace(svc.get_version(1, r["id"]), doc_id=1)
        assert [x["recipient_id"] for x in res["accused"]] == [r["id"]]   # tracing still works with no table


def test_layered_matches_old_matcher_when_no_attack(svc):
    _, rev = svc.get_rev(1)
    recips = [{"id": r["id"], "name": r["name"]} for r in svc.list_recipients()]
    obs = matcher.observe(svc.get_version(1, 5), rev["slots"])
    new = matcher.score_layered(svc.key, 1, rev["slots"], obs, recips)
    assert new["ranking"][0]["recipient_id"] == 5 and new["accused"][0]["recipient_id"] == 5
    assert new["subsets_scanned"] == 7 and set(new["layers"]) == {"lexical", "morph", "order"}


def _neutralised_leak(rev, rid, layers, seed=0):
    out = rev["template"]
    for s in rev["slots"]:
        if s["layer"] in layers:
            y = random.Random(s["id"] * 7919 + seed).randint(0, 1)        # attacker's recipient-independent form
        else:
            y = symbol(KEY, 1, s, rid)
        out = out.replace(f"\x01{s['id']}\x02", slot_options(s)[y])
    return HT_RE.sub("", out)


def test_layered_scan_survives_lexical_normalisation(svc):
    _, rev = svc.get_rev(1)
    recips = [{"id": r["id"], "name": r["name"]} for r in svc.list_recipients()]
    wins_new = wins_old = flagged = 0
    for rid in (2, 4, 6, 8, 10, 12):
        leak = _neutralised_leak(rev, rid, {"lexical"})
        obs = matcher.observe(leak, rev["slots"])
        old = matcher.score(KEY, 1, rev["slots"], obs, recips)
        new = matcher.score_layered(KEY, 1, rev["slots"], obs, recips)
        wins_old += bool(old["accused"]) and old["accused"][0]["recipient_id"] == rid
        ok = bool(new["accused"]) and new["accused"][0]["recipient_id"] == rid
        wins_new += ok
        flagged += ok and "lexical" in new["compromised_layers"] and "lexical" in new["excluded_layers"]
        assert not [a for a in new["accused"] if a["recipient_id"] != rid]   # never a false accusation
    assert wins_new == 6 and wins_old < wins_new and flagged == 6


def test_outsider_and_unrelated_leaks_accuse_nobody(svc):
    _, rev = svc.get_rev(1)
    recips = [{"id": r["id"], "name": r["name"]} for r in svc.list_recipients()]
    for seed, layers in enumerate([set(), {"lexical"}, {"lexical", "morph"}, {"morph"}] * 5):
        leak = _neutralised_leak(rev, 5000 + seed, layers, seed)           # a copy belonging to nobody listed
        obs = matcher.observe(leak, rev["slots"])
        res = matcher.score_layered(KEY, 1, rev["slots"], obs, recips)
        assert not res["accused"], (seed, layers)
    res = svc.trace("we will review the plan and costs are stable. " * 40, doc_id=1)
    assert res["verdict"] == "inconclusive"


def test_layer_adaptive_mutation_moves_slots_to_healthy_layers(svc):
    from htn.mutation import mutate_revision
    _, rev = svc.get_rev(1)
    n_lex = sum(s["layer"] == "lexical" for s in rev["slots"])
    new, ch = mutate_revision(rev, set(), {}, compromised_layers=["lexical"])
    n_lex2 = sum(s["layer"] == "lexical" for s in new["slots"])
    assert ch["moved_out_of_layers"] and n_lex2 < n_lex                    # lexical slots swapped for healthy ones
    assert len(new["slots"]) >= len(rev["slots"]) - len(ch["moved_out_of_layers"])
    assert all(a["layer"] in ("morph", "order") for a in new["slots"] if a["id"] in ch["added"])


def test_service_mutate_uses_detected_compromised_layer(svc):
    _, rev = svc.get_rev(1)
    leak = svc.trace(_neutralised_leak(rev, 4, {"lexical"}), doc_id=1)
    assert leak["accused"] and leak["accused"][0]["recipient_id"] == 4
    assert leak["compromised_layers"] == ["lexical"]
    out = svc.mutate(1, leak["leak_id"])
    assert out["new_rev"] == 2 and 4 in out["suspects_flagged"]
    new_text = svc.get_version(1, 7, rev_no=2)
    assert svc.trace(new_text, doc_id=1)["accused"][0]["recipient_id"] == 7        # new revision traces
    assert svc.trace(svc.get_version(1, 7, rev_no=1), doc_id=1)["accused"][0]["recipient_id"] == 7  # old one too

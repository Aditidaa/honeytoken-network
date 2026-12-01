import re
from pathlib import Path

import pytest

from htn import audit
from htn.service import Service
from htn.textutil import norm_string, split_sentences
from htn.variants import LexiconGenerator

DATA = Path(__file__).resolve().parent.parent / "data"
PLAN = (DATA / "sample_business_plan.txt").read_text()
KEY = b"test-key-0123456789abcdef0123456789"


@pytest.fixture()
def svc():
    s = Service(":memory:", key=KEY, generator=LexiconGenerator())
    s.add_document("plan", PLAN)
    for n in ["Asha", "Bilal", "Chen", "Dev", "Esha", "Farid", "Gita", "Hari", "Ira", "Jon"]:
        s.add_recipient(n, n.lower() + "@corp.test")
    s.distribute(1)
    return s


def test_sentence_split_is_lossless_and_abbrev_safe():
    t = "Dr. Rao met Mr. Lee. They agreed.\nNew line here! Done?"
    spans = split_sentences(t)
    assert [t[a:b] for a, b in spans] == ["Dr. Rao met Mr. Lee.", "They agreed.", "New line here!", "Done?"]


def test_article_agreement_and_context_guards():
    g = LexiconGenerator()
    t = "We saw the use of it. We will use it."
    opts = [c.options for sp in split_sentences(t) for c in g.candidates(t, sp)]
    assert ["use", "utilize"] in opts and len(opts) == 1   # noun 'use' is skipped


def test_every_recipient_gets_unique_text(svc):
    texts = [svc.get_version(1, r["id"]) for r in svc.list_recipients()]
    assert len(set(texts)) == len(texts)
    assert all("[[HT:" not in t for t in texts)


def test_full_document_trace(svc):
    for r in svc.list_recipients():
        res = svc.trace(svc.get_version(1, r["id"]), doc_id=1)
        assert res["verdict"] == "accused"
        assert [a["recipient_id"] for a in res["accused"]] == [r["id"]]


def test_excerpt_trace_survives_retyping(svc):
    rid = 4
    text = svc.get_version(1, rid)
    sents = split_sentences(text)
    a, b = sents[8][0], sents[30][1]
    excerpt = text[a:b]
    retyped = re.sub(r"[^\w\s]", "", excerpt).upper().replace("\n", "  ")   # case, punctuation, spaces
    res = svc.trace(retyped, doc_id=1)
    assert res["ranking"][0]["recipient_id"] == rid
    assert res["accused"] and res["accused"][0]["recipient_id"] == rid


def test_unrelated_text_accuses_nobody(svc):
    res = svc.trace("The quick brown fox jumps over the lazy dog. " * 20)
    assert res["verdict"] == "inconclusive" and not res["accused"]


def test_honeytoken_alone_identifies_recipient(svc):
    rid = 7
    text = svc.get_version(1, rid)
    m = re.search(r"codename is |Project (\w+ \w+)", text)
    snippet = "Project " + re.search(r"Project (\w+ \w+) Strategic", text).group(1) + " is huge."
    res = svc.trace(snippet, doc_id=1)
    assert res["honeytoken_hits"] and res["honeytoken_hits"][0]["recipient_id"] == rid


def test_canary_url_email_unique(svc):
    urls = {re.search(r"/c/([0-9a-f]{10})", svc.get_version(1, r["id"])).group(1) for r in svc.list_recipients()}
    assert len(urls) == 10


def test_self_mutation_rekeys_and_excludes_suspect(svc):
    rid = 3
    leak = svc.trace(svc.get_version(1, rid), doc_id=1)
    old = svc.get_version(1, 5)
    out = svc.mutate(1, leak["leak_id"])
    assert out["new_rev"] == 2 and rid in out["suspects_flagged"] and rid not in out["reissued_to"]
    new = svc.get_version(1, 5, rev_no=2)
    assert new != old
    # leak from the NEW revision traces to the right person, leak from OLD still traces too
    assert svc.trace(new, doc_id=1)["accused"][0]["recipient_id"] == 5
    assert svc.trace(old, doc_id=1)["accused"][0]["recipient_id"] == 5


def test_tamper_counts_retire_slots(svc):
    from htn.mutation import mutate_revision
    _, rev = svc.get_rev(1)
    sid = rev["slots"][0]["id"]
    new, ch = mutate_revision(rev, set(), {sid: 5})
    assert sid in ch["retired"] and all(s["id"] != sid for s in new["slots"])


def test_audit_chain_detects_tampering(svc):
    assert audit.verify(svc.db)["valid"]
    svc.db.execute("UPDATE audit_log SET payload='{}' WHERE id=2")
    assert not audit.verify(svc.db)["valid"]


def test_collusion_two_colluders_one_accused(svc):
    from htn.fingerprint import render
    _, rev = svc.get_rev(1)
    import random
    random.seed(1)
    a, b = svc.get_version(1, 2), svc.get_version(1, 6)
    # merge slot-by-slot from two copies of the same template
    mixed = {}
    for s in rev["slots"]:
        pick = random.choice([2, 6])
        mixed[s["id"]] = pick
    # build leak: render each slot using chosen colluder's symbol
    from htn.fingerprint import slot_options, symbol
    out = rev["template"]
    for s in rev["slots"]:
        out = out.replace(f"\x01{s['id']}\x02", slot_options(s)[symbol(svc.key, 1, s, mixed[s["id"]])])
    from htn.textutil import HT_RE
    out = HT_RE.sub("", out)
    res = svc.trace(out, doc_id=1)
    top2 = {r["recipient_id"] for r in res["ranking"][:2]}
    assert top2 == {2, 6}

"""v2 evaluation: multi-layer fingerprint vs an attacker who neutralises whole layers.

Compares the original single-pool matcher (`matcher.score`, all slots equally) with the layer-subset scan
(`matcher.score_layered`).  Run:  python experiments/layered_attack.py  -> docs/LAYERED_RESULTS.md
Attack model (worst case for the defender): every slot of a neutralised layer is rewritten to ONE recipient-
independent option of that slot's pair (a synonym/contraction/numeral normaliser).  That injects noise bits rather
than harmless 'tampered' flags.
"""
import random
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from htn import matcher                                    # noqa: E402
from htn.fingerprint import render, slot_options            # noqa: E402
from htn.service import Service                            # noqa: E402
from htn.textutil import HT_RE, split_sentences            # noqa: E402
from htn.variants import default_generator                 # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 50
TRIALS = int(sys.argv[2]) if len(sys.argv) > 2 else 100
NULL_TRIALS = int(sys.argv[3]) if len(sys.argv) > 3 else 1000
KEY = b"layer-experiment-key-" * 2
random.seed(11)


def load(files):
    return "\n\n".join((ROOT / "data" / f).read_text() for f in files)


def build(files):
    svc = Service(":memory:", key=KEY, generator=default_generator())
    info = svc.add_document("doc", load(files))
    for i in range(N):
        svc.add_recipient(f"R{i:02d}")
    svc.distribute(1)
    _, rev = svc.get_rev(1)
    recips = [{"id": r["id"], "name": r["name"]} for r in svc.list_recipients()]
    return svc, rev, recips, info


def leak_text(rev, rid, neutralise, k=None):
    """Recipient `rid`'s copy with the slots of the `neutralise` layers rewritten recipient-independently."""
    from htn.fingerprint import symbol
    out = rev["template"]
    for s in rev["slots"]:
        if s.get("layer", "lexical") in neutralise:
            y = random.Random(s["id"] * 7919).randint(0, 1)       # the attacker's fixed canonical form
        else:
            y = symbol(KEY, 1, s, rid)
        out = out.replace(f"\x01{s['id']}\x02", slot_options(s)[y])
    out = HT_RE.sub("", out)
    if k:
        sp = split_sentences(out)
        k = len(sp) // 2 if k == "half" else k
        i = random.randint(0, max(len(sp) - k, 0))
        out = out[sp[i][0]:sp[min(i + k, len(sp)) - 1][1]]
    return out


def evaluate(rev, recips, make, scorer):
    top1 = acc = fa = lk = comp = 0
    n_obs = 0
    for _ in range(TRIALS):
        text, rid = make()
        obs = matcher.observe(text, rev["slots"])
        res = scorer(KEY, 1, rev["slots"], obs, recips)
        ids = {a["recipient_id"] for a in res["accused"]}
        lids = ids | {a["recipient_id"] for a in res["likely"]}
        top1 += res["ranking"][0]["recipient_id"] == rid
        acc += rid in ids
        lk += rid in lids
        fa += bool(ids - {rid})
        comp += bool(res.get("compromised_layers"))
        n_obs += res["n_observed"]
    t = TRIALS
    return dict(top1=top1 / t, accused=acc / t, likely=lk / t, false_acc=fa / t, comp=comp / t, obs=n_obs / t)


def main():
    docs = {"business plan only (35 sentences)": ["sample_business_plan.txt"],
            "plan + risk report (76 sentences)": ["sample_business_plan.txt", "sample_risk_report.txt"]}
    attacks = [("no attack", set(), None),
               ("lexical layer neutralised", {"lexical"}, None),
               ("lexical neutralised, half-document excerpt", {"lexical"}, "half"),
               ("lexical + morph neutralised (only 'order' left)", {"lexical", "morph"}, None),
               ("all layers neutralised", {"lexical", "morph", "order"}, None)]
    md = [f"# v2 results: layered fingerprint vs layer-neutralising attacker\n",
          f"{N} recipients, {TRIALS} trials per cell, false-accusation budget 0.1%. Generated {time.strftime('%Y-%m-%d')} "
          "by `experiments/layered_attack.py`. 'Old matcher' = `matcher.score` (all slots pooled); 'Layered' = "
          "`matcher.score_layered` (layer-subset scan, Bonferroni over recipients x subsets).\n"]
    for dname, files in docs.items():
        svc, rev, recips, info = build(files)
        md += [f"## {dname}", "", f"Slots per layer: {info.get('layers')}.  Total {info['slots']}.", "",
               "| Attack | Matcher | Top-1 correct | Guilty accused (strict) | Accused or likely | False accusation | Mean readable slots | Layer flagged compromised |",
               "|---|---|---|---|---|---|---|---|"]
        for aname, neut, k in attacks:
            def make(neut=neut, k=k):
                rid = random.choice(recips)["id"]
                return leak_text(rev, rid, neut, k), rid
            for mname, fn in (("old", matcher.score), ("layered", matcher.score_layered)):
                random.seed(zlib.crc32((dname + aname).encode()) % 100000)     # identical leaks for both matchers
                r = evaluate(rev, recips, make, fn)
                md.append(f"| {aname} | {mname} | {r['top1']:.0%} | {r['accused']:.0%} | {r['likely']:.0%} | "
                          f"{r['false_acc']:.1%} | {r['obs']:.1f} | {r['comp']:.0%} |" if mname == "layered" else
                          f"| {aname} | {mname} | {r['top1']:.0%} | {r['accused']:.0%} | {r['likely']:.0%} | "
                          f"{r['false_acc']:.1%} | {r['obs']:.1f} | - |")
        md.append("")
    # outsider leak: a copy issued to someone NOT in the recipient list -> every listed recipient is innocent
    md += ["## Null check: leak of a copy that belongs to nobody on the list (all 50 recipients innocent)", "",
           "| Neutralised layers | Matcher | Any recipient accused | Any accused or likely |", "|---|---|---|---|"]
    OUT = 100000
    for neut in (set(), {"lexical"}):
        for mname, fn in (("old", matcher.score), ("layered", matcher.score_layered)):
            random.seed(5)
            a_ = l_ = 0
            for _ in range(NULL_TRIALS):
                text = leak_text(rev, OUT + random.randint(0, 10 ** 9), neut)
                res = fn(KEY, 1, rev["slots"], matcher.observe(text, rev["slots"]), recips)
                a_ += bool(res["accused"])
                l_ += bool(res["accused"] or res["likely"])
            md.append(f"| {sorted(neut) or 'none'} | {mname} | {a_}/{NULL_TRIALS} | {l_}/{NULL_TRIALS} |")
    md.append("")
    # unrelated text must accuse nobody
    svc, rev, recips, _ = build(docs["plan + risk report (76 sentences)"])
    fa = 0
    for _ in range(TRIALS):
        junk = " ".join(random.choice(["we will review the plan", "the team is ready", "costs and risks are stable",
                                       "we are happy", "three customers agreed", "do not forward it"])
                        for _ in range(60))
        res = matcher.score_layered(KEY, 1, rev["slots"], matcher.observe(junk, rev["slots"]), recips)
        fa += bool(res["accused"])
    md += [f"Unrelated text (contains contractions / numerals / pairs by design): false accusation {fa / TRIALS:.1%} "
           f"over {TRIALS} trials.", ""]
    out = "\n".join(md)
    (ROOT / "docs" / "LAYERED_RESULTS.md").write_text(out + "\n")
    print(out)


main()

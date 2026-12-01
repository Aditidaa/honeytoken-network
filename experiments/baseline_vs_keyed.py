"""Baseline comparison: a similarity-only attributor (the Seminar 1 style: TF-IDF cosine over each
recipient's copy, always names the best match) versus the keyed slot matcher.
Run: python experiments/baseline_vs_keyed.py -> docs/BASELINE.md"""
import math
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from htn import matcher                                    # noqa: E402
from htn.service import Service                            # noqa: E402
from htn.textutil import HT_RE, norm_tokens, split_sentences   # noqa: E402
from htn.variants import LexiconGenerator                  # noqa: E402

N, TRIALS = 50, 150
KEY = b"experiment-key-" * 3
random.seed(11)
svc = Service(":memory:", key=KEY, generator=LexiconGenerator())
svc.add_document("plan", (ROOT / "data/sample_business_plan.txt").read_text())
for i in range(N):
    svc.add_recipient(f"R{i:02d}")
svc.distribute(1)
_, REV = svc.get_rev(1)
RECIPS = [{"id": r["id"], "name": r["name"]} for r in svc.list_recipients()]
TEXT = {r["id"]: svc.get_version(1, r["id"]) for r in RECIPS}
DOCS = {rid: Counter(norm_tokens(t)) for rid, t in TEXT.items()}
DF = Counter(w for c in DOCS.values() for w in c)
IDF = {w: math.log((1 + N) / (1 + d)) + 1 for w, d in DF.items()}


def vec(c):
    return {w: n * IDF.get(w, math.log(1 + N) + 1) for w, n in c.items()}


VEC = {rid: vec(c) for rid, c in DOCS.items()}
NORM = {rid: math.sqrt(sum(x * x for x in v.values())) for rid, v in VEC.items()}


def baseline(leak):
    q = vec(Counter(norm_tokens(leak)))
    qn = math.sqrt(sum(x * x for x in q.values())) or 1
    sc = {rid: sum(x * v.get(w, 0) for w, x in q.items()) / (qn * NORM[rid]) for rid, v in VEC.items()}
    return max(sc, key=sc.get)


def keyed_full(leak):
    return matcher.score(KEY, 1, REV["slots"], matcher.observe(leak, REV["slots"]), RECIPS)


def keyed(leak):
    return [a["recipient_id"] for a in keyed_full(leak)["accused"]]


def excerpt(k):
    rid = random.choice(RECIPS)["id"]
    s = split_sentences(TEXT[rid])
    i = random.randint(0, len(s) - k)
    return TEXT[rid][s[i][0]:s[i + k - 1][1]], rid


rows = []
for k in (4, 8, 12, 16, 24):
    for mode in ("plain", "retyped"):
        b = kc = kw = kt = 0
        for _ in range(TRIALS):
            t, rid = excerpt(k)
            if mode == "retyped":
                t = re.sub(r"[^\w\s]", "", t).lower()
            b += baseline(t) == rid
            full = keyed_full(t)
            acc = [a['recipient_id'] for a in full['accused']]
            kt += full['ranking'][0]['recipient_id'] == rid
            kc += acc == [rid]
            kw += bool(acc) and acc != [rid]
        rows.append((f"{k} sentences, {mode}", b / TRIALS, kt / TRIALS, kc / TRIALS, kw / TRIALS))

# leaks that point to nobody: unrelated text, and a fully normalised copy
unrel = ("The quarterly meeting covered travel budgets and the new office layout. "
         "Facilities will reorganise the second floor and move the kitchen next month. " * 3)
canon = HT_RE.sub("", REV["template"])
for s in REV["slots"]:
    canon = canon.replace(f"\x01{s['id']}\x02", s["pool"][0])
names = {}
for label, t in (("unrelated text", unrel), ("copy with every slot normalised", canon)):
    names[label] = (len({baseline(t)}), baseline(t), keyed(t))

md = ["# Baseline comparison: similarity-only vs keyed slot matcher", "",
      f"{N} recipients, {TRIALS} trials per row, sample business plan. Baseline = TF-IDF cosine over each recipient's copy, "
      "always names the best match (the Seminar 1 style of attribution, without its other signals). "
      "Keyed = this project's matcher at the strict 0.1% false-accusation budget.", "",
      "| Excerpt | Baseline names the right person | Keyed ranks the right person first | Keyed names exactly the right person (strict) | Keyed names a wrong person |",
      "|---|---|---|---|---|"]
for lab, b, kt, kc, kw in rows:
    md.append(f"| {lab} | {b:.0%} | {kt:.0%} | {kc:.0%} | {kw:.1%} |")
md += ["", "## Leaks that should point to nobody", "",
       "| Leak | Baseline | Keyed matcher |", "|---|---|---|"]
for lab, (_, who, acc) in names.items():
    md.append(f"| {lab} | still names recipient {who} | names {'nobody' if not acc else acc} |")
md += ["", "## How to read this", "",
       "* On ranking alone the two are close; the keyed matcher ranks the right person first slightly more often on short excerpts. "
       "Do not claim the keyed matcher is far more accurate at naming someone. The difference is in what it can promise.",
       "* What the baseline cannot do is say how sure it is or refuse to answer: it always names somebody, including for "
       "unrelated text or a normalised copy. The keyed matcher abstains unless the evidence clears a p-value threshold, "
       "and it keeps working when copies are combined by colluders (see RESULTS.md, E5).",
       "* The two can be combined: use the keyed result as the decision and similarity as a tie-break lead."]
(ROOT / "docs/BASELINE.md").write_text("\n".join(md) + "\n")
print("\n".join(md))

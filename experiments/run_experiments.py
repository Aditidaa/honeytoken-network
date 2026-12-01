"""Reproducible evaluation of the wording-fingerprint layer (honeytokens excluded).
Run:  python experiments/run_experiments.py   -> docs/RESULTS.md + docs/results.csv"""
import csv
import random
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from htn import matcher                                   # noqa: E402
from htn.fingerprint import min_slots_needed, render, slot_options, symbol   # noqa: E402
from htn.service import Service                           # noqa: E402
from htn.textutil import HT_RE, split_sentences           # noqa: E402
from htn.variants import LexiconGenerator                 # noqa: E402

N, TRIALS = 50, 150
KEY = b"experiment-key-" * 3
random.seed(7)
svc = Service(":memory:", key=KEY, generator=LexiconGenerator())
text = (ROOT / "data/sample_business_plan.txt").read_text()
info = svc.add_document("plan", text)
for i in range(N):
    svc.add_recipient(f"R{i:02d}")
svc.distribute(1)
_, REV = svc.get_rev(1)
SLOTS = REV["slots"]
RECIPS = [{"id": r["id"], "name": r["name"]} for r in svc.list_recipients()]
TEXT = {r["id"]: svc.get_version(1, r["id"]) for r in RECIPS}
rows = []


def attribute(leak):
    obs = matcher.observe(leak, SLOTS)
    return matcher.score(KEY, 1, SLOTS, obs, RECIPS)


def run(label, param, make_leak, truth_fn):
    top1 = acc_ok = false_acc = any_ok = obs_n = lk_ok = lk_false = 0
    for _ in range(TRIALS):
        leak, truth = make_leak()
        res = attribute(leak)
        ids = {a["recipient_id"] for a in res["accused"]}
        lids = ids | {a["recipient_id"] for a in res["likely"]}
        t = set(truth_fn(truth))
        obs_n += res["n_observed"]
        top1 += bool(res["ranking"]) and res["ranking"][0]["recipient_id"] in t
        any_ok += bool(ids & t)
        acc_ok += bool(ids) and ids <= t
        false_acc += bool(ids - t)
        lk_ok += bool(lids & t)
        lk_false += bool(lids - t)
    row = dict(experiment=label, param=param, top1=top1 / TRIALS, accused_correct=any_ok / TRIALS,
               only_guilty_accused=acc_ok / TRIALS, likely_correct=lk_ok / TRIALS,
               likely_false=lk_false / TRIALS, false_accusation=false_acc / TRIALS,
               mean_observed_slots=round(obs_n / TRIALS, 1))
    rows.append(row)
    return row


def excerpt(k):
    def f():
        rid = random.choice(RECIPS)["id"]
        t = TEXT[rid]
        s = split_sentences(t)
        i = random.randint(0, max(len(s) - k, 0))
        return t[s[i][0]:s[min(i + k, len(s)) - 1][1]], rid
    return f


one = lambda rid: [rid]
for k in (2, 4, 6, 8, 12, 16, 24, len(split_sentences(TEXT[1]))):
    run("E1 excerpt length", f"{k} sentences", excerpt(k), one)


def retyped():
    t, rid = excerpt(12)()
    return re.sub(r"[^\w\s]", "", t).lower().replace("\n", " "), rid


run("E2 retyping (lowercase, no punctuation)", "12 sentences", retyped, one)


def ocr_noise(rate):
    def f():
        t, rid = excerpt(12)()
        return "".join(random.choice("abcdefghijklmnopqrstuvwxyz") if c.isalpha() and random.random() < rate else c
                       for c in t), rid
    return f


for r in (0.01, 0.03):
    run("E3 OCR-like character noise", f"{int(r*100)}% chars, 12 sentences", ocr_noise(r), one)


def tampered(frac):
    def f():
        rid = random.choice(RECIPS)["id"]
        ids = {s["id"] for s in SLOTS if random.random() < frac}
        return HT_RE.sub("", render(REV["template"], SLOTS, KEY, 1, rid, tamper_ids=ids)), rid
    return f


for fr in (0.0, 0.25, 0.5, 0.75):
    run("E4 attacker edits slot words", f"{int(fr*100)}% of slots changed, full doc", tampered(fr), one)


def collude(c, strategy):
    def f():
        group = random.sample([r["id"] for r in RECIPS], c)
        out = REV["template"]
        for s in SLOTS:
            syms = [symbol(KEY, 1, s, g) for g in group]
            if strategy == "majority":
                y = 1 if sum(syms) * 2 > c else 0
            else:
                y = random.choice(syms)
            out = out.replace(f"\x01{s['id']}\x02", slot_options(s)[y])
        return HT_RE.sub("", out), group
    return f


for c in (2, 3, 4):
    run("E5 collusion (random mix)", f"{c} colluders, full doc", collude(c, "random"), lambda g: g)
run("E5 collusion (majority vote)", "3 colluders, full doc", collude(3, "majority"), lambda g: g)


def normalised():
    """Attacker rewrites every swappable word back to a single canonical form."""
    out = HT_RE.sub("", REV["template"])
    for s in SLOTS:
        out = out.replace(f"\x01{s['id']}\x02", s["pool"][0])
    return out, None


run("E6 canonicalisation attack (all slots normalised)", "full doc", normalised, lambda t: [])

# ---------------- write report
Path(ROOT / "docs").mkdir(exist_ok=True)
with open(ROOT / "docs/results.csv", "w", newline="") as f:
    w = csv.DictWriter(f, rows[0].keys())
    w.writeheader()
    w.writerows(rows)
md = [f"# Experimental results\n",
      f"Document: sample business plan, {info['sentences']} sentences, **{info['slots']} fingerprint slots**. "
      f"{N} recipients, {TRIALS} trials per row, false-accusation budget 0.1% (Bonferroni over {N}). "
      f"Wording layer only (honeytokens excluded). Generated {time.strftime('%Y-%m-%d')} by `experiments/run_experiments.py`.\n",
      "| Experiment | Setting | Top-1 correct | Guilty accused (strict) | Accused or likely | False accusation (strict) | False accused/likely | Mean readable slots |",
      "|---|---|---|---|---|---|---|---|"]
for r in rows:
    md.append(f"| {r['experiment']} | {r['param']} | {r['top1']:.0%} | {r['accused_correct']:.0%} | "
              f"{r['likely_correct']:.0%} | {r['false_accusation']:.1%} | {r['likely_false']:.1%} | {r['mean_observed_slots']} |")
md += ["", "## Capacity: readable slots needed for the guilty recipient to clear the threshold (noise free)", "",
       "| Recipients | Slots needed (FA budget 0.1%) |", "|---|---|"]
for n in (10, 50, 200, 1000, 10000):
    md.append(f"| {n} | {min_slots_needed(n)} |")
md += ["", "## How to read this", "",
       "* *Top-1 correct*: highest-scoring recipient is a guilty one. *Guilty accused*: at least one guilty recipient "
       "clears the statistical threshold. *False accusation*: some innocent recipient clears it. *Likely* is a weaker tier "
       "(posterior >= 0.95 and z >= 3) meant as an investigative lead.",
       "* E6 shows the main limitation: an attacker who canonicalises every swappable word erases the wording "
       "fingerprint. The system correctly accuses nobody (no false accusation), and the honeytoken layer "
       "plus LLM-generated, context-specific variants are the countermeasures."]
(ROOT / "docs/RESULTS.md").write_text("\n".join(md) + "\n")
print("\n".join(md))

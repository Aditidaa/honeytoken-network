"""One-command demo of the whole pipeline:  python demo.py"""
import difflib
import tempfile
from pathlib import Path

from htn.service import Service
from htn.textutil import split_sentences
from htn.variants import default_generator

HERE = Path(__file__).parent
svc = Service(Path(tempfile.mkdtemp()) / "demo.db", key=b"demo-key-" * 4, generator=default_generator())

print("== 1. Analyse document")
info = svc.add_document("Project plan", (HERE / "data/sample_business_plan.txt").read_text())
print(info)

names = ["Saniya", "Pranaya", "Deepika", "Aditi", "Rahul", "Meera", "Karan", "Isha"]
for n in names:
    svc.add_recipient(n, f"{n.lower()}@company.test")
print("\n== 2. Distribute unique copies")
svc.distribute(1)
a, b = svc.get_version(1, 1), svc.get_version(1, 2)
print("Differences between Saniya's and Pranaya's copy (first 6):")
sm = difflib.SequenceMatcher(None, a.split(), b.split())
shown = 0
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag != "equal" and shown < 6:
        print(f"   {' '.join(a.split()[i1:i2]):>14}  vs  {' '.join(b.split()[j1:j2])}")
        shown += 1

print("\n== 3. A leak appears: a 14-sentence excerpt, retyped in lowercase without punctuation")
leaker = 4  # Aditi
text = svc.get_version(1, leaker)
sents = split_sentences(text)
excerpt = text[sents[10][0]:sents[27][1]].lower().replace(",", "").replace(".", "")
res = svc.trace(excerpt, doc_id=1)
print(f"verdict={res['verdict']}  readable slots={res['n_observed']}/{res['n_slots_total']}")
for r in res["ranking"][:3]:
    print(f"   {r['name']:<9} z={r['z']:>6}  slot matches={r['matches']}/{r['matches']+r['mismatches']}  posterior={r['posterior']}")
print("accused:", [x["name"] for x in res["accused"]])

print("\n== 4. Honeytoken evidence (only the codename leaked)")
codename = text.split("Project ")[1].split(" Strategic")[0]
r2 = svc.trace(f"Rumour: the new platform is called Project {codename}.", doc_id=1)
print("honeytoken hits:", [(h["kind"], h["name"]) for h in r2["honeytoken_hits"]])

print("\n== 5. Self-mutation after the incident")
m = svc.mutate(1, res["leak_id"])
print(m)
print("\n== 6. Evidence report + audit chain")
out = HERE / "demo_evidence_report.html"
out.write_text(svc.evidence_report(res["leak_id"]))
from htn import audit
print(f"saved {out.name};  audit chain:", audit.verify(svc.db))

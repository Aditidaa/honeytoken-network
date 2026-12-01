"""Separate C4 pilot: compare TF-IDF baseline with Honeytoken Network's keyed matcher.
Run from the honeytoken_network project root:
    python experiments/c4_pilot.py

Writes only docs/C4_PILOT_RESULTS.md and docs/c4_pilot_results.csv.
It does not overwrite the existing experiment outputs.
"""
import csv
import json
import math
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from htn import matcher
from htn.service import Service
from htn.textutil import norm_tokens, split_sentences
from htn.variants import LexiconGenerator

N = 50
TRIALS = 100
KEY = b"c4-pilot-experiment-key-" * 2
SEED = 23
random.seed(SEED)


def load_c4_text(path):
    records = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            text = row.get("text", "")
            if isinstance(text, str) and text.strip():
                spans = split_sentences(text)
                if len(spans) >= 24:
                    records.append((len(spans), row.get("id", "unknown"), text))
    if not records:
        raise SystemExit(
            "No C4 sample has 24 or more sentences. Check c4_sample.jsonl and try again."
        )
    records.sort(reverse=True, key=lambda x: x[0])
    return records[0]


def main():
    c4_path = ROOT / "c4_sample.jsonl"
    if not c4_path.exists():
        raise SystemExit(f"Cannot find {c4_path}. Copy c4_sample.jsonl into the project root first.")

    sentence_count, source_id, source_text = load_c4_text(c4_path)

    service = Service(":memory:", key=KEY, generator=LexiconGenerator())
    info = service.add_document("c4_pilot", source_text)
    for i in range(N):
        service.add_recipient(f"C4R{i:02d}")
    service.distribute(1)
    _, revision = service.get_rev(1)
    recipients = [{"id": r["id"], "name": r["name"]} for r in service.list_recipients()]
    recipient_texts = {r["id"]: service.get_version(1, r["id"]) for r in recipients}

    docs = {rid: Counter(norm_tokens(text)) for rid, text in recipient_texts.items()}
    df = Counter(word for counts in docs.values() for word in counts)
    idf = {word: math.log((1 + N) / (1 + count)) + 1 for word, count in df.items()}

    def vector(counts):
        return {word: count * idf.get(word, math.log(1 + N) + 1)
                for word, count in counts.items()}

    vectors = {rid: vector(counts) for rid, counts in docs.items()}
    norms = {rid: math.sqrt(sum(value * value for value in v.values()))
             for rid, v in vectors.items()}

    def baseline(leak):
        query = vector(Counter(norm_tokens(leak)))
        qnorm = math.sqrt(sum(value * value for value in query.values())) or 1
        scores = {
            rid: sum(value * v.get(word, 0) for word, value in query.items())
                 / (qnorm * (norms[rid] or 1))
            for rid, v in vectors.items()
        }
        return max(scores, key=scores.get)

    slots = revision["slots"]

    def keyed_full(leak):
        observations = matcher.observe(leak, slots)
        return matcher.score_layered(KEY, 1, slots, observations, recipients)

    spans_by_recipient = {
        rid: split_sentences(text) for rid, text in recipient_texts.items()
    }
    rows = []
    # Use only excerpt lengths supported by the selected text.
    excerpt_lengths = [
    k for k in (4, 8, 12, 16, 24, 48, 72, 96)
    if k <= sentence_count
]

    for k in excerpt_lengths:
        for mode in ("plain", "retyped"):
            baseline_correct = keyed_top1_correct = strict_correct = wrong_accusation = 0
            for _ in range(TRIALS):
                rid = random.choice(recipients)["id"]
                text = recipient_texts[rid]
                spans = spans_by_recipient[rid]
                start = random.randint(0, len(spans) - k)
                leak = text[spans[start][0]:spans[start + k - 1][1]]
                if mode == "retyped":
                    leak = re.sub(r"[^\w\s]", "", leak).lower()
                baseline_correct += baseline(leak) == rid
                result = keyed_full(leak)
                ranking = result.get("ranking", [])
                accused = [a["recipient_id"] for a in result.get("accused", [])]
                keyed_top1_correct += bool(ranking) and ranking[0]["recipient_id"] == rid
                strict_correct += accused == [rid]
                wrong_accusation += bool(set(accused) - {rid})
            rows.append({
                "excerpt": f"{k} sentences",
                "mode": mode,
                "trials": TRIALS,
                "tfidf_top1_accuracy": baseline_correct / TRIALS,
                "keyed_top1_accuracy": keyed_top1_correct / TRIALS,
                "keyed_exact_single_accusation": strict_correct / TRIALS,
                "trials_with_wrong_accusation": wrong_accusation / TRIALS,
            })

    docs_dir = ROOT / "docs"
    docs_dir.mkdir(exist_ok=True)
    csv_path = docs_dir / "c4_pilot_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    report = [
        "# C4 Text Pilot Results",
        "",
        f"- Selected sample record ID: `{source_id}`",
        f"- Sentence count in source text: {sentence_count}",
        f"- Slots created by the project: {info.get('slots', 'not reported')}",
        f"- Recipients: {N}",
        f"- Trials per excerpt/mode: {TRIALS}",
        "- Compared methods: TF-IDF similarity baseline and the keyed Honeytoken Network matcher.",
        "- This is a pilot on the local `c4_sample.jsonl` file. Its official C4 provenance was not independently verified because the earlier download reported a network error.",
        "- This tests leak-recipient attribution, not SemStamp's AI-text watermark detection. The accuracy values are not directly comparable to SemStamp paper results.",
        "",
        "| Excerpt | Text handling | TF-IDF top-1 correct | Keyed top-1 correct | Exact single-recipient accusation | Trials with wrong accusation |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for row in rows:
        report.append(
            f"| {row['excerpt']} | {row['mode']} | {row['tfidf_top1_accuracy']:.0%} | "
            f"{row['keyed_top1_accuracy']:.0%} | {row['keyed_exact_single_accusation']:.0%} | "
            f"{row['trials_with_wrong_accusation']:.1%} |"
        )
    report += [
        "",
        "## Interpretation notes",
        "",
        "- Top-1 accuracy means the correct recipient ranked first; it does not automatically mean the system made a formal accusation.",
        "- Exact single-recipient accusation means the matcher accused only the actual source recipient.",
        "- Results are from a small local pilot and should not be presented as a benchmark of all C4 data.",
        "- Run this script again to reproduce the pilot; it uses a fixed random seed.",
        "",
    ]
    report_path = docs_dir / "C4_PILOT_RESULTS.md"
    report_path.write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report))
    print(f"\nSaved report: {report_path}")
    print(f"Saved CSV:    {csv_path}")


if __name__ == "__main__":
    main()

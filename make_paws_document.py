"""Convert a local PAWS Parquet shard into a longer text document for HTN slot testing.

This creates a public-text test document, not a recipient-labelled leak dataset.
Run in the folder containing the .parquet file:
    py -m pip install pandas pyarrow
    py make_paws_document.py
"""
from pathlib import Path
import pandas as pd

PARQUET = "test-00000-of-00001-ce9a1995272f601d.parquet"
OUTPUT = "paws_long_document.txt"
MAX_PAIRS = 200

def main():
    src = Path(PARQUET)
    if not src.exists():
        print(f"File not found: {src.resolve()}")
        print("Put this script beside your PAWS .parquet file and run again.")
        return
    try:
        df = pd.read_parquet(src)
    except Exception as exc:
        print("Could not read Parquet. Run: py -m pip install pandas pyarrow")
        print(exc)
        return
    cols = {str(c).lower(): c for c in df.columns}
    a_col = cols.get("sentence1") or cols.get("sentence_1")
    b_col = cols.get("sentence2") or cols.get("sentence_2")
    if not a_col or not b_col:
        print("Unexpected columns:", list(df.columns))
        return
    chunks = [
        "PAWS PUBLIC TEXT TEST DOCUMENT",
        "Purpose: testing text-slot detection and paraphrase robustness.",
        "Each numbered item is a PAWS sentence pair. These pairs are not one continuous narrative.",
        ""
    ]
    count = 0
    for _, row in df.iterrows():
        a, b = str(row[a_col]).strip(), str(row[b_col]).strip()
        if not a or not b or a == "nan" or b == "nan":
            continue
        count += 1
        chunks.append(f"Pair {count}. Original: {a} Paraphrase candidate: {b}")
        if count >= MAX_PAIRS:
            break
    if count < 10:
        print(f"Only {count} usable pairs found; not writing output.")
        return
    out = Path(OUTPUT)
    out.write_text("\n\n".join(chunks), encoding="utf-8")
    print(f"Created {out.resolve()} with {count} PAWS pairs.")
    print("Upload this TXT in Protect Document, then issue recipient copies.")
    print("If the slot map reports very few active slots, use a longer text or the bundled sample business plan.")
    print("PAWS has no recipient IDs: evaluate attribution only after HTN issues unique copies.")

if __name__ == "__main__":
    main()

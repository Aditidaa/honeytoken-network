"""Command line:  python -m htn.cli --help"""
import argparse
import json
import sys
from pathlib import Path

from .service import Service


def main(argv=None):
    ap = argparse.ArgumentParser(prog="htn")
    ap.add_argument("--db", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add-doc"); p.add_argument("file"); p.add_argument("--name")
    p = sub.add_parser("add-recipient"); p.add_argument("name"); p.add_argument("--email", default="")
    p = sub.add_parser("distribute"); p.add_argument("doc_id", type=int); p.add_argument("--out", default="out")
    p = sub.add_parser("trace"); p.add_argument("file"); p.add_argument("--doc", type=int)
    p = sub.add_parser("mutate"); p.add_argument("doc_id", type=int); p.add_argument("leak_id", type=int)
    a = ap.parse_args(argv)
    s = Service(a.db)
    if a.cmd == "add-doc":
        print(json.dumps(s.add_document(a.name or Path(a.file).name, Path(a.file).read_text()), indent=2))
    elif a.cmd == "add-recipient":
        print(json.dumps(s.add_recipient(a.name, a.email)))
    elif a.cmd == "distribute":
        out = Path(a.out); out.mkdir(exist_ok=True)
        names = {r["id"]: r["name"] for r in s.list_recipients()}
        r = s.distribute(a.doc_id)
        for rid, text in r["versions"].items():
            (out / f"doc{a.doc_id}_rev{r['rev']}_{names[rid]}.txt").write_text(text)
        print(f"wrote {len(r['versions'])} copies to {out}/")
    elif a.cmd == "trace":
        r = s.trace(Path(a.file).read_text(), a.doc)
        print(json.dumps({k: r[k] for k in ("verdict", "n_observed", "accused", "honeytoken_hits", "leak_id")}, indent=2))
    elif a.cmd == "mutate":
        print(json.dumps(s.mutate(a.doc_id, a.leak_id), indent=2))


if __name__ == "__main__":
    sys.exit(main())

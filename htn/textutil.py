import re
import unicodedata

HT_RE = re.compile(r"\[\[HT:([a-z]+)(?:=([^\]]*))?\]\]")
WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_ABBR = {"mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs", "etc", "inc",
         "ltd", "co", "no", "fig", "eg", "ie", "approx", "dept"}
_SPLIT = re.compile(r"""(?<=[.!?])["')\]]*\s+(?=["'(\[]?[A-Z0-9\[])""")


def norm_tokens(s: str):
    """Canonical token stream used for matching: survives retyping, case,
    punctuation, whitespace, curly quotes, zero-width chars and hyphenation."""
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", s)
    s = s.replace("\u2019", "'").replace("\u2018", "'")
    s = re.sub(r"-\s*\n\s*", "", s).lower()
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", s)


def norm_string(s: str) -> str:
    return " ".join(norm_tokens(s))


def split_sentences(text: str):
    """Return [(start, end)] character spans of sentences (line aware)."""
    spans = []
    for line in re.finditer(r"[^\n]+", text):
        ls = line.start()
        seg = line.group(0)
        start = 0

        def add(a, b):
            while a < b and seg[a].isspace():
                a += 1
            while b > a and seg[b - 1].isspace():
                b -= 1
            if b > a:
                spans.append((ls + a, ls + b))

        for m in _SPLIT.finditer(seg):
            before = seg[start:m.start()]
            w = re.search(r"([A-Za-z]+)\.$", before)
            if w and (w.group(1).lower() in _ABBR or len(w.group(1)) == 1):
                continue
            add(start, m.start() + len(m.group(0).rstrip()))
            start = m.end()
        add(start, len(seg))
    return spans

"""Mask obvious personal identifiers before a sentence is sent to an external language model, then restore them.
Ported from the Seminar 1 build. Masks e-mails, dates, phone numbers and long numbers; names are NOT detected."""
import re

PATTERNS = [
    ("EMAIL", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)),
    ("DATE", re.compile(r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})\b")),
    ("PHONE", re.compile(r"(?<!\d)\+?\d[\d .()-]{7,}\d(?!\d)")),
    ("LONG_NUMBER", re.compile(r"(?<!\d)\d{6,}(?!\d)")),
]


def mask_sensitive(text):
    repl, n, out = {}, 0, text
    for kind, pat in PATTERNS:
        def sub(m):
            nonlocal n
            tok = f"[[MASK_{kind}_{n}]]"
            n += 1
            repl[tok] = m.group(0)
            return tok
        out = pat.sub(sub, out)
    return out, repl


def restore_sensitive(text, repl):
    for tok, val in repl.items():
        text = text.replace(tok, val)
    return text

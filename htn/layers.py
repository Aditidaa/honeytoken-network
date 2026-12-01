"""Non-lexical fingerprint layers (v2).

The original system hides the fingerprint only in *synonym choice* ("lexical" layer). An attacker who runs a
synonym normaliser erases all of it at once. Two further layers carry independent bits that such a normaliser
does not touch:

  morph  contraction / expansion ("we are" <-> "we're", "do not" <-> "don't") and, optionally, US/UK spelling
  order  order of coordinated items ("cost and risk" <-> "risk and cost", "A, B, and C" <-> "B, A, and C")

Both produce ordinary `Candidate` objects, so they plug into the same keyed-code engine, anchor alignment and
matcher as the lexical slots. Every candidate carries `layer`, which the layered matcher and the layer-adaptive
mutation use.
"""
import re

from .textutil import WORD_RE
from .variants import Candidate, apply_case

# ------------------------------------------------------------------ morph layer
# (expanded, contracted).  Reverse (contracted -> expanded) is only used where unambiguous.
_CONTRACT = [
    ("we are", "we're"), ("they are", "they're"), ("you are", "you're"),
    ("we will", "we'll"), ("they will", "they'll"), ("we would", "we'd"),
    ("we have", "we've"), ("they have", "they've"),
    ("it is", "it's"), ("that is", "that's"), ("there is", "there's"),
    ("do not", "don't"), ("does not", "doesn't"), ("did not", "didn't"),
    ("is not", "isn't"), ("are not", "aren't"), ("will not", "won't"),
    ("cannot", "can't"), ("could not", "couldn't"), ("should not", "shouldn't"),
    ("would not", "wouldn't"), ("has not", "hasn't"), ("have not", "haven't"),
]
_AMBIGUOUS_REVERSE = {"it's", "that's", "there's", "we'd"}        # is/has, would/had
_FWD = {a: b for a, b in _CONTRACT}
_REV = {b: a for a, b in _CONTRACT if b not in _AMBIGUOUS_REVERSE}
# "have" contractions are only natural before a participle / adverb ("we've also chosen"), never "we've a plan"
_HAVE_NEXT = {"been", "also", "already", "just", "never", "now", "not", "always", "recently"}

_SPELL = {}


def _spell(us, uk):
    _SPELL[us], _SPELL[uk] = uk, us


for _us, _uk in [("organiz", "organis"), ("recogniz", "recognis"), ("prioritiz", "prioritis"),
                 ("minimiz", "minimis"), ("optimiz", "optimis"), ("customiz", "customis"),
                 ("summariz", "summaris"), ("realiz", "realis"), ("finaliz", "finalis"),
                 ("maximiz", "maximis"), ("standardiz", "standardis")]:
    for _end in ("e", "es", "ed", "ing", "ation", "ations"):
        _spell(_us + _end, _uk + _end)
for _end in ("e", "ed", "ing"):
    _spell("analyz" + _end, "analys" + _end)
for _a, _b in [("center", "centre"), ("centers", "centres"), ("favor", "favour"), ("favors", "favours"),
               ("favorite", "favourite"), ("behavior", "behaviour"), ("behaviors", "behaviours"),
               ("defense", "defence"), ("judgment", "judgement"), ("color", "colour"), ("colors", "colours"),
               ("toward", "towards"), ("afterward", "afterwards"), ("catalog", "catalogue"),
               ("fulfill", "fulfil")]:
    _spell(_a, _b)


_NUM = {"two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
        "ten": "10"}                       # "one" is excluded (pronoun: "no one", "one of")
_NUM_REV = {v: k for k, v in _NUM.items()}
_NOT_NUM_PREV = {"first", "second", "third", "top", "step", "page", "section", "chapter", "figure", "fig", "no"}


class MorphGenerator:
    name = "morph"

    def __init__(self, spelling=False, numerals=True):
        self.spelling = spelling
        self.numerals = numerals

    def _numeral(self, text, span):
        """'three pilot customers' <-> '3 pilot customers' (never at sentence start, never inside figures)."""
        a, b = span
        out = []
        for m in re.finditer(r"(?<![\w$.,%/-])([A-Za-z]+|\d{1,2})(?=\s+[A-Za-z])(?![\w.,%/-])", text[a:b]):
            tok = m.group(1)
            low = tok.lower()
            if low not in _NUM and tok not in _NUM_REV:
                continue
            s, e = a + m.start(1), a + m.end(1)
            if s == a:                                    # a sentence must not start with a digit
                continue
            prev = re.search(r"([A-Za-z$#]+)\s+$", text[a:s])
            if prev and prev.group(1).lower() in _NOT_NUM_PREV:
                continue
            if text[max(s - 1, 0):s] in ("$", "#", "-", "."):
                continue
            alt = _NUM_REV[tok] if tok in _NUM_REV else _NUM[low]
            out.append(Candidate(s, e, [text[s:e], alt], layer="morph"))
        return out

    def candidates(self, text, span):
        a, b = span
        words = [(m.start() + a, m.end() + a, m.group(0)) for m in WORD_RE.finditer(text[a:b])]
        out, i = (self._numeral(text, span) if self.numerals else []), 0
        while i < len(words):
            n = 0
            # 2-word phrases first, then single tokens
            if i + 1 < len(words) and text[words[i][1]:words[i + 1][0]] == " ":
                key2 = (words[i][2] + " " + words[i + 1][2]).lower()
                if key2 in _FWD or key2 in _REV:
                    n = 2
            if not n:
                k1 = words[i][2].lower()
                if k1 in _FWD or k1 in _REV or (self.spelling and k1 in _SPELL):
                    n = 1
            if not n:
                i += 1
                continue
            grp = words[i:i + n]
            s, e = grp[0][0], grp[-1][1]
            key = " ".join(w[2].lower() for w in grp)
            orig = text[s:e]
            nxt_ok = text[e:e + 1] == " " and text[e + 1:e + 2].isalpha()
            nxt_w = words[i + n][2].lower() if i + n < len(words) else ""
            i += n
            if text[max(s - 1, 0):s] in ("-", "$", "_", "'", "\u2019") or text[e:e + 1] in ("-", "_", "'", "\u2019"):
                continue
            if key in _FWD:                                   # expanded -> contracted
                if not nxt_ok:                                # "Yes, we are." must stay expanded
                    continue
                if key in ("we have", "they have") and not (nxt_w in _HAVE_NEXT or nxt_w.endswith(("ed", "en"))):
                    continue
                alt = _FWD[key]
            elif key in _REV:                                 # contracted -> expanded
                alt = _REV[key]
            elif self.spelling and key in _SPELL:
                alt = _SPELL[key]
            else:
                continue
            out.append(Candidate(s, e, [orig, apply_case(alt, orig)], layer="morph"))
        return out


# ------------------------------------------------------------------ order layer
# Items whose order carries no meaning.  Deliberately conservative: a sequence of actions ("plan and execute")
# would change meaning when swapped, so only plain nouns / adjectives are allowed.
_NEUTRAL = set("""cost costs risk risks quality speed price pricing time budget scope sales marketing finance operations
engineering design security privacy performance reliability growth revenue profit margin staff equipment training
support maintenance reporting analytics legal regulatory technical commercial financial operational customers
clients partners vendors suppliers employees managers investors regulators engineers scientists analysts designers
hiring retention testing delivery compliance governance logistics procurement infrastructure""".split())
_ADJ_SUFFIX = ("ive", "al", "ous", "ful", "ble", "ic", "ant", "ent")
_STOP = {"and", "or", "the", "for", "not", "are", "was", "has", "had", "but", "all"}


def _item_ok(w):
    w = w.lower()
    return w not in _STOP and (w in _NEUTRAL or (len(w) > 5 and w.endswith(_ADJ_SUFFIX)))


def _vowel(w):
    return w[:1].lower() in "aeiou"


_PAIR = re.compile(r"\b([A-Za-z]{3,})( and | or )([A-Za-z]{3,})\b")
_LIST = re.compile(r"\b([A-Za-z]{3,}), ([A-Za-z]{3,}),? (?:and|or) ([A-Za-z]{3,})\b")


class OrderGenerator:
    name = "order"

    @staticmethod
    def _prev_word(text, pos, floor):
        m = re.search(r"([A-Za-z]+)\s+$", text[floor:pos])
        return m.group(1).lower() if m else None

    @staticmethod
    def _case_ok(first, others, at_start):
        if any(w[:1].isupper() for w in others):
            return False                     # proper noun / acronym inside the span
        return not first[:1].isupper() or at_start

    def _swap(self, x, y, sep, at_start):
        if at_start and x[:1].isupper():
            return [f"{x}{sep}{y}", f"{y[:1].upper() + y[1:]}{sep}{x[:1].lower() + x[1:]}"]
        return [f"{x}{sep}{y}", f"{y}{sep}{x}"]

    def candidates(self, text, span):
        a, b = span
        sent = text[a:b]
        out = []
        for m in _PAIR.finditer(sent):
            x, sep, y = m.group(1), m.group(2), m.group(3)
            s, e = a + m.start(), a + m.end()
            if not (_item_ok(x) and _item_ok(y)):
                continue
            if not self._case_ok(x, [y], m.start() == 0) or y.isupper():
                continue
            if text[max(s - 1, 0):s] in ("-", "_") or text[e:e + 1] in ("-", "_"):
                continue
            prev = self._prev_word(text, s, a)
            opts = self._swap(x, y, sep, m.start() == 0)
            if prev in ("a", "an") and _vowel(opts[0]) != _vowel(opts[1]):
                continue
            out.append(Candidate(s, e, opts, layer="order"))
        for m in _LIST.finditer(sent):
            x, y, z = m.group(1), m.group(2), m.group(3)
            if not (_item_ok(x) and _item_ok(y) and _item_ok(z)):
                continue
            if not self._case_ok(x, [y, z], m.start() == 0):
                continue
            s, e = a + m.start(1), a + m.end(2)           # span "x, y"
            prev = self._prev_word(text, s, a)
            opts = self._swap(x, y, ", ", m.start() == 0)
            if prev in ("a", "an") and _vowel(opts[0]) != _vowel(opts[1]):
                continue
            out.append(Candidate(s, e, opts, layer="order"))
        return out

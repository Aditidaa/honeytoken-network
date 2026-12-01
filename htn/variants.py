"""Variant generators: find word/phrase slots that can be swapped without
changing meaning.  Two generators share one interface:

  LexiconGenerator  offline, rule based, context-guarded
  LLMGenerator      asks an LLM for meaning-preserving rewrites of each
                    sentence and diffs them to extract small swappable spans
"""
import difflib
import json
import os
import re
import urllib.request
from dataclasses import dataclass, field

from . import config
from .lexicon import DET, LEX, NOT_NEXT, VERB_CTX
from .privacy import mask_sensitive, restore_sensitive
from .textutil import WORD_RE


@dataclass
class Candidate:
    start: int
    end: int
    options: list = field(default_factory=list)   # options[0] is the original text
    sentence: int = 0
    layer: str = "lexical"                         # lexical | morph | order


def apply_case(alt: str, orig: str) -> str:
    if len(orig) > 1 and orig.isupper():
        return alt.upper()
    if orig[:1].isupper():
        return alt[:1].upper() + alt[1:]
    return alt


def _vowel(w: str) -> bool:
    return w[:1].lower() in "aeiou"


def _ctx_ok(ctx, prev):
    if ctx == "V":
        return prev in VERB_CTX
    if ctx == "S":
        return prev is not None and prev not in DET
    if ctx == "N":
        return prev in DET
    return True


class LexiconGenerator:
    name = "lexicon"

    def candidates(self, text, span):
        a, b = span
        words = [(m.start() + a, m.end() + a, m.group(0)) for m in WORD_RE.finditer(text[a:b])]
        out, i = [], 0
        while i < len(words):
            hit = None
            for n in (3, 2, 1):
                if i + n > len(words):
                    continue
                grp = words[i:i + n]
                if any(text[grp[k][1]:grp[k + 1][0]] != " " for k in range(n - 1)):
                    continue
                key = " ".join(w[2].lower() for w in grp)
                if key in LEX:
                    hit = (n, key, grp)
                    break
            if not hit:
                i += 1
                continue
            n, key, grp = hit
            s, e = grp[0][0], grp[-1][1]
            prev = words[i - 1][2].lower() if i > 0 else None
            nxt = words[i + n][2].lower() if i + n < len(words) else None
            ctx, alts = LEX[key]
            i += n
            if text[max(s - 1, 0):s] in ("-", "$", "_") or text[e:e + 1] in ("-", "_"):
                continue
            if not _ctx_ok(ctx, prev) or (nxt in NOT_NEXT.get(key, ())):
                continue
            orig = text[s:e]
            opts = [orig] + [apply_case(x, orig) for x in alts]
            if prev in ("a", "an"):
                opts = [opts[0]] + [o for o in opts[1:] if _vowel(o) == _vowel(orig)]
            if len(opts) >= 2:
                out.append(Candidate(s, e, opts[:config.MAX_POOL]))
        return out


_TOK = re.compile(r"\w+(?:'\w+)?|[^\w\s]")


class LLMGenerator:
    """Uses the Anthropic Messages API (set ANTHROPIC_API_KEY). Any failure
    returns no candidates so the caller can fall back to the lexicon."""
    name = "llm"

    def __init__(self, api_key=None, model=None, n_alternatives=3):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self.model = model or config.ANTHROPIC_MODEL
        self.n = n_alternatives
        self.cache = {}

    @property
    def available(self):
        return bool(self.api_key)

    def _prompt(self, sentence):
        return (
            f"Rewrite the sentence below {self.n} different ways. Each rewrite must keep EXACTLY the "
            "same meaning, tone and facts, and differ from the original only by replacing one or two "
            "words or short phrases (max 3 words) with natural equivalents. Do not touch numbers, "
            "names, punctuation or [[HT:...]] markers. Return ONLY a JSON array of strings.\n\n"
            f"Sentence: {sentence}")

    def _complete(self, prompt):
        """Provider call -> raw text. Overridden by GeminiGenerator."""
        body = json.dumps({"model": self.model, "max_tokens": 600,
                           "messages": [{"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages", data=body,
            headers={"content-type": "application/json", "x-api-key": self.api_key,
                     "anthropic-version": "2023-06-01"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return "".join(c.get("text", "") for c in json.loads(r.read())["content"])

    def _rewrite(self, sentence):
        if sentence in self.cache:
            return self.cache[sentence]
        try:
            masked, repl = mask_sensitive(sentence)      # identifiers never leave the machine
            txt = self._complete(self._prompt(masked))
            arr = json.loads(txt[txt.index("["): txt.rindex("]") + 1])
            res = [restore_sensitive(x, repl) for x in arr if isinstance(x, str)]
        except Exception:
            res = []
        self.cache[sentence] = res
        return res

    def candidates(self, text, span):
        if not self.available:
            return []
        a, b = span
        sent = text[a:b]
        o_tok = [(m.start(), m.end(), m.group(0)) for m in _TOK.finditer(sent)]
        pools = {}
        for alt in self._rewrite(sent):
            n_tok = [(m.start(), m.end(), m.group(0)) for m in _TOK.finditer(alt)]
            sm = difflib.SequenceMatcher(
                None, [t[2].lower() for t in o_tok], [t[2].lower() for t in n_tok], autojunk=False)
            for tag, i1, i2, j1, j2 in sm.get_opcodes():
                if tag != "replace" or i2 - i1 > 3 or j2 - j1 > 3:
                    continue
                o_txt = sent[o_tok[i1][0]:o_tok[i2 - 1][1]]
                n_txt = alt[n_tok[j1][0]:n_tok[j2 - 1][1]]
                if not re.fullmatch(r"[A-Za-z' ]+", o_txt) or not re.fullmatch(r"[A-Za-z' ]+", n_txt):
                    continue
                key = (o_tok[i1][0] + a, o_tok[i2 - 1][1] + a)
                pool = pools.setdefault(key, [o_txt])
                if n_txt not in pool:
                    pool.append(n_txt)
        return [Candidate(s, e, p[:config.MAX_POOL]) for (s, e), p in pools.items() if len(p) >= 2]


class GeminiGenerator(LLMGenerator):
    """Same pipeline, Google Gemini REST API (set GEMINI_API_KEY, optional GEMINI_MODEL)."""
    name = "gemini"

    def __init__(self, api_key=None, model=None, n_alternatives=3):
        super().__init__(api_key or os.environ.get("GEMINI_API_KEY"),
                         model or os.environ.get("GEMINI_MODEL", "gemini-2.0-flash"), n_alternatives)

    def _complete(self, prompt):
        url = ("https://generativelanguage.googleapis.com/v1beta/models/"
               f"{self.model}:generateContent")
        body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
        req = urllib.request.Request(url, data=body, headers={
            "content-type": "application/json", "x-goog-api-key": self.api_key})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read())
        return "".join(p.get("text", "") for c in data["candidates"][:1]
                       for p in c["content"]["parts"])


class CombinedGenerator:
    """LLM candidates first (context-specific, hard to reverse), lexicon as fallback."""
    name = "combined"

    def __init__(self, *gens):
        self.gens = gens

    def candidates(self, text, span):
        out = []
        for g in self.gens:
            out.extend(g.candidates(text, span))
        return out


def default_generator():
    """Gemini if GEMINI_API_KEY, else Anthropic if ANTHROPIC_API_KEY, always with the offline lexicon as fallback."""
    gens = []
    for g in (GeminiGenerator(), LLMGenerator()):
        if g.available:
            gens.append(g)
    base = gens + [LexiconGenerator()]
    if config.LAYERS_ENABLED:
        from .layers import MorphGenerator, OrderGenerator      # local import: layers imports Candidate
        base += [MorphGenerator(spelling=config.MORPH_SPELLING, numerals=config.MORPH_NUMERALS), OrderGenerator()]
    return CombinedGenerator(*base) if len(base) > 1 else base[0]

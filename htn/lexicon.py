"""Context-guarded synonym lexicon (offline fallback generator).

Each entry: (ctx, symmetric, words...)
  ctx: ""  safe anywhere
       "V" verb base form  -> previous word must be a modal/infinitive/pronoun
       "S" 3rd-person -s   -> previous word must not be a determiner
       "N" ambiguous noun  -> previous word must be a determiner
  symmetric: True  -> every member can be the original word
             False -> only the first word triggers a swap
"""
VERB_CTX = {"to", "will", "can", "may", "might", "must", "should", "would", "could",
            "shall", "we", "they", "you", "i", "not", "and", "or", "also", "then", "who"}
DET = {"the", "a", "an", "our", "this", "that", "these", "those", "their", "its", "each",
       "every", "his", "her", "my", "your", "any", "no", "some", "one"}

_G = [
    # verbs, base form
    ("V", True, "use", "utilize"), ("V", True, "help", "assist"),
    ("V", True, "show", "demonstrate"), ("V", True, "start", "begin", "commence"),
    ("V", True, "buy", "purchase", "acquire"), ("V", True, "need", "require"),
    ("V", True, "reduce", "decrease", "lower"), ("V", True, "improve", "enhance", "strengthen"),
    ("V", True, "launch", "introduce", "unveil"), ("V", True, "expect", "anticipate"),
    ("V", True, "finish", "complete"), ("V", True, "choose", "select"),
    ("V", True, "check", "verify"), ("V", True, "allow", "permit"),
    ("V", True, "try", "attempt"), ("V", False, "provide", "offer"),
    ("V", False, "create", "build"),
    # verbs, 3rd person
    ("S", True, "uses", "utilizes"), ("S", True, "helps", "assists"),
    ("S", True, "shows", "demonstrates"), ("S", True, "starts", "begins"),
    ("S", True, "buys", "purchases"), ("S", True, "needs", "requires"),
    ("S", True, "reduces", "decreases", "lowers"), ("S", True, "improves", "enhances"),
    ("S", True, "expects", "anticipates"), ("S", True, "finishes", "completes"),
    ("S", True, "chooses", "selects"), ("S", True, "allows", "permits"),
    ("S", True, "tries", "attempts"), ("S", False, "provides", "offers"),
    ("S", False, "creates", "builds"),
    # past forms / participles
    ("", True, "helped", "assisted"), ("", True, "showed", "demonstrated"),
    ("", True, "bought", "purchased", "acquired"), ("", True, "needed", "required"),
    ("", True, "reduced", "decreased", "lowered"), ("", True, "improved", "enhanced"),
    ("", True, "launched", "introduced", "unveiled"), ("", True, "expected", "anticipated"),
    ("", True, "completed", "finished"), ("", True, "chose", "selected"),
    ("", True, "allowed", "permitted"), ("", True, "tried", "attempted"),
    ("", True, "provided", "offered"), ("", False, "created", "developed"),
    ("", False, "used", "utilized"),
    # -ing
    ("", True, "using", "utilizing"), ("", True, "helping", "assisting"),
    ("", True, "showing", "demonstrating"), ("", True, "reducing", "decreasing", "lowering"),
    ("", True, "improving", "enhancing", "strengthening"), ("", True, "providing", "offering"),
    ("", True, "allowing", "permitting"), ("", True, "expecting", "anticipating"),
    # adjectives / adverbs
    ("", True, "big", "large", "sizable"), ("", True, "important", "crucial", "essential", "vital"),
    ("", True, "quick", "fast", "rapid"), ("", True, "quickly", "rapidly", "swiftly"),
    ("", True, "many", "numerous"), ("", True, "main", "primary", "principal"),
    ("", True, "significant", "considerable", "substantial"),
    ("", True, "significantly", "considerably", "substantially"),
    ("", True, "mainly", "primarily", "chiefly"), ("", True, "currently", "presently"),
    ("", True, "almost", "nearly"), ("", True, "approximately", "roughly"),
    ("", True, "strong", "robust"), ("", True, "difficult", "challenging"),
    ("", True, "suitable", "appropriate"), ("", True, "sufficient", "adequate"),
    ("", True, "several", "multiple"),
    # connectives / phrases
    ("", True, "however", "nevertheless", "nonetheless"),
    ("", True, "therefore", "consequently", "thus"),
    ("", True, "moreover", "furthermore", "additionally"),
    ("", True, "in order to", "so as to"), ("", True, "as well as", "along with"),
    ("", True, "prior to", "before"), ("", True, "regarding", "concerning"),
    ("", True, "in addition to", "besides"), ("", True, "due to", "owing to"),
    # nouns
    ("", True, "goal", "objective"), ("", True, "goals", "objectives"),
    ("", True, "customer", "client"), ("", True, "customers", "clients"),
    ("", False, "company", "firm"), ("", False, "companies", "firms"),
    ("N", True, "plan", "strategy"), ("N", True, "plans", "strategies"),
    ("N", True, "challenge", "difficulty"), ("", True, "challenges", "difficulties"),
    ("", True, "timeline", "schedule"), ("", True, "growth", "expansion"),
    ("N", True, "approach", "method"),
]

NOT_NEXT = {"used": {"to"}, "plan": {"to"}}

# word/phrase (lowercase) -> (ctx, [alternatives])
LEX = {}
for ctx, sym, *words in _G:
    for i, w in enumerate(words):
        if i > 0 and not sym:
            break
        LEX.setdefault(w, (ctx, [x for x in words if x != w]))

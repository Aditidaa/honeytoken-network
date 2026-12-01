import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("HTN_DATA_DIR", BASE_DIR / "data"))
DB_PATH = Path(os.environ.get("HTN_DB_PATH", DATA_DIR / "htn.db"))

CANARY_BASE_URL = os.environ.get("HTN_CANARY_BASE_URL", "http://localhost:8000")
CANARY_DOMAIN = os.environ.get("HTN_CANARY_DOMAIN", "canary.example.com")

FALSE_ACCUSATION_RATE = float(os.environ.get("HTN_FALSE_ACCUSATION_RATE", "0.001"))
P_CUTOFF = 0.05            # Tardos bias cut-off t: p in [t, 1-t]
NOISE_EPS = 0.05           # per-slot noise for likelihood model
MAX_SLOTS_PER_SENTENCE = 3
MIN_OBSERVED = 3           # minimum readable slots before any verdict
TAMPER_DEACTIVATE_AT = 2   # slot is retired after this many tamper sightings
MAX_POOL = 4
LIKELY_P = 0.05            # v2: 'likely' tier also needs this FAMILY-WISE p (Bonferroni over recipients x layer subsets)
LIKELY_Z = 3.0             # minimum z for the weaker 'likely' tier

# ---- v2: multi-layer fingerprint ------------------------------------------
LAYERS_ENABLED = os.environ.get("HTN_LAYERS", "1") == "1"   # add morph + order layers to the default generator
LAYER_QUOTA = {"morph": 1, "order": 1}  # extra slots per sentence for each non-lexical layer
MIN_LAYER_SLOTS = 4        # a layer needs this many readable slots to be scanned on its own
LAYER_DECOUPLE_SD = 2.5    # layer is "compromised" if its z is this many SD below a true leaker's expectation
MORPH_NUMERALS = os.environ.get("HTN_MORPH_NUMERALS", "1") == "1"  # "three" <-> "3"
MORPH_SPELLING = os.environ.get("HTN_MORPH_SPELLING", "0") == "1"  # US/UK spelling pairs (off: mixes spellings)
STORE_COPIES = os.environ.get("HTN_STORE_COPIES", "0") == "1"      # keep per-recipient text? default NO (recomputed from key)

ANTHROPIC_MODEL = os.environ.get("HTN_LLM_MODEL", "claude-sonnet-5-5")


def load_secret_key() -> bytes:
    """Master HMAC key. Env var wins; otherwise a key file is created once."""
    env = os.environ.get("HTN_SECRET_KEY")
    if env:
        return env.encode()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    kf = DATA_DIR / "secret.key"
    if not kf.exists():
        kf.write_text(secrets.token_hex(32))
        try:
            kf.chmod(0o600)
        except OSError:
            pass
    return kf.read_text().strip().encode()

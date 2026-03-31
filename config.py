# config.py
import os

# ─── Base Directory ───────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ─── Target Settings (override via environment variables) ─────────────────────
LHOST           = os.environ.get("LHOST", "10.1.105.105")
LPORT           = int(os.environ.get("LPORT", 4444))
LITTERBOX_API   = os.environ.get("LITTERBOX_API", "http://172.16.80.128:1337")

# ─── Flask Settings ───────────────────────────────────────────────────────────
FLASK_HOST      = os.environ.get("FLASK_HOST", "0.0.0.0")
FLASK_PORT      = int(os.environ.get("FLASK_PORT", 5000))
FLASK_DEBUG     = os.environ.get("FLASK_DEBUG", "false").lower() == "true"

# ─── RL Settings ──────────────────────────────────────────────────────────────
LOADERS = [
    "mokingjay",
    "apc",
    "earlybird",
    "original",
    "classic_code_injection_api_obfuscation",
]

CERTIFICATES = [
    "microsoft", "adobe", "apple", "oracle",
    "google",    "mozilla", "intel",  "ibm",
]

XOR_KEYS = list(range(1, 255))

# ─── Training Defaults ────────────────────────────────────────────────────────
EPISODES        = int(os.environ.get("EPISODES", 7))
MAX_STEPS       = int(os.environ.get("MAX_STEPS", 30))
EXPLORATION_RATE = float(os.environ.get("EXPLORATION_RATE", 0.3))
LEARNING_RATE   = float(os.environ.get("LEARNING_RATE", 0.1))

# ─── Paths (all relative to BASE_DIR so nothing lands in /tmp) ────────────────
LOADERS_DIR         = os.path.join(BASE_DIR, "loaders")
OUTPUTS_DIR         = os.path.join(BASE_DIR, "outputs")
MODELS_DIR          = os.path.join(OUTPUTS_DIR, "models")
BEST_PAYLOADS_DIR   = os.path.join(OUTPUTS_DIR, "best_payloads")
HISTORY_DIR         = os.path.join(OUTPUTS_DIR, "history")
GENERATED_DIR       = os.path.join(OUTPUTS_DIR, "generated_payloads")   # per-request EXEs
WORKDIR             = os.path.join(OUTPUTS_DIR, "workdir")               # replaces /tmp

# Ensure all output dirs exist at import time
for _d in [MODELS_DIR, BEST_PAYLOADS_DIR, HISTORY_DIR, GENERATED_DIR, WORKDIR]:
    os.makedirs(_d, exist_ok=True)

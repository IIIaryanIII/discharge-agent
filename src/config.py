import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# ── Active API provider: "gemini" or "groq" ──────────────────────────────────
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini")

# Gemini API credentials
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# Gemini model variant to use for all LLM calls
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# ── Groq credentials (uncomment and set LLM_PROVIDER=groq to switch) ─────────
# GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
# GROQ_MODEL   = os.getenv("GROQ_MODEL", "llama3-70b-8192")
# Other good Groq model options:
#   "llama-3.1-70b-versatile"
#   "mixtral-8x7b-32768"
#   "gemma2-9b-it"
# ─────────────────────────────────────────────────────────────────────────────

# Maximum number of reasoning steps before the agent is force-stopped
MAX_STEPS = 25

# Maximum number of times to retry a failed LLM call
MAX_RETRIES = 3

# Minimum back-off wait (seconds) between retries
RETRY_WAIT_MIN = 1

# Maximum back-off wait (seconds) between retries
RETRY_WAIT_MAX = 8

# Root directory where per-patient PDF folders are stored
DATA_DIR = Path("data/patients")

# Root directory for all generated discharge summaries
OUTPUT_DIR = Path("outputs")

# Directory for LLM response caching to avoid redundant API calls
CACHE_DIR = Path("outputs/_cache")

# Logging verbosity for the application
LOG_LEVEL = "INFO"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
CACHE_DIR.mkdir(parents=True, exist_ok=True)

import json
import logging
import re

import tenacity
from tenacity import stop_after_attempt, wait_exponential

from src.config import (
    LLM_PROVIDER,
    GEMINI_API_KEY,
    GEMINI_MODEL,
    MAX_RETRIES,
    RETRY_WAIT_MAX,
    RETRY_WAIT_MIN,
)

logger = logging.getLogger(__name__)

# ── Matches optional leading/trailing whitespace around a ```json ... ``` fence
_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)

# ── Matches the first top-level {...} block in a string
_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


# ── Provider: Gemini ──────────────────────────────────────────────────────────
import google.genai
_gemini_client = google.genai.Client(api_key=GEMINI_API_KEY)

def _call_gemini(prompt: str) -> str:
    response = _gemini_client.models.generate_content(
        model=GEMINI_MODEL, contents=prompt
    )
    return response.text or ""


# ── Provider: Groq ────────────────────────────────────────────────────────────
# To switch to Groq:
#   1. pip install groq  (already in requirements.txt)
#   2. Set LLM_PROVIDER=groq in your .env
#   3. Set GROQ_API_KEY=your_key_here in your .env
#   4. Optionally set GROQ_MODEL=llama3-70b-8192 (or another model)
#
# from groq import Groq
# from src.config import GROQ_API_KEY, GROQ_MODEL
# _groq_client = Groq(api_key=GROQ_API_KEY)

# def _call_groq(prompt: str) -> str:
#     response = _groq_client.chat.completions.create(
#         model=GROQ_MODEL,
#         messages=[{"role": "user", "content": prompt}],
#         temperature=0.2,
#     )
#     return response.choices[0].message.content or ""
# ─────────────────────────────────────────────────────────────────────────────


def _call_provider(prompt: str) -> str:
    """Route the prompt to whichever provider is active."""
    if LLM_PROVIDER == "groq":
        # Uncomment the Groq block above, then replace this line:
        # return _call_groq(prompt)
        raise RuntimeError(
            "Groq provider selected but not yet enabled. "
            "Uncomment the Groq block in src/llm.py and set GROQ_API_KEY in .env."
        )
    return _call_gemini(prompt)


def call_llm(prompt: str, expect_json: bool = False) -> str:
    """Call the active LLM provider with automatic retry and optional JSON fence stripping."""

    @tenacity.retry(
        stop=stop_after_attempt(MAX_RETRIES),
        wait=wait_exponential(min=RETRY_WAIT_MIN, max=RETRY_WAIT_MAX),
        reraise=True,
    )
    def _call() -> str:
        text = _call_provider(prompt)

        if expect_json:
            fence_match = _CODE_FENCE_RE.search(text)
            if fence_match:
                text = fence_match.group(1)

        logger.debug("PROMPT[:120]: %s", prompt[:120])
        logger.debug("RESPONSE[:120]: %s", text[:120])
        return text

    try:
        return _call()
    except Exception as exc:
        logger.error("LLM call failed after %d retries: %s", MAX_RETRIES, exc)
        return '{"error": "llm_failed"}' if expect_json else ""


def parse_json(raw: str) -> dict:
    """Parse a JSON string, falling back to extracting the first {...} block."""
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        pass

    block_match = _JSON_BLOCK_RE.search(raw)
    if block_match:
        try:
            return json.loads(block_match.group(0))
        except (json.JSONDecodeError, TypeError):
            pass

    return {"error": "parse_failed", "raw": raw[:200]}

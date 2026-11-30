"""
Google AI (Gemini API) client. Everything uses Gemini 3.1 Flash Lite (free: 500
requests/day, answers in ~1-2 s):
  - reading websites in Analyze        (1 request per company)
  - filtering company-finder results   (1 request per search)
  - Dashboard insights                 (1 request per Dashboard view)
Gemma 4 31B (free: 14,400/day, 16k tokens/min) is only a backup for when Gemini's
daily allowance is used up; it is often slow or busy on the free tier.

Needs GEMINI_API_KEY in backend/.env. Without it every call returns None and the
app keeps using its non-AI methods. Model names can be changed in .env with
GEMINI_READER_MODEL and GEMMA_MODEL.

Free-tier limits are respected here:
  - Gemini's daily allowance is counted in backend/.llm_usage.json (resets at
    midnight Pacific time, like Google's quota). When it is used up, calls fall
    back to Gemma (or the app's non-AI methods if Gemma is busy too).
  - Gemma's tokens-per-minute limit is tracked; a call that would go over waits a
    little, or is skipped if the wait would be too long.
"""

import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import requests
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")
logger = logging.getLogger(__name__)

API_BASE = "https://generativelanguage.googleapis.com/v1beta"
USAGE_FILE = BACKEND_DIR / ".llm_usage.json"

READER_MODEL = os.getenv("GEMINI_READER_MODEL", "gemini-3.1-flash-lite")
READER_DAILY_LIMIT = int(os.getenv("GEMINI_READER_DAILY_LIMIT", "500"))
GEMMA_MODEL_HINT = os.getenv("GEMMA_MODEL", "")          # exact id, or found automatically
GEMMA_TOKENS_PER_MINUTE = int(os.getenv("GEMMA_TOKENS_PER_MINUTE", "16000"))

_lock = threading.Lock()


def api_key() -> str:
    return os.getenv("GEMINI_API_KEY", "").strip()


def available() -> bool:
    return bool(api_key())


def estimate_tokens(text: str) -> int:
    return len(text) // 4 + 1


# ------------------------------------------------------------------ #
# Daily allowance for the Gemini reader (Google resets at midnight Pacific)
# ------------------------------------------------------------------ #
def _pacific_today() -> str:
    # Pacific time without extra packages: UTC-8 (close enough for a daily counter)
    return (datetime.now(timezone.utc) - timedelta(hours=8)).strftime("%Y-%m-%d")


def _load_usage() -> dict:
    try:
        data = json.loads(USAGE_FILE.read_text())
        if data.get("day") == _pacific_today():
            return data
    except Exception:
        pass
    return {"day": _pacific_today(), "reader_requests": 0, "reader_exhausted": False}


def _save_usage(data: dict):
    try:
        USAGE_FILE.write_text(json.dumps(data))
    except Exception:
        pass


def reader_requests_left() -> int:
    with _lock:
        usage = _load_usage()
        if usage.get("reader_exhausted"):
            return 0
        return max(READER_DAILY_LIMIT - usage.get("reader_requests", 0), 0)


def _take_reader_request() -> bool:
    with _lock:
        usage = _load_usage()
        if usage.get("reader_exhausted") or usage.get("reader_requests", 0) >= READER_DAILY_LIMIT:
            return False
        usage["reader_requests"] = usage.get("reader_requests", 0) + 1
        _save_usage(usage)
        return True


def _refund_reader_request():
    """The request failed before Google counted it (e.g. wrong model, server busy)."""
    with _lock:
        usage = _load_usage()
        usage["reader_requests"] = max(usage.get("reader_requests", 0) - 1, 0)
        _save_usage(usage)


def _mark_reader_exhausted():
    with _lock:
        usage = _load_usage()
        usage["reader_exhausted"] = True
        _save_usage(usage)


# ------------------------------------------------------------------ #
# Gemma tokens-per-minute budget
# ------------------------------------------------------------------ #
_gemma_window: list = []   # [(timestamp, tokens)]


def _wait_for_gemma_budget(tokens: int, max_wait: float) -> bool:
    """Wait until `tokens` fit in the last-60-seconds budget. False if that would take too long."""
    deadline = time.monotonic() + max_wait
    while True:
        with _lock:
            now = time.monotonic()
            while _gemma_window and now - _gemma_window[0][0] > 60:
                _gemma_window.pop(0)
            used = sum(t for _, t in _gemma_window)
            if used + tokens <= GEMMA_TOKENS_PER_MINUTE or not _gemma_window:
                _gemma_window.append((now, tokens))
                return True
            wait = 60 - (now - _gemma_window[0][0]) + 0.5
        if time.monotonic() + wait > deadline:
            return False
        time.sleep(min(wait, 5))


_gemma_model_cache: Optional[str] = None


def gemma_model() -> Optional[str]:
    """The Gemma 4 31B model id offered to this key (looked up once)."""
    global _gemma_model_cache
    if GEMMA_MODEL_HINT:
        return GEMMA_MODEL_HINT
    if _gemma_model_cache:
        return _gemma_model_cache
    try:
        resp = requests.get(f"{API_BASE}/models", params={"key": api_key(), "pageSize": 200}, timeout=15)
        names = [m["name"].removeprefix("models/") for m in resp.json().get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
        gemma = [n for n in names if n.startswith("gemma")]
        # Prefer Gemma 4, biggest first (31B, then 26B), else the newest Gemma
        for pattern in (r"gemma-4.*31b", r"gemma-4.*26b", r"gemma-4", r"gemma-3.*27b", r"gemma"):
            match = sorted([n for n in gemma if re.search(pattern, n)], reverse=True)
            if match:
                _gemma_model_cache = match[0]
                logger.info(f"Using Gemma model: {_gemma_model_cache}")
                return _gemma_model_cache
    except Exception as e:
        logger.warning(f"Could not list Gemini API models: {e}")
    return None


# ------------------------------------------------------------------ #
# Calling the model
# ------------------------------------------------------------------ #
class LLMError(Exception):
    pass


def _generate(model: str, prompt: str, json_mode: bool, max_output_tokens: int, timeout: int,
              retries: int = 2) -> str:
    """Call the model; retries when Google says it's busy (503) or briefly overloaded."""
    for attempt in range(retries + 1):
        try:
            return _generate_once(model, prompt, json_mode, max_output_tokens, timeout)
        except LLMError as e:
            busy = str(e).startswith(("error 503", "error 500", "error 502", "error 504"))
            if not busy or attempt == retries:
                raise
            time.sleep(3 * (attempt + 1))


def _generate_once(model: str, prompt: str, json_mode: bool, max_output_tokens: int, timeout: int) -> str:
    body: dict = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": max_output_tokens},
    }
    if json_mode and not model.startswith("gemma"):        # Gemma doesn't support JSON mode
        body["generationConfig"]["responseMimeType"] = "application/json"
    if model.startswith("gemini-3"):
        # Gemini 3 "thinks" before answering by default: 30-50 s instead of ~1 s,
        # with the same answers for extraction work
        body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": "minimal"}
    resp = requests.post(f"{API_BASE}/models/{model}:generateContent",
                         params={"key": api_key()}, json=body, timeout=timeout)
    if resp.status_code == 429:
        raise LLMError(f"rate limit: {resp.text[:300]}")
    if resp.status_code != 200:
        raise LLMError(f"error {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    try:
        parts = data["candidates"][0]["content"]["parts"]
        # Some models return a "thought" part first: keep only the answer text
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))
    except (KeyError, IndexError):
        raise LLMError(f"empty answer: {str(data)[:300]}")


def parse_json(text: str) -> Any:
    """JSON from a model answer, tolerating ```json fences or text around it."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        match = re.search(r"(\{.*\}|\[.*\])", text, re.S)
        if match:
            return json.loads(match.group(1))
        raise


def ask_reader(prompt: str, max_output_tokens: int = 4096, timeout: int = 60, retries: int = 2) -> Optional[Any]:
    """Gemini Flash Lite (READER_MODEL), counted against the daily allowance. None if not possible."""
    if not available() or not _take_reader_request():
        return None
    try:
        return parse_json(_generate(READER_MODEL, prompt, True, max_output_tokens, timeout=timeout, retries=retries))
    except LLMError as e:
        if "rate limit" in str(e) and re.search(r"per.?day|PerDay|daily", str(e), re.I):
            _mark_reader_exhausted()
        elif not str(e).startswith("rate limit"):
            _refund_reader_request()      # not counted by Google: don't count it here either
        logger.warning(f"Gemini reader failed: {e}")
    except Exception as e:
        logger.warning(f"Gemini reader answer could not be read: {e}")
    return None


def ask_ai(prompt: str, max_output_tokens: int = 2048, max_wait: float = 20,
           timeout: int = 60, quick: bool = False) -> Optional[Any]:
    """Gemini Flash Lite first; Gemma only if Gemini's daily allowance is used up or it fails.
    quick=True: one try within `timeout` seconds and no Gemma backup (for steps the user waits on).
    None if no answer."""
    if not available():
        return None
    answer = ask_reader(prompt, max_output_tokens, timeout=timeout, retries=0 if quick else 2)
    if answer is None and not quick:
        logger.info("Gemini unavailable; trying Gemma for this step")
        answer = _ask_gemma_only(prompt, max_output_tokens, max_wait)
    return answer


def _ask_gemma_only(prompt: str, max_output_tokens: int, max_wait: float) -> Optional[Any]:
    model = gemma_model()
    if not model:
        return None
    if not _wait_for_gemma_budget(estimate_tokens(prompt) + max_output_tokens // 2, max_wait):
        logger.info("Gemma per-minute budget full; skipping this AI step")
        return None
    try:
        # One quick retry only: Gemma is a backup and is often busy on the free tier
        return parse_json(_generate(model, prompt, True, max_output_tokens, timeout=60, retries=1))
    except LLMError as e:
        logger.warning(f"Gemma failed: {e}")
    except Exception as e:
        logger.warning(f"Gemma answer could not be read: {e}")
    return None

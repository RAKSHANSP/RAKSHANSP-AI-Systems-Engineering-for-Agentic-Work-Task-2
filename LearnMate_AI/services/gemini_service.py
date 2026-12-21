"""Google Gemini API service using the official `google-genai` Python SDK."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from prompts.prompt_templates import MASTER_SYSTEM_INSTRUCTION
from utils.helpers import make_cache_key, strip_markdown_code_fence

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "gemini-3.5-flash-lite"

# Simple process-level response cache (key -> (timestamp, response_text))
_RESPONSE_CACHE: dict[str, tuple[float, str]] = {}
_CACHE_TTL_SECONDS = 1800  # 30 minutes
_CACHE_MAX_ENTRIES = 128


def reload_env() -> None:
    """Load or reload environment variables from the project's .env file."""
    env_path = PROJECT_ROOT / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=True)
    else:
        load_dotenv(override=False)


reload_env()


class GeminiServiceError(Exception):
    """Structured user-friendly error raised by GeminiService."""

    def __init__(self, message: str, category: str = "unknown") -> None:
        super().__init__(message)
        self.message = message
        self.category = category


def get_configured_api_key() -> str:
    """Return the configured Gemini API key (never displayed raw in the UI)."""
    return (os.getenv("GEMINI_API_KEY") or "").strip()


def get_configured_model() -> str:
    """Return the configured Gemini model name from environment variables."""
    model = (os.getenv("GEMINI_MODEL") or "").strip()
    return model or DEFAULT_MODEL


def is_api_configured() -> bool:
    """Check whether a non-placeholder API key is configured."""
    key = get_configured_api_key()
    return bool(key) and key != "your_gemini_api_key"


def clear_response_cache() -> int:
    """Clear cached Gemini responses and return the number of removed entries."""
    count = len(_RESPONSE_CACHE)
    _RESPONSE_CACHE.clear()
    return count


def get_cache_size() -> int:
    """Return current number of cached responses."""
    return len(_RESPONSE_CACHE)


def _classify_and_wrap_error(exc: Exception, model_name: str) -> GeminiServiceError:
    """Map SDK/network exceptions into clear, student-friendly messages."""
    raw = str(exc)
    low = raw.lower()

    if any(tok in low for tok in ("api_key_invalid", "invalid api key", "api key not valid", "unauthenticated", "401")):
        return GeminiServiceError(
            "Your Gemini API key appears to be invalid or expired. "
            "Please check `GEMINI_API_KEY` in your `.env` file and restart LearnMate AI.",
            category="invalid_key",
        )
    if any(tok in low for tok in ("resource_exhausted", "quota", "rate limit", "429", "too many requests")):
        return GeminiServiceError(
            "Gemini API quota or rate limit was reached. Please wait a minute and try again, "
            "or check your quota in Google AI Studio.",
            category="quota_exceeded",
        )
    if any(tok in low for tok in ("not_found", "not found", "404", "is not supported", "model")):
        if "not found" in low or "404" in low or "not supported" in low or "unavailable" in low:
            return GeminiServiceError(
                f"The configured Gemini model `{model_name}` is unavailable for your API key. "
                "Update `GEMINI_MODEL` in `.env` (or check available models in Settings).",
                category="model_unavailable",
            )
    if any(tok in low for tok in ("connection", "timeout", "timed out", "dns", "network", "name resolution", "503", "unavailable")):
        return GeminiServiceError(
            "Could not reach the Gemini API due to a network or temporary service issue. "
            "Check your internet connection and try again.",
            category="network_error",
        )
    return GeminiServiceError(
        f"Gemini API request failed: {raw[:260]}",
        category="unknown",
    )


def _get_cached(key: str) -> str | None:
    entry = _RESPONSE_CACHE.get(key)
    if not entry:
        return None
    ts, val = entry
    if time.time() - ts > _CACHE_TTL_SECONDS:
        _RESPONSE_CACHE.pop(key, None)
        return None
    return val


def _set_cached(key: str, value: str) -> None:
    if len(_RESPONSE_CACHE) >= _CACHE_MAX_ENTRIES:
        oldest_key = min(_RESPONSE_CACHE.items(), key=lambda item: item[1][0])[0]
        _RESPONSE_CACHE.pop(oldest_key, None)
    _RESPONSE_CACHE[key] = (time.time(), value)


def _create_client() -> Any:
    """Create a configured `google.genai.Client` instance."""
    api_key = get_configured_api_key()
    if not api_key or api_key == "your_gemini_api_key":
        raise GeminiServiceError(
            "Gemini API key is not configured. Please add `GEMINI_API_KEY` to your `.env` file "
            "and check the Settings page.",
            category="missing_key",
        )
    try:
        from google import genai
    except ImportError as exc:
        raise GeminiServiceError(
            "The official `google-genai` SDK is not installed. Run `pip install google-genai`.",
            category="missing_sdk",
        ) from exc

    return genai.Client(api_key=api_key)


def generate_text(
    prompt: str,
    system_instruction: str = MASTER_SYSTEM_INSTRUCTION,
    temperature: float = 0.4,
    model_name: str | None = None,
    use_cache: bool = True,
    response_mime_type: str | None = None,
) -> str:
    """Generate text from Gemini using the official `google-genai` SDK."""
    if not (prompt or "").strip():
        raise GeminiServiceError("Prompt cannot be empty.", category="empty_prompt")

    active_model = (model_name or get_configured_model()).strip() or DEFAULT_MODEL
    cache_key = make_cache_key(
        active_model,
        system_instruction,
        prompt,
        f"{temperature:.2f}",
        response_mime_type or "text/plain",
    )
    if use_cache:
        cached = _get_cached(cache_key)
        if cached is not None:
            return cached

    client = _create_client()
    try:
        from google.genai import types

        config_kwargs: dict[str, Any] = {
            "system_instruction": system_instruction,
            "temperature": temperature,
        }
        if response_mime_type:
            config_kwargs["response_mime_type"] = response_mime_type

        response = client.models.generate_content(
            model=active_model,
            contents=prompt,
            config=types.GenerateContentConfig(**config_kwargs),
        )
    except GeminiServiceError:
        raise
    except Exception as exc:
        raise _classify_and_wrap_error(exc, active_model) from exc

    text = (getattr(response, "text", None) or "").strip()
    if not text:
        raise GeminiServiceError(
            "Gemini returned an empty response. Try rephrasing your request or selecting a smaller excerpt.",
            category="empty_response",
        )

    if use_cache:
        _set_cached(cache_key, text)
    return text


def generate_json(
    prompt: str,
    system_instruction: str = MASTER_SYSTEM_INSTRUCTION,
    temperature: float = 0.3,
    model_name: str | None = None,
    use_cache: bool = False,
) -> Any:
    """Generate and parse structured JSON from Gemini."""
    raw = generate_text(
        prompt=prompt,
        system_instruction=system_instruction,
        temperature=temperature,
        model_name=model_name,
        use_cache=use_cache,
        response_mime_type="application/json",
    )
    cleaned = strip_markdown_code_fence(raw)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Attempt one extraction from first '{' or '[' to last '}' or ']'
        start_obj = cleaned.find("{")
        start_arr = cleaned.find("[")
        candidates = [i for i in (start_obj, start_arr) if i != -1]
        if candidates:
            start = min(candidates)
            end_char = "}" if cleaned[start] == "{" else "]"
            end = cleaned.rfind(end_char)
            if end > start:
                try:
                    return json.loads(cleaned[start : end + 1])
                except json.JSONDecodeError:
                    pass
        raise GeminiServiceError(
            "Gemini returned an invalid JSON format. Please try generating again.",
            category="invalid_json",
        )


def list_available_models() -> list[str]:
    """List Gemini models available to the configured API key."""
    client = _create_client()
    try:
        models = client.models.list()
        names: list[str] = []
        for model in models:
            name = getattr(model, "name", "") or ""
            if "gemini" in name.lower():
                names.append(name.replace("models/", ""))
        return sorted(set(names))
    except Exception as exc:
        raise _classify_and_wrap_error(exc, get_configured_model()) from exc


def test_connection(model_name: str | None = None) -> tuple[bool, str]:
    """Run a lightweight connectivity check against the configured Gemini API key and model."""
    active_model = (model_name or get_configured_model()).strip() or DEFAULT_MODEL
    try:
        reply = generate_text(
            prompt="Reply with exactly: OK",
            system_instruction="You are a health check responder.",
            temperature=0.0,
            model_name=active_model,
            use_cache=False,
        )
        return True, f"Connected successfully to `{active_model}` (response: {reply[:40]})."
    except GeminiServiceError as exc:
        return False, exc.message

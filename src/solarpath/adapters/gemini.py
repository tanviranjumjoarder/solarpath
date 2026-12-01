"""Optional Gemini REST transport using the same prompts and review contracts as Claude.

No tools, memory, uploads or provider fallback. A free-tier key may incur no charge,
but recorded cost uses standard text rates conservatively; billing is account-controlled.
Provider contract and rates checked against Google documentation on 2026-12-01.
"""
from __future__ import annotations

import json
import os
import time
from decimal import Decimal

import httpx

from ..domain.extraction import ProviderError, ProviderTimeout
from . import claude

DEFAULT_MODEL = "gemini-3.5-flash-lite"
PRICES = {DEFAULT_MODEL: (Decimal("0.30"), Decimal("2.50"))}
TIMEOUT_S = 30.0
_last_call_at = 0.0


def _pace() -> None:
    """Keep free-tier keys under their requests-per-minute limit: wait SOLARPATH_AI_MIN_INTERVAL_S seconds
    between calls (default 0, no wait). Pacing replaces retries; a 429 is still recorded, never retried."""
    global _last_call_at
    try:
        gap = max(0.0, min(float(os.environ.get("SOLARPATH_AI_MIN_INTERVAL_S", "0")), 60.0))
    except ValueError:
        gap = 0.0
    wait = _last_call_at + gap - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_call_at = time.monotonic()


def price_known(model: str) -> bool:
    return model in PRICES


class _GeminiBase:
    def __init__(self, model: str | None = None, client=None):
        self.model = model or os.environ.get("SOLARPATH_AI_MODEL") or DEFAULT_MODEL
        self._client = client
        self.last_call: claude.CallRecord | None = None

    def _call(self, capability, prompt_version, system, user, schema, max_tokens=8000):
        self.last_call = None
        if not price_known(self.model):
            raise ProviderError("unknown Gemini model price; no call made (NFR-12)")
        key = os.environ.get("GEMINI_API_KEY", "")
        if not key:
            raise ProviderError("GEMINI_API_KEY is not set; no call made")
        rec = claude.CallRecord(capability, self.model, prompt_version)
        self.last_call = rec
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"candidateCount": 1, "maxOutputTokens": max_tokens,
                                 "responseMimeType": "application/json", "responseJsonSchema": schema},
        }
        # A fixed HTTPS host; credentials go in a header, never in URLs or application logs.
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        _pace()
        try:
            if self._client is None:
                with httpx.Client(timeout=TIMEOUT_S, follow_redirects=False) as client:
                    response = client.post(url, headers={"x-goog-api-key": key}, json=body)
            else:
                response = self._client.post(url, headers={"x-goog-api-key": key}, json=body,
                                             timeout=TIMEOUT_S)
            if response.status_code != 200:
                rec.outcome = "rate_limited" if response.status_code == 429 else "http_error"
                raise ProviderError(f"Gemini HTTP {response.status_code}")
        except httpx.TimeoutException:
            rec.outcome = "timeout"
            raise ProviderTimeout("Gemini provider timeout") from None
        except httpx.RequestError:
            rec.outcome = "connection_error"
            raise ProviderError("Gemini connection error") from None
        try:
            data = response.json()
            usage = data.get("usageMetadata", {})
            rec.served_by = data.get("modelVersion") or self.model
            rec.input_tokens = int(usage.get("promptTokenCount", 0))
            rec.output_tokens = int(usage.get("candidatesTokenCount", 0)) + int(usage.get("thoughtsTokenCount", 0))
            if min(rec.input_tokens, rec.output_tokens) < 0:
                raise ValueError("negative token usage")
            pin, pout = PRICES[self.model]
            rec.cost_usd = (pin * rec.input_tokens + pout * rec.output_tokens) / Decimal(1_000_000)
            candidates = data.get("candidates", [])
            if data.get("promptFeedback", {}).get("blockReason") or not candidates:
                rec.outcome = "refusal"
                raise ProviderError("Gemini returned no usable candidate")
            candidate = candidates[0]
            finish = candidate.get("finishReason")
            if finish != "STOP":
                rec.outcome = "truncated" if finish == "MAX_TOKENS" else "refusal"
                raise ProviderError("Gemini response incomplete or refused")
            parts = candidate.get("content", {}).get("parts", [])
            # Thinking text is not the structured answer, even if the provider returns it.
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            out = json.loads(text)
            if not isinstance(out, dict):
                raise ValueError("expected an object")
            return out
        except (ValueError, TypeError, KeyError, AttributeError, IndexError):
            rec.outcome = "malformed"
            return {"_malformed": True}


class GeminiExtractor(_GeminiBase, claude.ClaudeExtractor):
    name = "gemini"


class GeminiSlotChecker(_GeminiBase, claude.ClaudeSlotChecker):
    pass


class GeminiExplainer(_GeminiBase, claude.ClaudeExplainer):
    pass

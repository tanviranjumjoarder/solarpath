"""Optional transport for any OpenAI-compatible chat endpoint: OpenAI itself, or a local server such as Ollama,
LM Studio or vLLM. Same prompts, schema check, literal-support check and human review as the other providers.

No tools, memory or fallback. The owner states the price per million tokens (it may be 0 for a local model); with
no stated price no call is made (NFR-12). The endpoint must use HTTPS, or plain HTTP only on this computer.
"""
from __future__ import annotations

import json
import os
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

import httpx

from ..domain.extraction import ProviderError, ProviderTimeout
from . import claude

DEFAULT_MODEL = ""  # no default: the owner names the model for the endpoint they chose
DEFAULT_BASE_URL = "https://api.openai.com/v1"
KEY_NAME = "OPENAI_API_KEY"
TIMEOUT_S = 30.0
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def stated_prices() -> tuple[Decimal, Decimal] | None:
    """Prices come only from the owner's configuration; nothing is assumed."""
    try:
        pin = Decimal(os.environ["SOLARPATH_AI_PRICE_IN_PER_M"])
        pout = Decimal(os.environ["SOLARPATH_AI_PRICE_OUT_PER_M"])
    except (KeyError, InvalidOperation):
        return None
    if not (pin.is_finite() and pout.is_finite()) or pin < 0 or pout < 0:
        return None
    return pin, pout


def price_known(model: str) -> bool:
    return bool(model) and stated_prices() is not None


def base_url() -> str:
    url = os.environ.get("SOLARPATH_AI_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    parts = urlparse(url)
    if parts.scheme == "https" and parts.hostname:
        return url
    if parts.scheme == "http" and parts.hostname in LOCAL_HOSTS:
        return url
    raise ProviderError("SOLARPATH_AI_BASE_URL must use https, or http only on this computer; no call made")


class _OpenAIBase:
    def __init__(self, model: str | None = None, client=None):
        self.model = model or os.environ.get("SOLARPATH_AI_MODEL") or DEFAULT_MODEL
        self._client = client
        self.last_call: claude.CallRecord | None = None

    def _call(self, capability, prompt_version, system, user, schema, max_tokens=8000):
        self.last_call = None
        if not self.model:
            raise ProviderError("no model named (SOLARPATH_AI_MODEL); no call made")
        prices = stated_prices()
        if prices is None:
            raise ProviderError("no stated price for this model; no call made (NFR-12)")
        key = os.environ.get(KEY_NAME, "")
        if not key:
            raise ProviderError(f"{KEY_NAME} is not set; no call made")
        url = base_url() + "/chat/completions"
        rec = claude.CallRecord(capability, self.model, prompt_version)
        self.last_call = rec
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_completion_tokens": max_tokens,
            # strict is off because optional schema fields are allowed; SolarPath validates the full schema itself.
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": capability, "schema": schema, "strict": False}},
        }
        try:
            if self._client is None:
                with httpx.Client(timeout=TIMEOUT_S, follow_redirects=False) as client:
                    response = client.post(url, headers={"Authorization": f"Bearer {key}"}, json=body)
            else:
                response = self._client.post(url, headers={"Authorization": f"Bearer {key}"}, json=body,
                                             timeout=TIMEOUT_S)
            if response.status_code != 200:
                rec.outcome = "rate_limited" if response.status_code == 429 else "http_error"
                raise ProviderError(f"provider HTTP {response.status_code}")
        except httpx.TimeoutException:
            rec.outcome = "timeout"
            raise ProviderTimeout("provider timeout") from None
        except httpx.RequestError:
            rec.outcome = "connection_error"
            raise ProviderError("provider connection error") from None
        try:
            data = response.json()
            usage = data.get("usage") or {}
            rec.served_by = data.get("model") or self.model
            rec.input_tokens = int(usage.get("prompt_tokens", 0))
            rec.output_tokens = int(usage.get("completion_tokens", 0))
            if min(rec.input_tokens, rec.output_tokens) < 0:
                raise ValueError("negative token usage")
            pin, pout = prices
            rec.cost_usd = (pin * rec.input_tokens + pout * rec.output_tokens) / Decimal(1_000_000)
            choices = data.get("choices") or []
            if not choices:
                rec.outcome = "refusal"
                raise ProviderError("provider returned no choice")
            choice = choices[0]
            message = choice.get("message") or {}
            finish = choice.get("finish_reason")
            if message.get("refusal") or finish == "content_filter":
                rec.outcome = "refusal"
                raise ProviderError("the model declined")
            if finish != "stop":
                rec.outcome = "truncated" if finish == "length" else "malformed"
                raise ProviderError("provider response incomplete")
            out = json.loads(message.get("content") or "")
            if not isinstance(out, dict):
                raise ValueError("expected an object")
            return out
        except (ValueError, TypeError, KeyError, AttributeError, IndexError):
            rec.outcome = "malformed"
            return {"_malformed": True}


class OpenAIExtractor(_OpenAIBase, claude.ClaudeExtractor):
    name = "openai"


class OpenAISlotChecker(_OpenAIBase, claude.ClaudeSlotChecker):
    pass


class OpenAIExplainer(_OpenAIBase, claude.ClaudeExplainer):
    pass

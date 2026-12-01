"""Provider contracts and real application guards, without network or credentials."""
import json
import sqlite3
from decimal import Decimal

import httpx
import pytest

from solarpath.adapters import gemini
from solarpath.config import Settings
from solarpath.domain.extraction import ProviderError, ProviderTimeout
from solarpath.domain.reader import ExtractRequest

from .conftest import FULL_CONTEXT, PACK, Session, upload


def response(payload=None, finish="STOP", **kw):
    return {"candidates": [{"finishReason": finish, "content": {"parts": [
        {"thought": True, "text": "not an answer"},
        {"text": json.dumps(payload if payload is not None else {"observations": []})}]}}],
        "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 100, "thoughtsTokenCount": 50},
        "modelVersion": "gemini-3.5-flash-lite", **kw}


def client_for(monkeypatch, data=None, status=200, error=None):
    monkeypatch.setenv("GEMINI_API_KEY", "test-only-not-a-real-key")
    calls = []

    def handle(request):
        calls.append(request)
        if error:
            raise error
        return httpx.Response(status, json=data if data is not None else response())

    return httpx.Client(transport=httpx.MockTransport(handle)), calls


def extract(ext):
    raw = (PACK / "P01/P01-EQS-v1.pdf").read_bytes()
    return ext.extract(ExtractRequest(raw, "EQS", "p", "d", "r"))


def test_request_contract_and_cost_include_thinking(monkeypatch):
    client, calls = client_for(monkeypatch)
    ext = gemini.GeminiExtractor(client=client)
    assert extract(ext)["observations"] == []
    req = calls[0]
    body = json.loads(req.content)
    assert req.url.host == "generativelanguage.googleapis.com" and not req.url.query
    assert req.headers["x-goog-api-key"] == "test-only-not-a-real-key"
    assert "tools" not in body and len(body["contents"]) == 1
    assert "untrusted" in body["systemInstruction"]["parts"][0]["text"]
    assert "<document>" in body["contents"][0]["parts"][0]["text"]
    assert body["generationConfig"]["responseJsonSchema"]["required"] == ["observations"]
    assert ext.last_call.output_tokens == 150
    assert ext.last_call.cost_usd == Decimal("0.000675")
    assert "test-only" not in str(ext.last_call)


@pytest.mark.parametrize("data,outcome", [
    (response(finish="MAX_TOKENS"), "truncated"),
    (response(finish="SAFETY"), "refusal"),
    ({"promptFeedback": {"blockReason": "SAFETY"}}, "refusal"),
])
def test_refusal_and_truncation_never_return_candidates(monkeypatch, data, outcome):
    client, _ = client_for(monkeypatch, data)
    ext = gemini.GeminiExtractor(client=client)
    with pytest.raises(ProviderError):
        extract(ext)
    assert ext.last_call.outcome == outcome


@pytest.mark.parametrize("payload", [[], "not an object", 7])
def test_non_object_output_fails_closed(monkeypatch, payload):
    client, _ = client_for(monkeypatch, response(payload))
    ext = gemini.GeminiExtractor(client=client)
    assert extract(ext)["observations"] == "malformed"
    assert ext.last_call.outcome == "malformed"


@pytest.mark.parametrize("status", [401, 429, 503])
def test_http_errors_do_not_leak_body_or_retry(monkeypatch, status):
    client, calls = client_for(monkeypatch, {"error": "secret document text"}, status)
    ext = gemini.GeminiExtractor(client=client)
    with pytest.raises(ProviderError) as err:
        extract(ext)
    assert "secret document" not in str(err.value) and len(calls) == 1
    assert ext.last_call.outcome == ("rate_limited" if status == 429 else "http_error")


def test_timeout_is_bounded_and_reported(monkeypatch):
    client, calls = client_for(monkeypatch, error=httpx.ReadTimeout("private request details"))
    ext = gemini.GeminiExtractor(client=client)
    with pytest.raises(ProviderTimeout, match="provider timeout"):
        extract(ext)
    assert len(calls) == 1 and ext.last_call.outcome == "timeout"


def test_no_request_without_key_or_known_price(monkeypatch):
    client, calls = client_for(monkeypatch)
    monkeypatch.delenv("GEMINI_API_KEY")
    with pytest.raises(ProviderError, match="not set"):
        extract(gemini.GeminiExtractor(client=client))
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    with pytest.raises(ProviderError, match="unknown"):
        extract(gemini.GeminiExtractor(model="unknown", client=client))
    assert not calls


def test_selected_provider_requires_its_own_key_and_switch(monkeypatch, app_factory):
    monkeypatch.setenv("SOLARPATH_AI_PROVIDER", "gemini")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "wrong-provider")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("SOLARPATH_AI", "on")
    assert not Settings().ai_enabled
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setenv("SOLARPATH_AI", "off")
    assert not Settings().ai_enabled
    monkeypatch.setenv("SOLARPATH_AI", "on")
    app = app_factory()
    assert isinstance(app.state.worker._extractor(), gemini.GeminiExtractor)
    assert isinstance(app.state.settings.slot_checker_factory(), gemini.GeminiSlotChecker)
    assert isinstance(app.state.settings.explainer_factory(), gemini.GeminiExplainer)


def test_suggestions_and_explanations_use_same_transport(monkeypatch):
    client, _ = client_for(monkeypatch, response({"slot": "EQS", "reason": "Equipment summary"}))
    assert gemini.GeminiSlotChecker(client=client).suggest((PACK / "P01/P01-EQS-v1.pdf").read_bytes())[0] == "EQS"
    client, _ = client_for(monkeypatch, response({"text": "Review the conflicting values."}))
    assert gemini.GeminiExplainer(client=client)({"rule": "R-04"}) == "Review the conflicting values."


def test_invented_value_is_unsupported_and_provenance_is_saved(monkeypatch, app_factory, tmp_path):
    data = response({"observations": [{"field": "fpl_status", "raw_text": "INVENTED READY APPROVAL",
                                      "value_status": "Present", "source": {"page": 1}}]})
    client, _ = client_for(monkeypatch, data)
    app = app_factory(extractor_factory=lambda: gemini.GeminiExtractor(client=client))
    s = Session(app, "coord1")
    pid = s.post("/projects", json={**FULL_CONTEXT, "members": ["rev1"]}).json()["id"]
    did = upload(s, pid, (PACK / "P19/P19-HND-v1.pdf").read_bytes(), slot="HND").json()["document_id"]
    app.state.worker.run_pending()
    obs = s.get(f"/projects/{pid}/documents/{did}/observations").json()
    assert obs and obs[0]["extractor"] == "gemini"
    assert obs[0]["literal_support"] is False and obs[0]["review_state"] == "Unreviewed"
    with sqlite3.connect(tmp_path / "solarpath.db") as db:
        model, outcome = db.execute("select model, outcome from ai_call").fetchone()
    assert model == gemini.DEFAULT_MODEL and outcome == "ok"


def test_optional_pacing_spaces_calls_without_retrying(monkeypatch):
    client, calls = client_for(monkeypatch)
    waits = []
    monkeypatch.setattr(gemini.time, "sleep", waits.append)
    monkeypatch.setattr(gemini, "_last_call_at", 0.0)
    monkeypatch.setenv("SOLARPATH_AI_MIN_INTERVAL_S", "5")
    ext = gemini.GeminiExtractor(client=client)
    extract(ext)
    extract(ext)
    assert len(calls) == 2 and len(waits) == 1 and 0 < waits[0] <= 5
    monkeypatch.setenv("SOLARPATH_AI_MIN_INTERVAL_S", "not a number")
    extract(ext)
    assert len(waits) == 1

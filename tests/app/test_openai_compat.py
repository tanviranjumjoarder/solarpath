"""OpenAI-compatible provider (OpenAI or a local server): the same contract as the Claude and Gemini adapters,
tested without network or credentials."""
import json
import sqlite3
from decimal import Decimal

import httpx
import pytest

from solarpath.adapters import openai_compat as oc
from solarpath.config import Settings
from solarpath.domain.extraction import ProviderError, ProviderTimeout
from solarpath.domain.reader import ExtractRequest

from .conftest import FULL_CONTEXT, PACK, Session, upload

MODEL = "test-model"


def response(payload=None, finish="stop", refusal=None):
    return {"model": MODEL, "choices": [{"finish_reason": finish, "message": {
        "role": "assistant", "refusal": refusal,
        "content": json.dumps(payload if payload is not None else {"observations": []})}}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 200}}


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-not-a-real-key")
    monkeypatch.setenv("SOLARPATH_AI_PRICE_IN_PER_M", "1.00")
    monkeypatch.setenv("SOLARPATH_AI_PRICE_OUT_PER_M", "4.00")
    monkeypatch.delenv("SOLARPATH_AI_BASE_URL", raising=False)
    return monkeypatch


def client_for(data=None, status=200, error=None):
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


def test_request_contract_and_cost(configured):
    client, calls = client_for()
    ext = oc.OpenAIExtractor(model=MODEL, client=client)
    assert extract(ext)["observations"] == []
    req = calls[0]
    body = json.loads(req.content)
    assert str(req.url) == "https://api.openai.com/v1/chat/completions" and not req.url.query
    assert req.headers["authorization"] == "Bearer test-only-not-a-real-key"
    assert "tools" not in body and [m["role"] for m in body["messages"]] == ["system", "user"]
    assert "untrusted" in body["messages"][0]["content"] and "<document>" in body["messages"][1]["content"]
    assert body["response_format"]["json_schema"]["schema"]["required"] == ["observations"]
    assert ext.last_call.cost_usd == Decimal("0.0018") and ext.last_call.served_by == MODEL
    assert "test-only" not in str(ext.last_call)


def test_local_server_over_http_is_allowed_but_remote_http_is_not(configured):
    configured.setenv("SOLARPATH_AI_BASE_URL", "http://127.0.0.1:11434/v1")
    client, calls = client_for()
    extract(oc.OpenAIExtractor(model=MODEL, client=client))
    assert str(calls[0].url) == "http://127.0.0.1:11434/v1/chat/completions"
    configured.setenv("SOLARPATH_AI_BASE_URL", "http://example.com/v1")
    client, calls = client_for()
    with pytest.raises(ProviderError, match="https"):
        extract(oc.OpenAIExtractor(model=MODEL, client=client))
    assert not calls


@pytest.mark.parametrize("data,outcome", [
    (response(finish="length"), "truncated"),
    (response(finish="content_filter"), "refusal"),
    (response(refusal="I can't help with that."), "refusal"),
    ({"model": MODEL, "choices": [], "usage": {}}, "refusal"),
])
def test_refusal_and_truncation_never_return_candidates(configured, data, outcome):
    client, _ = client_for(data)
    ext = oc.OpenAIExtractor(model=MODEL, client=client)
    with pytest.raises(ProviderError):
        extract(ext)
    assert ext.last_call.outcome == outcome


@pytest.mark.parametrize("payload", [[], "not an object", 7])
def test_non_object_output_fails_closed(configured, payload):
    client, _ = client_for(response(payload))
    ext = oc.OpenAIExtractor(model=MODEL, client=client)
    assert extract(ext)["observations"] == "malformed"
    assert ext.last_call.outcome == "malformed"


@pytest.mark.parametrize("status", [401, 429, 503])
def test_http_errors_do_not_leak_body_or_retry(configured, status):
    client, calls = client_for({"error": "secret document text"}, status)
    ext = oc.OpenAIExtractor(model=MODEL, client=client)
    with pytest.raises(ProviderError) as err:
        extract(ext)
    assert "secret document" not in str(err.value) and len(calls) == 1
    assert ext.last_call.outcome == ("rate_limited" if status == 429 else "http_error")


def test_timeout_is_bounded_and_reported(configured):
    client, calls = client_for(error=httpx.ReadTimeout("private request details"))
    ext = oc.OpenAIExtractor(model=MODEL, client=client)
    with pytest.raises(ProviderTimeout):
        extract(ext)
    assert len(calls) == 1 and ext.last_call.outcome == "timeout"


def test_no_request_without_model_key_or_stated_price(configured):
    client, calls = client_for()
    with pytest.raises(ProviderError, match="no model"):
        extract(oc.OpenAIExtractor(model="", client=client))
    configured.delenv("OPENAI_API_KEY")
    with pytest.raises(ProviderError, match="not set"):
        extract(oc.OpenAIExtractor(model=MODEL, client=client))
    configured.setenv("OPENAI_API_KEY", "test-only")
    configured.delenv("SOLARPATH_AI_PRICE_OUT_PER_M")
    with pytest.raises(ProviderError, match="price"):
        extract(oc.OpenAIExtractor(model=MODEL, client=client))
    configured.setenv("SOLARPATH_AI_PRICE_OUT_PER_M", "-1")
    assert not oc.price_known(MODEL)
    assert not calls


def test_selected_provider_requires_its_own_key_and_switch(configured, app_factory):
    configured.setenv("SOLARPATH_AI_PROVIDER", "openai")
    configured.setenv("SOLARPATH_AI_MODEL", MODEL)
    configured.setenv("SOLARPATH_AI", "off")
    assert not Settings().ai_enabled
    configured.setenv("SOLARPATH_AI", "on")
    app = app_factory()
    assert isinstance(app.state.worker._extractor(), oc.OpenAIExtractor)
    assert isinstance(app.state.settings.slot_checker_factory(), oc.OpenAISlotChecker)
    assert isinstance(app.state.settings.explainer_factory(), oc.OpenAIExplainer)


def test_invented_value_is_unsupported_and_provenance_is_saved(configured, app_factory, tmp_path):
    data = response({"observations": [{"field": "fpl_status", "raw_text": "INVENTED READY APPROVAL",
                                      "value_status": "Present", "source": {"page": 1}}]})
    client, _ = client_for(data)
    app = app_factory(extractor_factory=lambda: oc.OpenAIExtractor(model=MODEL, client=client))
    s = Session(app, "coord1")
    pid = s.post("/projects", json={**FULL_CONTEXT, "members": ["rev1"]}).json()["id"]
    did = upload(s, pid, (PACK / "P19/P19-HND-v1.pdf").read_bytes(), slot="HND").json()["document_id"]
    app.state.worker.run_pending()
    obs = s.get(f"/projects/{pid}/documents/{did}/observations").json()
    assert obs and obs[0]["extractor"] == "openai"
    assert obs[0]["literal_support"] is False and obs[0]["review_state"] == "Unreviewed"
    with sqlite3.connect(tmp_path / "solarpath.db") as db:
        model, outcome = db.execute("select model, outcome from ai_call").fetchone()
    assert model == MODEL and outcome == "ok"

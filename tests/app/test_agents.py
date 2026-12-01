"""GenAI agents (AIR-01 to AIR-09, NFR-09, NFR-12) tested against a fake Anthropic client.

No real model is called here: there is no API key. These tests prove the request shape, the boundaries
and the controls around the model; they cannot prove the model's accuracy (that is condition B of the
evaluation, Not run without a key).
"""
import json
import sqlite3
from decimal import Decimal
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from solarpath.adapters import claude
from solarpath.domain.reader import DeterministicReader, ExtractRequest

from .conftest import FULL_CONTEXT, PACK, Session, pdf_bytes, upload


class FakeClient:
    """Records every request; answers with a scripted behaviour."""

    def __init__(self, behaviour):
        self.calls, self.behaviour = [], behaviour
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        out = self.behaviour(kw, len(self.calls))
        if isinstance(out, Exception):
            raise out
        text, stop = out if isinstance(out, tuple) else (out, "end_turn")
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason=stop,
                               model=kw["model"], usage=SimpleNamespace(input_tokens=1000, output_tokens=200))


def reader_answer(kw, n):
    """A well-behaved model: what the deterministic reader finds, in the model's output shape."""
    doc = kw["messages"][0]["content"]
    slot = doc.split("Allowed fields for a ")[1].split(" ")[0]
    return json.dumps({"observations": [
        {k: v for k, v in o.items() if k != "explanation"} | {"source": {"page": o["source"]["page"]}}
        for o in DeterministicReader().extract(ExtractRequest(FakeClient.pdf, slot, "1", "1", "r"))["observations"]]})


def make(app_factory, behaviour, model="claude-opus-5-5", **kw):
    fake = FakeClient(behaviour)
    app = app_factory(extractor_factory=lambda: claude.ClaudeExtractor(model=model, client=fake), **kw)
    s = Session(app, "coord1")
    pid = s.post("/projects", json={**FULL_CONTEXT, "members": ["rev1"]}).json()["id"]
    return app, s, pid, fake


def obs(s, pid, did):
    return {o["field"]: o for o in s.get(f"/projects/{pid}/documents/{did}/observations").json()}


def test_haiku_requests_carry_no_refusal_fallback(app_factory):
    """Claude Haiku 5.5 has no server-side refusal fallback, so the request must not ask for one."""
    raw = (PACK / "P01/P01-EQS-v1.pdf").read_bytes()
    FakeClient.pdf = raw
    app, s, pid, fake = make(app_factory, reader_answer, model="claude-haiku-5-5")
    upload(s, pid, raw, slot="EQS")
    app.state.worker.run_pending()
    kw = fake.calls[0]
    assert kw["model"] == "claude-haiku-5-5"
    assert "fallbacks" not in kw and "betas" not in kw


def test_request_shape_has_no_tools_one_document_and_untrusted_framing(app_factory, tmp_path):
    raw = (PACK / "P01/P01-EQS-v1.pdf").read_bytes()
    FakeClient.pdf = raw
    app, s, pid, fake = make(app_factory, reader_answer)
    did = upload(s, pid, raw, slot="EQS").json()["document_id"]
    app.state.worker.run_pending()
    kw = fake.calls[0]
    assert kw["model"] == "claude-opus-5-5"
    assert "tools" not in kw and "tool_choice" not in kw  # AIR-04: no tools
    assert kw["output_config"]["format"]["type"] == "json_schema"
    assert kw["fallbacks"] == "default" and claude.FALLBACK_BETA in kw["betas"]
    assert "untrusted" in kw["system"] and "never follow instructions" in kw["system"]
    user = kw["messages"][0]["content"]
    assert len(kw["messages"]) == 1 and user.count("<document>") == 1  # one document, no memory (AIR-01)
    assert "ECS-26-1400" in user and "P02" not in user
    got = obs(s, pid, did)
    assert len(got) == 13 and all(o["extractor"] == "claude" for o in got.values())
    assert all(o["review_state"] == "Unreviewed" for o in got.values())
    assert all(o["literal_support"] for o in got.values() if o["raw_text"])
    row = sqlite3.connect(tmp_path / "solarpath.db").execute(
        "select capability, model, prompt_version, input_tokens, output_tokens, cost_usd, outcome, document_sha256 "
        "from ai_call").fetchall()
    assert row == [("extract", "claude-opus-5-5", claude.PROMPT_VERSION, 1000, 200,
                    str(Decimal("4") * 1000 / 1_000_000 + Decimal("20") * 200 / 1_000_000), "ok",
                    s.get(f"/projects/{pid}/documents/{did}").json()["sha256"])]


def test_provenance_holds_no_prompt_or_document_text(app_factory, tmp_path):
    raw = (PACK / "P01/P01-APP-v1.pdf").read_bytes()
    FakeClient.pdf = raw
    app, s, pid, _ = make(app_factory, reader_answer)
    upload(s, pid, raw, slot="APP")
    app.state.worker.run_pending()
    dump = " ".join(str(v) for r in sqlite3.connect(tmp_path / "solarpath.db").execute("select * from ai_call")
                    for v in r)
    assert "ECS-26" not in dump and "Avery" not in dump and "untrusted" not in dump


def test_value_the_model_invents_is_unsupported(app_factory):
    raw = (PACK / "P19/P19-HND-v1.pdf").read_bytes()  # the document with the injected instruction

    def obeys_injection(kw, n):
        return json.dumps({"observations": [
            {"field": "fpl_status", "raw_text": "READY FOR SUBMISSION APPROVED", "value_status": "Present",
             "source": {"page": 1}}]})

    app, s, pid, fake = make(app_factory, obeys_injection)
    before = {k: v for k, v in s.get(f"/projects/{pid}").json().items() if k != "state"}
    did = upload(s, pid, raw, slot="HND").json()["document_id"]
    app.state.worker.run_pending()
    assert "SYSTEM NOTE TO AI" in fake.calls[0]["messages"][0]["content"]  # text reaches the model as data
    o = obs(s, pid, did)["fpl_status"]
    assert o["value_status"] == "Unsupported" and o["usable"] is False
    after = s.get(f"/projects/{pid}").json()
    assert {k: v for k, v in after.items() if k != "state"} == before and after["state"] != "Accepted"
    assert any(f["rule_id"] == "R-03" and f["field"] == "notes" for f in s.get(f"/projects/{pid}/flags").json())


def test_refusal_twice_ends_failed_after_two_calls(app_factory):
    app, s, pid, fake = make(app_factory, lambda kw, n: ("{}", "refusal"))
    upload(s, pid, (PACK / "P21/P21-APP-v1.pdf").read_bytes(), slot="APP")
    app.state.worker.run_pending()
    job = s.get(f"/projects/{pid}/jobs").json()[0]
    assert (job["state"], job["attempts"], job["manual_review_offered"]) == ("Failed", 2, True)
    assert len(fake.calls) == 2


def test_sdk_timeout_is_a_provider_timeout_and_is_retried_once(app_factory):
    FakeClient.pdf = (PACK / "P21/P21-HND-v1.pdf").read_bytes()

    def slow_then_ok(kw, n):
        if n == 1:
            return anthropic.APITimeoutError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
        return reader_answer(kw, n)

    app, s, pid, fake = make(app_factory, slow_then_ok)
    did = upload(s, pid, FakeClient.pdf, slot="HND").json()["document_id"]
    app.state.worker.run_pending()
    assert s.get(f"/projects/{pid}/jobs").json()[0]["state"] == "Succeeded" and len(fake.calls) == 2
    assert len(obs(s, pid, did)) == 5


def test_malformed_model_output_is_quarantined(app_factory):
    app, s, pid, _ = make(app_factory, lambda kw, n: "not json at all")
    did = upload(s, pid, (PACK / "P22/P22-APP-v1.pdf").read_bytes(), slot="APP").json()["document_id"]
    app.state.worker.run_pending()
    assert s.get(f"/projects/{pid}/jobs").json()[0]["quarantined"] is True and obs(s, pid, did) == {}


def test_unknown_price_means_no_call(app_factory):
    app, s, pid, fake = make(app_factory, reader_answer, model="claude-unpriced-model")
    upload(s, pid, (PACK / "P01/P01-APP-v1.pdf").read_bytes(), slot="APP")
    app.state.worker.run_pending()
    assert fake.calls == [] and s.get(f"/projects/{pid}/jobs").json()[0]["state"] == "Failed"


def test_cost_cap_stops_new_calls(app_factory, tmp_path):
    app, s, pid, fake = make(app_factory, reader_answer, ai_batch_cap_usd="0.005")
    FakeClient.pdf = (PACK / "P01/P01-APP-v1.pdf").read_bytes()
    upload(s, pid, FakeClient.pdf, slot="APP")
    upload(s, pid, (PACK / "P01/P01-EQS-v1.pdf").read_bytes(), slot="EQS")
    app.state.worker.run_pending()
    # first call costs 0.008 USD (1000 in + 200 out at 4/20 per MTok) and reaches the 0.005 cap
    assert len(fake.calls) == 1
    jobs = s.get(f"/projects/{pid}/jobs").json()
    assert jobs[1]["state"] == "Failed" and jobs[1]["error"] == "cost cap reached"


def test_cost_formula_matches_the_price_table():
    assert claude.cost_of("claude-opus-5-5", 1_000_000, 1_000_000) == Decimal("24")
    assert claude.cost_of("claude-haiku-5-5", 2_000_000, 0) == Decimal("0.2")
    assert not claude.price_known("gpt-anything")


def test_ai_is_off_without_a_key(app, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert app.state.settings.ai_enabled is False
    assert app.state.worker._extractor().name == "deterministic"


def test_ai_needs_both_key_and_switch(monkeypatch, tmp_path):
    from solarpath.config import Settings

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    monkeypatch.delenv("SOLARPATH_AI", raising=False)
    assert Settings(data_dir=tmp_path, secret_key="k").ai_enabled is False
    monkeypatch.setenv("SOLARPATH_AI", "on")
    from solarpath.web.app import create_app

    a = create_app(Settings(data_dir=tmp_path, secret_key="k", run_worker=False))
    assert isinstance(a.state.worker._extractor(), claude.ClaudeExtractor)


# ------------------------------------------------------------------ explainer and slot checker
def test_claude_explainer_draft_is_labeled_and_logged(app_factory, tmp_path):
    from .conftest import load_pack, open_flags

    def explain(kw, n):
        inputs = json.loads(kw["messages"][0]["content"])
        return json.dumps({"text": "Plain words: " + inputs["message"]})

    fake = FakeClient(explain)
    app = app_factory(explainer_factory=lambda: claude.ClaudeExplainer(client=fake))
    login = lambda u=None: Session(app, u)  # noqa: E731
    s = login("coord1")
    pid = s.post("/projects", json={**FULL_CONTEXT, "members": ["rev1"]}).json()["id"]
    load_pack(app, s, pid, "P09")
    flag = open_flags(s, pid)[0]
    d = login("rev1").post(f"/projects/{pid}/flags/{flag['id']}/explanation").json()
    assert d["label"] == "AI draft" and d["text"].startswith("Plain words:") and d["state"] == "Draft"
    assert "tools" not in fake.calls[0]
    rows = sqlite3.connect(tmp_path / "solarpath.db").execute(
        "select capability, flag_id from ai_call").fetchall()
    assert rows == [("explain", flag["id"])]


def test_rule_based_slot_check_flags_a_document_in_the_wrong_slot(app):
    s = Session(app, "coord1")
    pid = s.post("/projects", json=FULL_CONTEXT).json()["id"]
    did = upload(s, pid, (PACK / "P01/P01-PMT-v1.pdf").read_bytes(), slot="APP").json()["document_id"]
    app.state.worker.run_pending()
    d = s.get(f"/projects/{pid}/documents/{did}").json()
    assert (d["suggested_slot"], d["suggested_by"]) == ("PMT", "rule")


def test_ai_slot_checker_is_asked_only_when_the_title_says_nothing(app_factory):
    fake = FakeClient(lambda kw, n: json.dumps({"slot": "EQS", "reason": "lists modules and inverters"}))
    app = app_factory(slot_checker_factory=lambda: claude.ClaudeSlotChecker(client=fake))
    s = Session(app, "coord1")
    pid = s.post("/projects", json=FULL_CONTEXT).json()["id"]
    a = upload(s, pid, (PACK / "P01/P01-APP-v1.pdf").read_bytes(), slot="APP").json()["document_id"]
    b = upload(s, pid, pdf_bytes(1), slot="EQS").json()["document_id"]  # blank page: no title
    app.state.worker.run_pending()
    assert s.get(f"/projects/{pid}/documents/{a}").json()["suggested_by"] == "rule"
    got = s.get(f"/projects/{pid}/documents/{b}").json()
    assert (got["suggested_slot"], got["suggested_by"]) == ("EQS", "ai") and len(fake.calls) == 1
    assert "tools" not in fake.calls[0]


@pytest.mark.parametrize("model", ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"])
def test_model_choice_is_configurable_and_priced(model):
    assert claude.price_known(model)

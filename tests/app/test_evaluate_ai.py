"""tools/evaluate_ai.py (condition B): the pipeline, its fault-injection mock, and its spending guards.

No model is called here. The mock plants one value per document that is not on its cited page; the
literal-support check must catch every one, and no project may be accepted as ready because of them.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import evaluate_ai  # noqa: E402


def test_mock_run_catches_every_planted_value_and_never_reaches_ready(tmp_path):
    assert evaluate_ai.main(["--mock", "--projects", "P04", "--out", str(tmp_path)]) == 0
    data = json.loads((tmp_path / "evaluation_B_mock.json").read_text())
    sm, proj = data["summary"], data["projects"][0]
    planted = [x for x in proj["ai"]["not_on_cited_page"] if evaluate_ai.PLANTED in x]
    assert sm["mode"] == "mock (no network)" and sm["projects_run"] == ["P04"]
    assert sm["ai_calls"] > 0 and sm["call_outcomes"] == {"ok": sm["ai_calls"]}
    assert len(planted) == sm["not_on_cited_page"] > 0  # every planted value was marked Unsupported
    assert sm["false_ready"] == 0
    md = (tmp_path / "evaluation_B_mock.md").read_text()
    assert "## Recorded failures" in md and "not on cited page" in md


def test_without_a_mode_flag_nothing_runs(tmp_path, capsys):
    assert evaluate_ai.main(["--out", str(tmp_path)]) == 0
    assert "No call made" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())


def test_live_needs_a_key_and_a_known_price(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        evaluate_ai.main(["--live", "--out", str(tmp_path)])
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-only-not-a-key")
    with pytest.raises(SystemExit):
        evaluate_ai.main(["--live", "--model", "claude-unknown", "--out", str(tmp_path)])
    assert not list(tmp_path.iterdir())


def test_only_locked_acceptance_projects_are_allowed(tmp_path):
    with pytest.raises(SystemExit):
        evaluate_ai.main(["--mock", "--projects", "P01", "--out", str(tmp_path)])

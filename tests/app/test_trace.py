"""Readiness trace (`python -m solarpath trace`): rule-by-rule explanation, read-only, access-checked."""
import pytest
from sqlalchemy import func, select

from solarpath import __main__ as cli
from solarpath.db import AuditEvent, Flag, Project, User
from solarpath.domain import access
from solarpath.domain.trace import readiness_trace, to_markdown

from .conftest import load_pack, new_project, review_all


def build(app, username, pid):
    with app.state.session_factory() as s:
        user = s.scalar(select(User).where(User.username == username))
        return readiness_trace(s, user, s.get(Project, pid))


def counts(app):
    with app.state.session_factory() as s:
        return (s.scalar(select(func.count()).select_from(Flag)),
                s.scalar(select(func.count()).select_from(AuditEvent)))


def test_missing_permit_is_traced_to_r02_and_blocks_the_guard(app, login):
    s, pid = new_project(login, installer_project_id="ECS-A")
    load_pack(app, s, pid, "P05")
    t = build(app, "coord1", pid)
    r02 = next(r for r in t["rules"] if r["rule"] == "R-02")
    assert r02["result"] == "Blocking" and r02["findings"][0]["field"] == "slot.PMT"
    assert any(x.startswith("open_flag: R-02 slot.PMT") for x in t["guard_reasons"])
    assert t["can_accept"] is False
    assert "PMT" not in {d["slot"] for d in t["documents"]}


def test_conflict_lists_every_source_without_choosing_a_winner(app, login):
    s, pid = new_project(login, installer_project_id="ECS-B")
    load_pack(app, s, pid, "P12")
    t = build(app, "coord1", pid)
    r11 = next(r for r in t["rules"] if r["rule"] == "R-11")
    count = next(f for f in r11["findings"] if f["field"] == "module_count")
    assert count["severity"] == "Blocking"
    assert {src.split(":")[0] for src in count["sources"]} >= {"EQS p.1", "SLD p.1"}
    assert {src.split(": ")[1] for src in count["sources"]} >= {"20", "22"}


def test_reviewed_complete_package_has_no_blocking_reason(app, login):
    s, pid = new_project(login, installer_project_id="ECS-C")
    load_pack(app, s, pid, "P01")
    review_all(login("rev1"), pid)
    t = build(app, "rev1", pid)
    assert t["required_unreviewed"] == 0
    assert not [x for x in t["guard_reasons"] if x.startswith(("open_flag", "unreviewed", "stale"))]
    assert {r["rule"]: r["result"] for r in t["rules"]}["R-04"] == "Pass"


def test_trace_writes_nothing(app, login):
    s, pid = new_project(login, installer_project_id="ECS-D")
    load_pack(app, s, pid, "P05")
    before = counts(app)
    build(app, "coord1", pid)
    assert counts(app) == before


def test_non_member_is_denied(app, login):
    s, pid = new_project(login, installer_project_id="ECS-E")
    load_pack(app, s, pid, "P05")
    with pytest.raises(access.Denied):
        build(app, "coord2", pid)


def test_markdown_states_its_limits(app, login):
    s, pid = new_project(login, installer_project_id="ECS-F")
    load_pack(app, s, pid, "P05")
    md = to_markdown(build(app, "coord1", pid))
    assert md.startswith("# Readiness trace: ECS-F")
    assert "| R-02 |" in md and "not FPL approval" in md


def test_cli_prints_and_saves_the_trace(app, login, capsys, tmp_path):
    s, pid = new_project(login, installer_project_id="ECS-G")
    load_pack(app, s, pid, "P05")
    out = tmp_path / "trace.md"
    cli.trace(app.state.settings, "coord1", "ECS-G", str(out))
    assert "Trace written to" in capsys.readouterr().out
    assert "R-02" in out.read_text()
    with pytest.raises(SystemExit):
        cli.trace(app.state.settings, "coord2", "ECS-G", None)

"""Work list (CLI view over FR-16 tasks and FR-24 queue data): sorting, filtering, warnings, CLI output."""
from datetime import timedelta

from sqlalchemy import select

from solarpath import __main__ as cli
from solarpath.db import User
from solarpath.domain import review

from .conftest import load_pack, new_project, open_flags


def worklist(app, clock, username="coord1", **kw):
    with app.state.session_factory() as s:
        user = s.scalar(select(User).where(User.username == username))
        return review.worklist(s, clock(), user, **kw)


def add_task(s, pid, due, owner="coord1", action="Request permit record"):
    flag = open_flags(s, pid)[0]
    r = s.post(f"/projects/{pid}/flags/{flag['id']}/tasks", json={"action": action, "owner": owner, "due": due})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def two_blocked_projects(app, login):
    s, a = new_project(login, installer_project_id="ECS-A")
    load_pack(app, s, a, "P05")
    _, b = new_project(login, installer_project_id="ECS-B")
    load_pack(app, s, b, "P05")
    return s, a, b


def test_empty_work_list(app, clock):
    assert worklist(app, clock) == {"tasks": [], "warnings": []}


def test_unowned_blocking_flag_is_a_warning_not_a_task(app, login, clock):
    s, pid = new_project(login, installer_project_id="ECS-A")
    load_pack(app, s, pid, "P05")
    out = worklist(app, clock)
    assert out["tasks"] == []
    assert out["warnings"] == ["ECS-A: R-02 slot.PMT has no open task"]


def test_tasks_sorted_by_due_date_across_projects(app, login, clock):
    s, a, b = two_blocked_projects(app, login)
    add_task(s, a, "2026-10-20")
    add_task(s, b, "2026-10-05")
    add_task(s, a, "2026-10-12", action="Second reminder")
    assert [(r["due"], r["project"]) for r in worklist(app, clock)["tasks"]] == [
        ("2026-10-05", "ECS-B"), ("2026-10-12", "ECS-A"), ("2026-10-20", "ECS-A")]


def test_filter_by_owner_and_project(app, login, clock):
    s, a, b = two_blocked_projects(app, login)
    add_task(s, a, "2026-10-05", owner="coord1")
    add_task(s, b, "2026-10-06", owner="rev1")
    assert [r["owner"] for r in worklist(app, clock, owner="rev1")["tasks"]] == ["rev1"]
    assert [r["project"] for r in worklist(app, clock, project="ECS-A")["tasks"]] == ["ECS-A"]
    assert worklist(app, clock, project="NOPE") == {"tasks": [], "warnings": []}
    assert worklist(app, clock, owner="rev1")["warnings"] == []  # owner view hides unowned-flag warnings


def test_overdue_follows_the_injected_clock(app, login, clock):
    s, pid = new_project(login, installer_project_id="ECS-A")
    load_pack(app, s, pid, "P05")
    tid = add_task(s, pid, "2026-10-05")
    assert worklist(app, clock)["warnings"] == []  # clock is 2026-10-01
    clock.now += timedelta(days=5)
    out = worklist(app, clock)
    assert out["tasks"][0]["overdue"] is True
    assert out["warnings"] == [f"Overdue since 2026-10-05: ECS-A task {tid} (coord1)"]


def test_same_owner_same_day_is_flagged_once(app, login, clock):
    s, a, b = two_blocked_projects(app, login)
    t1 = add_task(s, a, "2026-10-09")
    t2 = add_task(s, b, "2026-10-09")
    add_task(s, b, "2026-10-09", owner="rev1")  # different owner: no clash
    assert worklist(app, clock)["warnings"] == [f"coord1 has 2 tasks due 2026-10-09: ECS-A#{t1}, ECS-B#{t2}"]


def test_done_tasks_and_other_peoples_projects_are_left_out(app, login, clock):
    s, pid = new_project(login, installer_project_id="ECS-A")
    load_pack(app, s, pid, "P05")
    tid = add_task(s, pid, "2026-10-05")
    s.patch(f"/projects/{pid}/tasks/{tid}", json={"state": "Done"})
    assert worklist(app, clock)["tasks"] == []
    assert worklist(app, clock, username="coord2") == {"tasks": [], "warnings": []}


def test_cli_prints_tasks_then_warnings(app, login, clock, capsys):
    s, pid = new_project(login, installer_project_id="ECS-A")
    load_pack(app, s, pid, "P05")
    add_task(s, pid, "2026-10-05")
    clock.now += timedelta(days=5)
    cli.worklist(app.state.settings, "coord1", None, None)
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "Work list for coord1 (1 open tasks)"
    assert "ECS-A" in out[1] and out[1].endswith("OVERDUE")
    assert out[2] == "Warnings (1)" and out[3].startswith("  WARNING: Overdue since 2026-10-05")

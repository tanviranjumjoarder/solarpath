"""Reproduce the work-list sample output shown in docs/GUIDE.md.

Loads the five demo projects into a temporary folder, assigns three tasks with fixed due dates, and
prints `python -m solarpath worklist` with the clock fixed at 29 Oct 2026, so the output is the same on
every run. Nothing outside the temporary folder is touched.

    PYTHONPATH=src .venv/bin/python tools/worklist_demo.py
"""
from __future__ import annotations

import contextlib
import io
import tempfile
from datetime import datetime, timezone

from sqlalchemy import select

from solarpath import __main__ as cli
from solarpath.config import Settings
from solarpath.db import Project, User
from solarpath.demo import load
from solarpath.domain import review
from solarpath.web.app import create_app

NOW = datetime(2026, 10, 29, 12, 0, tzinfo=timezone.utc)
TASKS = [("DEMO-P05", "Ask the installer for the permit record", "2026-10-27"),
         ("DEMO-P09", "Ask which service address is correct", "2026-11-02"),
         ("DEMO-P22", "Request the main panel rating", "2026-11-02")]


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(data_dir=tmp, secret_key="demo-only", clock=lambda: NOW, run_worker=False)
        with contextlib.redirect_stdout(io.StringIO()):
            cli.seed(settings)
            load(settings)
        app = create_app(settings)
        with app.state.session_factory() as s:
            me = s.scalar(select(User).where(User.username == "coordinator1"))
            for project, action, due in TASKS:
                p = s.scalar(select(Project).where(Project.installer_project_id == project))
                review.assign_task(s, NOW, me, p, review.open_flags(s, p.id)[0], action, "coordinator1", due)
            s.commit()
        print("$ python -m solarpath worklist")
        cli.worklist(settings, "coordinator1", None, None)
        print("\n$ python -m solarpath worklist --project DEMO-P09")
        cli.worklist(settings, "coordinator1", None, "DEMO-P09")


if __name__ == "__main__":
    main()

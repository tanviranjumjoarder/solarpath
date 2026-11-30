"""`python -m solarpath demo`: load a few synthetic projects so the screens have something to show.

It uploads runtime PDFs from data/runtime_inputs exactly as a coordinator would. It never reads the
ground-truth or fixture folders. P12 comes from the locked acceptance set because Assignment 2 promised
its walkthrough; showing it changes no rule, threshold or evaluation result.
"""
from __future__ import annotations

import csv
from pathlib import Path

from sqlalchemy import select

from .config import Settings
from .db import Membership, Project, User
from .domain import documents, projects, review
from .web.app import create_app

PACK = Path(__file__).resolve().parents[2] / "data"
DEMO_PROJECTS = {  # project -> what it shows
    "P01": "complete package, ready after review",
    "P05": "missing permit record (R-02), late document resolves it",
    "P09": "address conflict between application and permit (R-11)",
    "P12": "module count 20 vs 22 and DC arithmetic (R-04, R-11), the Assignment 2 walkthrough",
    "P15": "equipment revision after acceptance (Stale)",
    "P22": "missing service rating, needs confirmation (R-06)",
}
CONTEXT = {"jurisdiction": "City of Boca Raton", "utility": "Florida Power & Light (FPL)",
           "program": "Net metering – new installation", "system_type": "Rooftop photovoltaic (PV)",
           "storage": False, "checkpoint": "CP-FINAL"}


def load(settings: Settings) -> list[int]:
    settings.run_worker = False  # this command processes the jobs itself, then exits
    app = create_app(settings)
    rows = list(csv.DictReader((PACK / "manifest.csv").open()))
    made = []
    with app.state.session_factory() as s:
        coord = s.scalar(select(User).where(User.username == "coordinator1"))
        if coord is None:
            raise SystemExit("run `python -m solarpath seed` first")
        for proj, note in DEMO_PROJECTS.items():
            # Reuse only a demo owned by this coordinator; preserve its review work.
            existing = s.scalar(select(Project).join(Membership).where(
                Project.installer_project_id == f"DEMO-{proj}",
                Membership.user_id == coord.id,
            ).order_by(Project.id))
            if existing is not None:
                made.append(existing.id)
                continue
            first = next(r for r in rows if r["project"] == proj)
            app_doc = PACK / first["filename"]
            p = projects.create_project(s, settings.clock(), coord, {
                **CONTEXT, "installer_project_id": f"DEMO-{proj}", "property_alias": note[:60],
                "service_address": f"Synthetic address, see {app_doc.name} page 1"}, ["reviewer1"])
            s.flush()
            for r in rows:
                if r["project"] == proj and r["arrival"] == "base" and r["slot"] != "CLR":
                    documents.upload(s, settings, coord, p.id, r["slot"], r["filename"].split("/")[-1],
                                     (PACK / r["filename"]).read_bytes(), None)
            review.reevaluate(s, settings.clock(), p.id)
            made.append(p.id)
        s.commit()
    app.state.worker.run_pending()
    return made

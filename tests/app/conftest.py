"""Shared fixtures for the application tests (Increment A onward).

Every test gets a fresh SQLite file and blob folder, a fixed injected clock and
known test users. Test passwords exist only here, never in the application.
"""
from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from solarpath.config import Settings
from solarpath.web.app import create_app

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "data" / "runtime_inputs"
PW = "test-only-password"  # test value for the user's own app, local only

USERS = {
    "coord1": "coordinator",
    "coord2": "coordinator",
    "rev1": "reviewer",
    "rev2": "reviewer",
    "maint1": "maintainer",
    "admin1": "admin",
}

FULL_CONTEXT = {
    "installer_project_id": "ECS-26-0001",
    "property_alias": "SYN-PROP-1",
    "service_address": "1 SW Fiction Cove Dr, Boca Raton, FL 33432",
    "jurisdiction": "City of Boca Raton",
    "utility": "Florida Power & Light (FPL)",
    "program": "Net metering - new installation",
    "system_type": "Rooftop photovoltaic (PV)",
    "storage": False,
    "checkpoint": "CP-FINAL",
}


class Clock:
    def __init__(self):
        self.now = datetime(2026, 10, 1, 12, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def app_factory(tmp_path, clock):
    def make(**settings_kw):
        settings = Settings(data_dir=tmp_path, secret_key="test-secret", clock=clock, run_worker=False,
                            **settings_kw)
        application = create_app(settings)
        from solarpath.domain.users import create_user

        with application.state.session_factory() as s:
            for name, role in USERS.items():
                create_user(s, name, PW, role)
            s.commit()
        return application

    return make


@pytest.fixture
def app(app_factory):
    return app_factory()


class Session:
    """A logged-in (or anonymous) HTTP client with CSRF handling."""

    def __init__(self, app, username=None):
        self.c = TestClient(app, base_url="http://testserver")
        self.csrf = None
        if username:
            r = self.c.post("/login", data={"username": username, "password": PW})
            assert r.status_code == 200, r.text
            self.csrf = r.json()["csrf_token"]

    def _h(self, h=None):
        h = dict(h or {})
        if self.csrf and "X-CSRF-Token" not in h:
            h["X-CSRF-Token"] = self.csrf
        return h

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def post(self, url, **kw):
        kw["headers"] = self._h(kw.get("headers"))
        return self.c.post(url, **kw)

    def delete(self, url, **kw):
        kw["headers"] = self._h(kw.get("headers"))
        return self.c.delete(url, **kw)

    def patch(self, url, **kw):
        kw["headers"] = self._h(kw.get("headers"))
        return self.c.patch(url, **kw)


@pytest.fixture
def login(app):
    return lambda username=None: Session(app, username)


@pytest.fixture
def project(login):
    """A complete project 'P' owned by coord1 with rev1 as reviewer."""
    s = login("coord1")
    r = s.post("/projects", json={**FULL_CONTEXT, "members": ["rev1"]})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def pdf_bytes(pages=1, *, js=False, open_action=False, encrypt=False, launch=False):
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=612, height=792)
    if js:
        w.add_js("app.alert('x');")
    if open_action:
        from pypdf.generic import DictionaryObject, NameObject, TextStringObject

        w._root_object[NameObject("/OpenAction")] = DictionaryObject(
            {NameObject("/S"): NameObject("/URI"), NameObject("/URI"): TextStringObject("http://example.com")}
        )
    if launch:
        from pypdf.generic import DictionaryObject, NameObject, TextStringObject

        w._root_object[NameObject("/AA")] = DictionaryObject(
            {NameObject("/WC"): DictionaryObject({NameObject("/S"): NameObject("/Launch"),
                                                  NameObject("/F"): TextStringObject("calc.exe")})}
        )
    if encrypt:
        w.encrypt("secret")
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def upload(s, pid, data, *, slot="APP", name="a.pdf", supersedes=None, ctype="application/pdf"):
    form = {"slot": slot}
    if supersedes is not None:
        form["supersedes"] = str(supersedes)
    return s.post(f"/projects/{pid}/documents", data=form, files={"file": (name, data, ctype)})


# ---------------------------------------------------------------- Increment C helpers
import csv  # noqa: E402
import json  # noqa: E402

ACCEPTANCE = {"P04", "P08", "P12", "P16", "P20", "P24"}  # locked: never opened during development
MANIFEST = list(csv.DictReader((ROOT / "data/manifest.csv").open()))
ORACLE = {p.stem: json.loads(p.read_text()) for p in (ROOT / "data/oracle").glob("P*.json")}
DEV_VAL = sorted(p for p in ORACLE if p not in ACCEPTANCE)
SLOT_ORDER = ["APP", "EQS", "SLD", "PMT", "HND"]


def load_pack(app, s, pid, proj, arrival="base"):
    """Upload the project's documents of one arrival kind and let the worker extract them."""
    ids = {}
    for row in MANIFEST:
        if row["project"] != proj or row["slot"] == "CLR" or row["arrival"] != arrival:
            continue
        sup = None
        if row["supersedes"]:
            sup = ids.get(row["supersedes"]) or find_doc(s, pid, row["slot"])
        r = upload(s, pid, (ROOT / "data" / row["filename"]).read_bytes(), slot=row["slot"],
                   name=row["filename"].split("/")[-1], supersedes=sup)
        assert r.status_code in (200, 201), (row["doc_id"], r.text)
        ids[row["doc_id"]] = r.json()["document_id"]
    app.state.worker.run_pending()
    return ids


def find_doc(s, pid, slot):
    docs = [d for d in s.get(f"/projects/{pid}/documents").json() if d["slot"] == slot and d["is_current"]]
    return docs[0]["id"] if docs else None


def review_all(rev, pid, reason="checked against the source page"):
    obs = rev.get(f"/projects/{pid}/observations").json()
    ids = [o["id"] for o in obs if o["required"] and o["review_state"] not in ("Accepted", "Corrected")]
    if ids:
        r = rev.post(f"/projects/{pid}/decisions/bulk", json={"observation_ids": ids, "action": "accept",
                                                              "reason": reason})
        assert r.status_code == 200, r.text
    return len(ids)


def open_flags(s, pid):
    return [f for f in s.get(f"/projects/{pid}/flags").json() if f["state"] == "Open"]


def flag_key(f):
    return (f["rule_id"], f["severity"], f["field"], sorted(f["docs"]), f["status"])


def new_project(login, who="coord1", **ctx):
    s = login(who)
    r = s.post("/projects", json={**FULL_CONTEXT, "members": ["rev1"], **ctx})
    assert r.status_code == 201, r.text
    return s, r.json()["id"]

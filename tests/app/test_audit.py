"""TC-21 (FR-21): append-only audit trail without secrets or document text."""
import sqlite3

import pytest

from .conftest import PACK, PW, pdf_bytes, upload


def test_ordered_events_for_upload_revision_and_refusal(login, project):
    s = login("coord1")
    v1 = upload(s, project, pdf_bytes(1), slot="EQS").json()
    upload(s, project, pdf_bytes(2), slot="EQS", supersedes=v1["document_id"])
    upload(s, project, b"junk", slot="SLD", name="x.pdf")
    ev = s.get(f"/projects/{project}/audit").json()
    actions = [(e["action"], e["outcome"]) for e in ev]
    assert actions == [
        ("project.create", "ok"),
        ("document.upload", "ok"),
        ("document.upload", "ok"),
        ("document.upload", "rejected"),
    ]
    assert [e["id"] for e in ev] == sorted(e["id"] for e in ev)
    for e in ev:
        assert e["actor"] == "coord1" and e["utc"].startswith("2026-10-01T12:00:00")
    rev = ev[2]
    assert rev["versions"] == {"version": 2, "supersedes": v1["document_id"]}
    assert ev[3]["reason"]


def test_audit_has_no_secrets_or_document_text(login, project, app, tmp_path):
    s = login("coord1")
    raw = (PACK / "P01" / "P01-APP-v1.pdf").read_bytes()
    upload(s, project, raw, slot="APP", name="Theo-Brightwater-form.pdf")
    login().c.post("/login", data={"username": "coord1", "password": "wrong-pass-123"})
    db = sqlite3.connect(tmp_path / "solarpath.db")
    dump = " ".join(str(v) for row in db.execute("select * from audit_event") for v in row)
    for banned in (PW, "wrong-pass-123", "secret-key", "test-secret", "Brightwater", "ECS-26"):
        assert banned not in dump
    assert "login" in dump  # failed login is recorded, without the password


def test_audit_table_is_append_only(login, project, tmp_path, app):
    login("coord1")  # ensure something exists
    db = sqlite3.connect(tmp_path / "solarpath.db")
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("update audit_event set outcome='ok'")
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("delete from audit_event")

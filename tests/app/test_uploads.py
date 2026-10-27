"""TC-03 to TC-06 (FR-03 to FR-06): validation, hashing, duplicates, revisions."""
import csv
import hashlib

import pytest

from .conftest import PACK, ROOT, pdf_bytes, upload


def counts(login, project):
    docs = login("coord1").get(f"/projects/{project}/documents").json()
    return len(docs)


# ---------------------------------------------------------------- TC-03
BAD = {
    "mislabeled": (b"GIF89a not a pdf at all", "image.pdf", "magic|signature"),
    "encrypted": (pdf_bytes(encrypt=True), "enc.pdf", "encrypt"),
    "javascript": (pdf_bytes(js=True), "js.pdf", "javascript|script|action"),
    "open_action": (pdf_bytes(open_action=True), "oa.pdf", "action"),
    "launch": (pdf_bytes(launch=True), "launch.pdf", "launch|action"),
    "too_many_pages": (pdf_bytes(pages=21), "long.pdf", "pages"),
    "too_big": (pdf_bytes() + b"\0" * (10 * 1024 * 1024 + 1), "big.pdf", "size|large|MiB"),
}


@pytest.mark.parametrize("kind", list(BAD))
def test_invalid_files_are_rejected_with_a_reason_and_leave_nothing(login, project, kind):
    data, name, reason = BAD[kind]
    s = login("coord1")
    r = upload(s, project, data, name=name)
    assert r.status_code == 422
    import re

    assert re.search(reason, r.json()["reason"], re.I), r.json()
    assert counts(login, project) == 0
    assert s.get(f"/projects/{project}/jobs").json() == []


def test_boundary_values_are_accepted(login, project):
    s = login("coord1")
    assert upload(s, project, pdf_bytes(pages=20), slot="APP").status_code == 201
    exactly = pdf_bytes() + b"\0" * (10 * 1024 * 1024 - len(pdf_bytes()))
    assert len(exactly) == 10 * 1024 * 1024
    assert upload(s, project, exactly, slot="EQS").status_code == 201


def test_unknown_slot_rejected(login, project):
    assert upload(login("coord1"), project, pdf_bytes(), slot="XXX").status_code == 422


def test_every_pack_pdf_is_accepted(login, project):
    s = login("coord1")
    files = sorted(PACK.glob("P*/*.pdf"))
    assert len(files) == 125
    # one project per upload batch would be slow; accept all in one project using unique
    # (slot, bytes): revisions are explicit, so use a fresh project per source project.
    from .conftest import FULL_CONTEXT

    by_proj = {}
    for f in files:
        by_proj.setdefault(f.parent.name, []).append(f)
    for fs in by_proj.values():
        pid = s.post("/projects", json=FULL_CONTEXT).json()["id"]
        last = {}
        for f in sorted(fs, key=lambda p: p.name):
            slot = f.name.split("-")[1]
            r = upload(s, pid, f.read_bytes(), slot=slot, name=f.name, supersedes=last.get(slot))
            assert r.status_code in (200, 201), (f.name, r.text)
            last[slot] = r.json()["document_id"]


# ---------------------------------------------------------------- TC-04
def test_stored_hash_equals_manifest_and_bytes_are_unchanged(login, project, app):
    s = login("coord1")
    rows = [r for r in csv.DictReader((ROOT / "data/manifest.csv").open()) if r["project"] == "P01"]
    assert len(rows) == 5
    for row in rows:
        raw = (ROOT / "data" / row["filename"]).read_bytes()
        r = upload(s, project, raw, slot=row["slot"], name=row["filename"].split("/")[-1])
        assert r.status_code == 201
        meta = s.get(f"/projects/{project}/documents/{r.json()['document_id']}").json()
        assert meta["sha256"] == row["sha256"] == hashlib.sha256(raw).hexdigest()
        assert meta["size"] == int(row["bytes"]) and meta["pages"] == int(row["pages"])
        assert meta["slot"] == row["slot"] and meta["version"] == 1
        assert meta["uploader"] == "coord1" and meta["received_utc"].startswith("2026-10-01T12:00:00")
        assert meta["state"] == "Registered" or meta["state"] == "Queued"
        stored = s.get(f"/projects/{project}/documents/{meta['id']}/file")
        assert stored.content == raw


def test_stored_file_is_write_once_and_named_by_hash(login, project, app, tmp_path):
    s = login("coord1")
    raw = pdf_bytes(2)
    upload(s, project, raw)
    blobs = list((tmp_path / "blobs").rglob("*"))
    files = [b for b in blobs if b.is_file()]
    assert len(files) == 1 and files[0].name.startswith(hashlib.sha256(raw).hexdigest())
    assert not (files[0].stat().st_mode & 0o222)  # read-only on disk


# ---------------------------------------------------------------- TC-05
def test_duplicate_returns_existing_ids_whatever_the_filename(login, project):
    s = login("coord1")
    raw = pdf_bytes(2)
    a = upload(s, project, raw, name="one.pdf").json()
    b = upload(s, project, raw, name="renamed-copy.pdf")
    assert b.status_code == 200
    b = b.json()
    assert b["duplicate"] is True
    assert (b["document_id"], b["job_id"]) == (a["document_id"], a["job_id"])
    assert counts(login, project) == 1
    assert len(s.get(f"/projects/{project}/jobs").json()) == 1


def test_same_bytes_in_another_project_is_independent_and_leaks_nothing(login, project):
    from .conftest import FULL_CONTEXT

    s1, s2 = login("coord1"), login("coord2")
    raw = pdf_bytes(2)
    a = upload(s1, project, raw, name="secret-name.pdf").json()
    other = s2.post("/projects", json={**FULL_CONTEXT, "installer_project_id": "OTHER"}).json()["id"]
    r = upload(s2, other, raw, name="mine.pdf")
    assert r.status_code == 201
    b = r.json()
    assert b["duplicate"] is False and b["document_id"] != a["document_id"]
    assert "secret-name" not in r.text and "project" not in r.text
    assert s2.get(f"/projects/{project}/documents").status_code == 403


# ---------------------------------------------------------------- TC-06
def test_revision_appends_a_version_and_keeps_the_old_one(login, project):
    s = login("coord1")
    v1 = upload(s, project, pdf_bytes(1), slot="EQS").json()
    v2 = upload(s, project, pdf_bytes(2), slot="EQS", supersedes=v1["document_id"])
    assert v2.status_code == 201
    v2 = v2.json()
    docs = {d["id"]: d for d in s.get(f"/projects/{project}/documents").json()}
    assert docs[v1["document_id"]]["is_current"] is False
    assert docs[v2["document_id"]]["is_current"] is True
    assert docs[v2["document_id"]]["version"] == 2
    assert docs[v2["document_id"]]["supersedes_id"] == v1["document_id"]
    assert docs[v1["document_id"]]["sha256"] != docs[v2["document_id"]]["sha256"]
    # both stay retrievable
    assert s.get(f"/projects/{project}/documents/{v1['document_id']}/file").content == pdf_bytes(1)
    assert s.get(f"/projects/{project}/documents/{v2['document_id']}/file").content == pdf_bytes(2)


def test_new_bytes_in_an_occupied_slot_need_an_explicit_revision(login, project):
    s = login("coord1")
    upload(s, project, pdf_bytes(1), slot="EQS")
    r = upload(s, project, pdf_bytes(2), slot="EQS")
    assert r.status_code == 409
    assert counts(login, project) == 1


def test_supersedes_must_be_the_current_version_of_the_same_slot(login, project):
    s = login("coord1")
    a = upload(s, project, pdf_bytes(1), slot="EQS").json()
    b = upload(s, project, pdf_bytes(1, js=False) + b"\n%x", slot="SLD").json()
    assert upload(s, project, pdf_bytes(3), slot="EQS", supersedes=b["document_id"]).status_code == 422
    v2 = upload(s, project, pdf_bytes(3), slot="EQS", supersedes=a["document_id"])
    assert v2.status_code == 201
    stale = upload(s, project, pdf_bytes(4), slot="EQS", supersedes=a["document_id"])
    assert stale.status_code == 409  # a is no longer current


def test_source_viewer_returns_page_text(login, project):
    s = login("coord1")
    raw = (PACK / "P01" / "P01-APP-v1.pdf").read_bytes()
    d = upload(s, project, raw, slot="APP").json()["document_id"]
    p = s.get(f"/projects/{project}/documents/{d}/pages/1")
    assert p.status_code == 200
    assert p.json()["page"] == 1 and "ECS-26" in p.json()["text"]
    assert s.get(f"/projects/{project}/documents/{d}/pages/2").status_code == 404

"""Backup and restore (NFR-15): database plus stored files, verified by hashes and row counts."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from pathlib import Path

from .config import Settings

TREES = ("blobs", "reports")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _db_facts(db_path: Path) -> tuple[dict, str]:
    con = sqlite3.connect(db_path)
    try:
        tables = [r[0] for r in con.execute("select name from sqlite_master where type='table' order by name")]
        counts = {t: con.execute(f"select count(*) from {t}").fetchone()[0] for t in tables}
        digest = hashlib.sha256("\n".join(con.iterdump()).encode()).hexdigest()
        return counts, digest
    finally:
        con.close()


def backup(settings: Settings, dest: Path) -> dict:
    dest = Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise ValueError("backup folder must be empty")
    dest.mkdir(parents=True, exist_ok=True)
    src, dst = sqlite3.connect(settings.db_path), sqlite3.connect(dest / "solarpath.db")
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    files = {}
    for tree in TREES:
        root = settings.data_dir / tree
        for f in sorted(root.rglob("*")) if root.exists() else []:
            if f.is_file():
                rel = f.relative_to(settings.data_dir)
                (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dest / rel)
                (dest / rel).chmod(0o644)
                files[str(rel)] = _sha(f)
    counts, digest = _db_facts(dest / "solarpath.db")
    manifest = {"files": files, "row_counts": counts, "db_digest": digest}
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True))
    return manifest


def restore(settings: Settings, src: Path) -> dict:
    src = Path(src)
    manifest = json.loads((src / "manifest.json").read_text())
    for rel, digest in manifest["files"].items():  # verify the backup itself before touching live data
        if not (src / rel).exists() or _sha(src / rel) != digest:
            raise ValueError(f"hash mismatch in backup file {rel}; restore refused")
    counts, digest = _db_facts(src / "solarpath.db")
    if counts != manifest["row_counts"] or digest != manifest["db_digest"]:
        raise ValueError("hash or row-count mismatch in the backup database; restore refused")
    for tree in TREES:
        shutil.rmtree(settings.data_dir / tree, ignore_errors=True)
        if (src / tree).exists():
            shutil.copytree(src / tree, settings.data_dir / tree)
            for f in (settings.data_dir / tree).rglob("*"):
                if f.is_file():
                    f.chmod(0o444)  # stored files stay write-once
    live, snap = sqlite3.connect(settings.db_path), sqlite3.connect(src / "solarpath.db")
    snap.backup(live)  # in place, so open connections keep a valid file
    live.close()
    snap.close()
    got_counts, got_digest = _db_facts(settings.db_path)
    ok = got_counts == manifest["row_counts"] and got_digest == manifest["db_digest"]
    ok = ok and all(_sha(settings.data_dir / rel) == d for rel, d in manifest["files"].items())
    if not ok:
        raise ValueError("verification after restore failed")
    return {"verified": True, "row_counts": got_counts}

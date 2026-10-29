"""Planted-bug check: do the tests notice when the code is wrong?

Each entry breaks one line in a throw-away copy of `src/`, runs the test file that should guard it,
and expects at least one failure. The real `src/` is never edited. Results go to
docs/evidence/planted_bugs.md.

    .venv/bin/python tools/planted_bugs.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BUGS = [  # id, what it breaks, file, original text, broken text, guarding test file
    ("PB-01", "Role check dropped from authorization (FR-02)", "src/solarpath/domain/access.py",
     "if m is None or m.role not in PERMITTED[action] or user.role not in PERMITTED[action]:",
     "if m is None:", "tests/app/test_access.py"),
    ("PB-02", "Duplicate upload stored twice (FR-05)", "src/solarpath/domain/documents.py",
     "if existing is not None:  # FR-05", "if False:  # FR-05", "tests/app/test_uploads.py"),
    ("PB-03", "PDF open actions accepted (NFR-03)", "src/solarpath/domain/pdfcheck.py",
     'if "/OpenAction" in root or "/AA" in root:', "if False:", "tests/app/test_uploads.py"),
    ("PB-04", "R-04 DC tolerance widened from 0.01 to 1 kW", "src/solarpath/domain/rules.py",
     'DC_TOLERANCE_KW = Decimal("0.01")', 'DC_TOLERANCE_KW = Decimal("1.00")', "tests/app/test_rules.py"),
    ("PB-05", "Readiness guard ignores Blocking flags (FR-17)", "src/solarpath/domain/review.py",
     "        if f.severity in rules.BLOCKING:\n            reasons.append",
     "        if False:\n            reasons.append", "tests/app/test_review.py"),
    ("PB-06", "Overdue test reversed (FR-16)", "src/solarpath/domain/review.py",
     'if t.state == "Open" and t.due < today:', 'if t.state == "Open" and t.due > today:',
     "tests/app/test_review.py"),
    ("PB-07", "Accepted -> Stale transition removed (SM-01)", "src/solarpath/domain/states.py",
     '("Accepted", "Stale"), ', "", "tests/app/test_conformance.py"),
    ("PB-08", "Work list sorted latest due first", "src/solarpath/domain/review.py",
     'rows.sort(key=lambda r: (r["due"], r["project"], r["task_id"]))',
     'rows.sort(key=lambda r: (r["due"], r["project"], r["task_id"]), reverse=True)',
     "tests/app/test_worklist.py"),
    ("PB-09", "Rules judge documents still being read (BUG-16)", "src/solarpath/domain/facts.py",
     "return self.has_doc(slot) and not self.unreadable(slot) and not self.pending(slot)",
     "return self.has_doc(slot) and not self.unreadable(slot)", "tests/app/test_rules.py"),
    ("PB-10", "Queue screen starts using rule severity logic", "src/solarpath/web/ui.py",
     'rule_ids=[r["id"] for r in rules.RULEPACK["rules"]])',
     'rule_ids=[r["id"] for r in rules.RULEPACK["rules"] if rules.BLOCKING])', "tests/app/test_layers.py"),
    ("PB-11", "Superseded document versions can be re-extracted (FR-20)", "src/solarpath/domain/documents.py",
     "if current is None or current.id != doc.id:", "if current is None:", "tests/app/test_review.py"),
    ("PB-12", "Repeated re-run queues duplicate jobs", "src/solarpath/domain/documents.py",
     "    if active is not None:\n        return active, False", "    if False:\n        return active, False",
     "tests/app/test_review.py"),
]


def make_copy(tmp: Path) -> Path:
    repo = tmp / "repo"
    repo.mkdir()
    for name in ("src", "tests"):
        shutil.copytree(ROOT / name, repo / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("data", "registers", "models", "docs", "tools"):
        (repo / name).symlink_to(ROOT / name)
    shutil.copy(ROOT / "pyproject.toml", repo)
    return repo


def run(repo: Path, test: str) -> tuple[int, str]:
    p = subprocess.run([sys.executable, "-m", "pytest", test, "-q", "-x", "-p", "no:cacheprovider"],
                       cwd=repo, capture_output=True, text=True, timeout=900)
    return p.returncode, (p.stdout.strip().splitlines() or ["(no output)"])[-1]


def main() -> int:
    rows, caught = [], 0
    with tempfile.TemporaryDirectory() as tmp:
        repo = make_copy(Path(tmp))
        for bug_id, what, rel, old, new, test in BUGS:
            path = repo / rel
            original = path.read_text()
            if original.count(old) != 1:
                raise SystemExit(f"{bug_id}: the original text must appear exactly once in {rel}")
            control, _ = run(repo, test)
            path.write_text(original.replace(old, new))
            code, last = run(repo, test)
            path.write_text(original)
            ok = control == 0 and code != 0
            caught += ok
            rows.append(f"| {bug_id} | {what} | `{rel.removeprefix('src/solarpath/')}` | `{test}` | "
                        f"{'Caught' if ok else 'NOT caught'} | {last} |")
            print(rows[-1])
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = ROOT / "docs/evidence/planted_bugs.md"
    out.write_text(
        "# Planted-bug check (generated by tools/planted_bugs.py)\n\n"
        f"Run {stamp}. Each bug is planted alone in a temporary copy of `src/`; the guarding test file is run "
        "once clean (must pass) and once with the bug (must fail).\n\n"
        f"**Caught: {caught} of {len(BUGS)}.**\n\n"
        "| ID | Planted bug | File | Guarding tests | Result | pytest summary with the bug |\n"
        "|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
    print(f"Caught {caught} of {len(BUGS)}; written to {out.relative_to(ROOT)}")
    return 0 if caught == len(BUGS) else 1


if __name__ == "__main__":
    raise SystemExit(main())

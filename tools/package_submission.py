"""Build the distributable source and deliverables ZIP without runtime/private files.

Usage: python tools/package_submission.py /path/to/SolarPath_Final_Submission.zip
"""

import argparse
import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIRECTORIES = {"src", "tests", "data", "models", "registers", "tools", "docs", ".github", ".devcontainer"}
FILES = {
    "README.md",
    "LICENSE",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "Makefile",
    "Dockerfile",
    ".dockerignore",
    ".gitignore",
    ".env.example",
    "pyproject.toml",
    "requirements-lock.txt",
    "requirements-app.txt",
    "CHANGELOG.md",
    "CODE_OF_CONDUCT.md",
}
EXCLUDE = {".git", ".venv", "var", "sources_cache", "__pycache__", ".pytest_cache", "node_modules", ".DS_Store"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    dest = args.output.resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    files = {}
    import subprocess

    try:  # package exactly what git tracks, so ignored local files (locks, caches, credentials) never ship
        tracked = [
            ROOT / x for x in subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT, text=True).split("\0") if x
        ]
    except Exception:
        tracked = list(ROOT.rglob("*"))
    for p in tracked:
        rel = p.relative_to(ROOT)
        if not p.is_file() or p.is_symlink() or EXCLUDE.intersection(rel.parts):
            continue
        if rel.parts[0] not in DIRECTORIES and str(rel) not in FILES:
            continue
        if p.suffix in {".pyc", ".zip", ".db", ".sqlite", ".sqlite3", ".webm"} or p.name in {
            ".env",
            "demo_users.txt",
            "secret_key",
        }:
            continue
        if p.resolve() == dest:
            continue
        files[rel.as_posix()] = p.read_bytes()
    required = [
        "README.md",
        "LICENSE",
        "src/solarpath/__main__.py",
        "docs/report/out/SolarPath_Final_Solution_Design_Report.pdf",
        "docs/presentation/SolarPath_Final_Presentation.pptx",
        "docs/presentation/SolarPath_Final_Presentation.pdf",
        "docs/evidence/final_validation.md",
        "docs/demo/SolarPath_demo.mp4",
        "docs/model_card.md",
    ]
    for name in required:
        assert name in files, name
    files["START_HERE.txt"] = b"""SolarPath final project submission
Tanvir Anjum Joarder - Z23981706

1. Read README.md for setup and scope.
2. Read docs/report/out/SolarPath_Final_Solution_Design_Report.pdf.
3. Open docs/presentation/SolarPath_Final_Presentation.pptx or its PDF.
4. Follow docs/demo_script.md and inspect docs/evidence/final_validation.md.
5. Watch docs/demo/SolarPath_demo.mp4 (1 min 59 s explainer) or SolarPath_full_walkthrough.mp4 (8 min 46 s).
6. Use docs/FINAL_SUBMISSION.md for the deliverable-by-deliverable checklist.

The package contains the complete distributable project, including historical
baselines. Passwords, real runtime databases, caches and installed dependencies
are deliberately excluded. Install dependencies with make setup.

SHA256SUMS.txt lists the packaged files and their hashes.
"""
    files["SHA256SUMS.txt"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items())
    ).encode()
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(files.items()):
            z.writestr("SolarPath/" + name, data)
    with zipfile.ZipFile(dest) as z:
        assert z.testzip() is None
        for name, data in files.items():
            assert z.read("SolarPath/" + name) == data, name
    print(
        f"{dest}\n{len(files)} files; {dest.stat().st_size:,} bytes\n"
        f"SHA256 {hashlib.sha256(dest.read_bytes()).hexdigest()}"
    )


if __name__ == "__main__":
    main()

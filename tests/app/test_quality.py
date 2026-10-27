"""QT-01, QT-17, QT-18 and ground-truth isolation for Increment A."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "solarpath"


def test_application_code_never_references_oracle_or_events():
    # Master prompt rule 7: ground truth is never readable by the application.
    for f in SRC.rglob("*.py"):
        text = f.read_text()
        assert not re.search(r"oracle|data/events|\"events\"", text, re.I), f


def test_no_secrets_committed():
    for f in list(SRC.rglob("*.py")) + [ROOT / ".env.example"]:
        text = f.read_text()
        assert not re.search(r"(api[_-]?key|sk-[A-Za-z0-9]{10,})\s*=\s*['\"]?[A-Za-z0-9]{8,}", text, re.I), f


def test_documented_two_command_setup_and_dockerfile_exist():
    mk = (ROOT / "Makefile").read_text()
    assert re.search(r"^setup:", mk, re.M) and re.search(r"^run:", mk, re.M)
    assert "python3.12" in mk
    assert (ROOT / "Dockerfile").read_text().startswith("FROM python:3.12")
    assert (ROOT / ".env.example").exists()

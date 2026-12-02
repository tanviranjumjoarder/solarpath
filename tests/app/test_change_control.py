"""NFR-14 / AIR-07: no prompt, schema, price table or rule pack changes without a version and a change record.

registers/ai_change_register.yaml lists every controlled item with its version, the SHA-256 of its current content,
the change-log entry that introduced it and the validation run that measured it. This test recomputes the hashes:
editing a prompt or the rule pack without bumping its version and adding a register entry fails CI.
"""
import hashlib
import json
from pathlib import Path

import yaml

from solarpath.adapters import claude, gemini

ROOT = Path(__file__).resolve().parents[2]
REGISTER = ROOT / "registers" / "ai_change_register.yaml"
RULE_PACK = ROOT / "src" / "solarpath" / "rulepack" / "RP-1.0.yaml"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def current() -> dict[str, tuple[str, str]]:
    """Each controlled item: (version in the code, hash of its content)."""
    prices = {m: [str(a), str(b)] for m, (a, b) in claude.PRICES.items()}
    return {
        "prompt:extract": (claude.PROMPT_VERSION, sha(claude.EXTRACT_SYSTEM)),
        "prompt:slot": (claude.SLOT_PROMPT_VERSION, sha(claude.SLOT_SYSTEM)),
        "prompt:explain": (claude.EXPLAIN_PROMPT_VERSION, sha(claude.EXPLAIN_SYSTEM)),
        "schema:extract": (claude.PROMPT_VERSION, sha(json.dumps(claude._schema_for_model(), sort_keys=True))),
        "prices:anthropic": ("prices-anthropic-1", sha(json.dumps(prices, sort_keys=True))),
        "prices:gemini": ("prices-gemini-1", sha(json.dumps({m: [str(a), str(b)] for m, (a, b)
                                                              in gemini.PRICES.items()}, sort_keys=True))),
        "rulepack": (yaml.safe_load(RULE_PACK.read_text())["id"], sha(RULE_PACK.read_text())),
    }


def register() -> dict[str, list[dict]]:
    return yaml.safe_load(REGISTER.read_text())["items"]


def test_every_controlled_item_matches_its_latest_registered_version():
    reg = register()
    for item, (version, digest) in current().items():
        assert item in reg, f"{item} is not in {REGISTER.name}"
        latest = reg[item][-1]
        assert latest["version"] == version, (
            f"{item}: code says {version}, register's latest is {latest['version']}; add a register entry")
        assert latest["sha256"] == digest, (
            f"{item} changed without a new version: bump the version, log the change and re-run validation")


def test_every_entry_has_a_logged_change_and_existing_validation():
    log = (ROOT / "docs" / "change_log.md").read_text()
    for item, entries in register().items():
        for e in entries:
            assert f"| {e['change_record']} |" in log, f"{item} {e['version']}: {e['change_record']} not in log"
            assert (ROOT / e["validation"]).exists(), f"{item} {e['version']}: {e['validation']} is missing"


def test_live_evaluation_used_the_current_extraction_prompt():
    summary = json.loads((ROOT / "docs" / "evidence" / "evaluation_B.json").read_text())["summary"]
    assert summary["prompt_version"] == claude.PROMPT_VERSION

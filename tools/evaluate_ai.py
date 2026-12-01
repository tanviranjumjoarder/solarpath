"""Condition B: the GenAI extractor on the locked acceptance set (the run decision D6 deferred for lack of a key).

Runs the same six projects, through the same application path and the same scoring as tools/evaluate.py
(condition A), with one change: candidates come from ClaudeExtractor instead of the deterministic reader.
Every candidate still passes the schema check and the literal-support check (a value that is not on its
cited page becomes Unsupported), the rules, and a simulated reviewer who accepts required values as shown.
The rules are not changed and nothing is tuned: the acceptance set stays locked.

    python tools/evaluate_ai.py                    # print the plan; makes no call
    python tools/evaluate_ai.py --mock             # whole pipeline, no network (writes evaluation_B_mock.*)
    python tools/evaluate_ai.py --live --model claude-sonnet-5-5 --budget-usd 5
                                                   # paid calls; needs ANTHROPIC_API_KEY (writes evaluation_B.*)

The run stops starting new projects once the recorded cost reaches --budget-usd, and the application's own
per-project cost cap (NFR-12) applies inside each project. Failures are recorded, never retried by hand.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import sys
import tempfile
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import evaluate as cond_a  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

from solarpath.adapters.claude import PROMPT_VERSION, CallRecord  # noqa: E402
from solarpath.adapters.providers import selected  # noqa: E402
from solarpath.config import Settings  # noqa: E402
from solarpath.db import AiCall, Job, Observation  # noqa: E402
from solarpath.domain.reader import DeterministicReader  # noqa: E402
from solarpath.domain.users import create_user  # noqa: E402
from solarpath.web.app import create_app  # noqa: E402

PLANTED = " [not on page]"


class ReplayAI:
    """Stand-in for the model in --mock runs: the deterministic reader's candidates, with one value per
    document changed so that it is no longer on its page. It exercises the AI path (cost records, the
    literal-support check, scoring) without a network call."""

    name = "mock-ai"
    version = "mock-1"
    uses_ai = True

    def __init__(self):
        self.last_call: CallRecord | None = None

    def extract(self, req):
        self.last_call = CallRecord("extract", "mock", self.version, 0, 0, Decimal("0"), "ok", "mock")
        out = DeterministicReader().extract(req)
        for o in out["observations"]:
            if o["value_status"] == "Present" and o["raw_text"]:
                o["raw_text"] = o["raw_text"] + PLANTED
                break
        return out


def _max_id(s, col) -> int:
    return s.scalar(select(func.max(col))) or 0


def run(model: str, projects: list[str], budget: Decimal, mock: bool, out_dir: Path,
        provider: str = "anthropic") -> dict:
    n_fp = cond_a.verify_fingerprint()
    rows = list(csv.DictReader((cond_a.DATA / "manifest.csv").open()))
    tmp = Path(tempfile.mkdtemp(prefix="solarpath-evalB-"))
    extractor = selected(provider)[3][0]
    factory = ReplayAI if mock else (lambda: extractor(model=model))
    settings = Settings(data_dir=tmp, secret_key="evaluation-only", run_worker=False, extractor_factory=factory,
                        ai_batch_cap_usd=str(budget))
    app = create_app(settings)
    f = app.state.session_factory
    with f() as s:
        coord = create_user(s, "eval_coordinator", "evaluation-only", "coordinator")
        rev = create_user(s, "eval_reviewer", "evaluation-only", "reviewer")
        s.commit()
    results, skipped, spent = [], [], Decimal("0")
    for proj in projects:
        if spent >= budget:
            skipped.append(proj)
            continue
        with f() as s:
            marks = (_max_id(s, AiCall.id), _max_id(s, Observation.id), _max_id(s, Job.id))
        oracle = json.loads((cond_a.DATA / "oracle" / f"{proj}.json").read_text())
        r = cond_a.run_project(app, settings, proj, oracle, rows, coord, rev)
        with f() as s:
            calls = list(s.scalars(select(AiCall).where(AiCall.id > marks[0])))
            obs = list(s.scalars(select(Observation).where(Observation.id > marks[1],
                                                           Observation.extractor != "deterministic")))
            jobs = list(s.scalars(select(Job).where(Job.id > marks[2])))
        cost = sum((Decimal(c.cost_usd) for c in calls), Decimal("0"))
        spent += cost
        r["ai"] = {
            "calls": len(calls),
            "outcomes": dict(Counter(c.outcome for c in calls)),
            "served_by": sorted({c.served_by for c in calls if c.served_by}),
            "input_tokens": sum(c.input_tokens for c in calls),
            "output_tokens": sum(c.output_tokens for c in calls),
            "cost_usd": str(cost),
            "candidates": len(obs),
            "not_on_cited_page": [f"{o.field}: {o.raw_text!r} (p.{o.page})" for o in obs
                                  if o.raw_text and o.literal_support is False],
            "quarantined_documents": sum(1 for j in jobs if j.quarantined),
            "failed_documents": sum(1 for j in jobs if j.state == "Failed" and not j.quarantined),
        }
        results.append(r)
    shutil.rmtree(tmp, ignore_errors=True)
    return summarize(model, mock, budget, n_fp, projects, results, skipped, out_dir)


def summarize(model, mock, budget, n_fp, projects, results, skipped, out_dir) -> dict:
    fm, ft = sum(r["fields"]["match"] for r in results), sum(r["fields"]["total"] for r in results)
    am, at = sum(r["abstention"]["correct"] for r in results), sum(r["abstention"]["total"] for r in results)
    ai = [r["ai"] for r in results]
    outcomes = Counter()
    for a in ai:
        outcomes.update(a["outcomes"])
    summary = {
        "condition": "B: GenAI extractor + RP-1.0, reviewer accepts candidates as shown",
        "mode": "mock (no network)" if mock else "live",
        "model": "mock" if mock else model,
        "served_by": sorted({m for a in ai for m in a["served_by"]}),
        "prompt_version": ReplayAI.version if mock else PROMPT_VERSION,
        "budget_usd": str(budget),
        "fingerprint_entries_verified": n_fp,
        "projects_run": [r["project"] for r in results],
        "projects_skipped_for_budget": skipped,
        "field_exact_match": [fm, ft],
        "correct_abstention": [am, at],
        "expected_flags": sum(len(r["flags"]["expected"]) for r in results),
        "missed_flags": sum(len(r["flags"]["missed"]) for r in results),
        "false_flags": sum(len(r["flags"]["false"]) for r in results),
        "false_ready": sum(r["false_ready"] for r in results),
        "ai_calls": sum(a["calls"] for a in ai),
        "call_outcomes": dict(outcomes),
        "input_tokens": sum(a["input_tokens"] for a in ai),
        "output_tokens": sum(a["output_tokens"] for a in ai),
        "cost_usd": str(sum((Decimal(a["cost_usd"]) for a in ai), Decimal("0"))),
        "candidates": sum(a["candidates"] for a in ai),
        "not_on_cited_page": sum(len(a["not_on_cited_page"]) for a in ai),
        "quarantined_documents": sum(a["quarantined_documents"] for a in ai),
        "failed_documents": sum(a["failed_documents"] for a in ai),
    }
    a_file = cond_a.OUT / "evaluation_A.json"
    cond_a_summary = json.loads(a_file.read_text())["summary"] if a_file.exists() else None
    stem = "evaluation_B_mock" if mock else "evaluation_B"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{stem}.json").write_text(json.dumps({"summary": summary, "projects": results}, indent=1,
                                                     default=str))
    (out_dir / f"{stem}.md").write_text(markdown(summary, results, cond_a_summary))
    return summary


def _rate(a, b):
    return f"{a / b:.1%}" if b else "n/a"


def markdown(sm: dict, results: list[dict], a: dict | None) -> str:
    fm, ft = sm["field_exact_match"]
    am, at = sm["correct_abstention"]
    a_fields = f"{a['field_exact_match'][0]} / {a['field_exact_match'][1]}" if a else "n/a"
    lines = [f"# Condition B: GenAI extractor on the locked acceptance set ({sm['mode']})", "",
             "Generated by tools/evaluate_ai.py. Same six projects, application path and scoring as condition A "
             "(tools/evaluate.py); only the extractor differs. Rules unchanged; nothing tuned.", "",
             f"Model: {sm['model']} (served by: {', '.join(sm['served_by']) or 'n/a'}). Prompt: "
             f"{sm['prompt_version']}. Budget: USD {sm['budget_usd']}. Fingerprint verified: "
             f"{sm['fingerprint_entries_verified']} entries.", "",
             "| Measure | Condition B | Condition A (deterministic reader) |", "|---|---|---|",
             f"| Field exact match (legible, non-null) | {fm} / {ft} ({_rate(fm, ft)}) | {a_fields} |",
             f"| Correct abstention (Unreadable, Ambiguous) | {am} / {at} ({_rate(am, at)}) | "
             f"{a['correct_abstention'][0]} / {a['correct_abstention'][1]} |" if a else
             f"| Correct abstention | {am} / {at} | n/a |",
             f"| Expected flags missed | {sm['missed_flags']} / {sm['expected_flags']} | "
             f"{a['missed_flags'] if a else 'n/a'} |",
             f"| False flags | {sm['false_flags']} | {a['false_flags'] if a else 'n/a'} |",
             f"| False-ready outcomes (target 0) | {sm['false_ready']} / {len(sm['projects_run'])} | "
             f"{a['false_ready'] if a else 'n/a'} |", "",
             "| AI control | Count |", "|---|---|",
             f"| Model calls (outcomes: {sm['call_outcomes'] or 'none'}) | {sm['ai_calls']} |",
             f"| Candidates returned | {sm['candidates']} |",
             f"| Values not on their cited page (marked Unsupported) | {sm['not_on_cited_page']} |",
             f"| Documents quarantined (failed the schema check) | {sm['quarantined_documents']} |",
             f"| Documents failed after two attempts (manual entry offered) | {sm['failed_documents']} |",
             f"| Tokens in / out | {sm['input_tokens']} / {sm['output_tokens']} |",
             f"| Recorded cost | USD {sm['cost_usd']} |", ""]
    if sm["projects_skipped_for_budget"]:
        lines += [f"Not run (budget reached): {', '.join(sm['projects_skipped_for_budget'])}.", ""]
    lines += ["## Recorded failures", ""]
    any_fail = False
    for r in results:
        items = ([f"value differs: {m}" for m in r["fields"]["mismatches"]]
                 + [f"not on cited page: {x}" for x in r["ai"]["not_on_cited_page"]]
                 + [f"missed flag: {x}" for x in r["flags"]["missed"]]
                 + [f"extra flag: {x}" for x in r["flags"]["false"]])
        if items:
            any_fail = True
            lines.append(f"**{r['project']}**")
            lines += [f"- {x}" for x in items]
            lines.append("")
    if not any_fail:
        lines += ["None.", ""]
    lines += ["The reviewer in this run is simulated and accepts every required value as shown, so nothing a "
              "person would catch is caught. Six synthetic projects cannot show accuracy on real installer "
              "documents."]
    return "\n".join(x for x in lines if x is not None) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="make paid model calls")
    mode.add_argument("--mock", action="store_true", help="run the pipeline with no network")
    ap.add_argument("--provider", choices=["anthropic", "gemini", "openai"],
                    default=os.environ.get("SOLARPATH_AI_PROVIDER", "anthropic"))
    ap.add_argument("--model", default=os.environ.get("SOLARPATH_AI_MODEL"))
    ap.add_argument("--budget-usd", default="5.00")
    ap.add_argument("--projects", default=",".join(cond_a.ACCEPTANCE))
    ap.add_argument("--out", type=Path, default=cond_a.OUT)
    args = ap.parse_args(argv)
    default_model, key_name, known_price, _ = selected(args.provider)
    args.model = args.model or default_model
    projects = [p.strip() for p in args.projects.split(",") if p.strip()]
    unknown = sorted(set(projects) - set(cond_a.ACCEPTANCE))
    if unknown:
        ap.error(f"only the locked acceptance projects can be used: {unknown}")
    try:
        budget = Decimal(args.budget_usd)
        if not budget.is_finite() or budget <= 0:
            raise ValueError
    except (InvalidOperation, ValueError):
        ap.error("budget must be a positive finite number")
    if not (args.live or args.mock):
        print(f"Plan: condition B on {', '.join(projects)} with {args.model}, budget USD {budget}.\n"
              "No call made. Add --mock for a no-network run, or --live to make paid calls.")
        return 0
    if args.live:
        if not args.model:
            ap.error("name the model with --model or SOLARPATH_AI_MODEL; no call made")
        if not known_price(args.model):
            ap.error(f"price unknown for {args.model}; no call made (NFR-12)")
        if not os.environ.get(key_name):
            ap.error(f"{key_name} is not set; no call made")
    summary = run(args.model, projects, budget, args.mock, args.out, args.provider)
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

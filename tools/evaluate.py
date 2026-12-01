"""One-time evaluation on the locked acceptance set (Phase 7, EVALUATE mode).

Condition A: deterministic reader + RP-1.0, run through the real application (upload, worker, rules,
readiness guard). A simulated reviewer accepts every required candidate as shown, with no corrections;
that is the harshest honest setting, because nothing a person would catch is caught.
Condition B (GenAI extractor): Not run - no API key (decision D6).
Condition C (timed manual review): Not run - optional, not chosen.

This script, not the application, reads data/oracle (master prompt rule 7). It refuses to run if the
acceptance files no longer match the fingerprint recorded before any extractor work.
Writes docs/evidence/evaluation_A.json and docs/evidence/evaluation.md.
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
import statistics
import sys
import tempfile
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sqlalchemy import select  # noqa: E402

from solarpath.config import Settings  # noqa: E402
from solarpath.db import Flag, Job, Observation  # noqa: E402
from solarpath.domain import documents, projects, review  # noqa: E402
from solarpath.domain import facts as fx  # noqa: E402
from solarpath.domain.users import create_user  # noqa: E402
from solarpath.web.app import create_app  # noqa: E402

DATA = ROOT / "data"
ACCEPTANCE = ["P04", "P08", "P12", "P16", "P20", "P24"]
OUT = ROOT / "docs" / "evidence"


def verify_fingerprint() -> int:
    rows = [ln.split() for ln in (DATA / "acceptance_fingerprint.txt").read_text().splitlines()
            if ln.strip() and not ln.startswith("#")]
    manifest = {r["doc_id"]: r for r in csv.DictReader((DATA / "manifest.csv").open())}
    for key, digest in rows:
        path = DATA / key if key.startswith("oracle/") else DATA / manifest[key]["filename"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"acceptance file changed since it was fingerprinted: {key}")
    return len(rows)


def norm(v):
    if v is None:
        return None
    s = " ".join(str(v).split())
    try:
        return str(Decimal(s).normalize())
    except InvalidOperation:
        return s


def run_project(app, settings, proj, oracle, rows, coord, rev):
    out = {"project": proj, "fields": {"match": 0, "total": 0, "mismatches": []},
           "abstention": {"correct": 0, "total": 0, "misses": []}, "latency_s": []}
    f = app.state.session_factory
    with f() as s:
        app_doc = next(r for r in rows if r["project"] == proj and r["slot"] == "APP" and r["arrival"] == "base")
        # The coordinator states the context; for jurisdiction they copy what the application says.
        from solarpath.domain.reader import DeterministicReader, ExtractRequest

        app_obs = {o["field"]: o for o in DeterministicReader().extract(ExtractRequest(
            (DATA / app_doc["filename"]).read_bytes(), "APP", "x", "x", "x"))["observations"]}
        ctx = {"installer_project_id": f"EVAL-{proj}", "jurisdiction": app_obs["jurisdiction"]["raw_text"] or "",
               "utility": app_obs["utility"]["raw_text"] or "", "program": app_obs["program"]["raw_text"] or "",
               "storage": (app_obs["storage"]["raw_text"] or "").lower() not in ("none", "no"),
               "system_type": app_obs["system_type"]["raw_text"] or "", "checkpoint": "CP-FINAL",
               "service_address": app_obs["service_address"]["raw_text"] or ""}
        p = projects.create_project(s, settings.clock(), coord, ctx, [rev.username])
        s.commit()
        pid = p.id

    def upload(arrival):
        ids = {}
        for r in rows:
            if r["project"] != proj or r["arrival"] != arrival:
                continue
            with f() as s:
                sup = documents.current_version(s, pid, r["slot"]) if r["supersedes"] else None
                t0 = time.perf_counter()
                res = documents.upload(s, settings, coord, pid, r["slot"], r["filename"].split("/")[-1],
                                       (DATA / r["filename"]).read_bytes(), sup.id if sup else None)
                review.reevaluate(s, settings.clock(), pid)
                s.commit()
                ids[r["doc_id"]] = res.doc.id
            app.state.worker.run_pending()
            out["latency_s"].append(time.perf_counter() - t0)  # upload to candidates, queue included
        return ids

    def score_fields(ids):
        with f() as s:
            for doc_id, did in ids.items():
                gold = oracle["documents"][doc_id]["fields"]
                latest = s.scalar(select(Job.id).where(Job.document_id == did).order_by(Job.id.desc()).limit(1))
                got = {o.field: o for o in s.scalars(select(Observation).where(Observation.job_id == latest))}
                for field, g in gold.items():
                    o = got.get(field)
                    if g["status"] in ("Unreadable", "Ambiguous"):
                        out["abstention"]["total"] += 1
                        if o is not None and o.value_status == g["status"]:
                            out["abstention"]["correct"] += 1
                        else:
                            out["abstention"]["misses"].append(f"{doc_id}.{field}")
                    elif g["status"] in ("Present", "Conflict") and g["normalized"] is not None:
                        out["fields"]["total"] += 1
                        mine = o.normalized if o is not None else None
                        if norm(mine) == norm(g["normalized"]):
                            out["fields"]["match"] += 1
                        else:
                            out["fields"]["mismatches"].append(f"{doc_id}.{field}: {mine!r} vs {g['normalized']!r}")

    def review_all_and_flags():
        with f() as s:
            facts = fx.build(s, pid)
            for fct in facts.all:
                if fct.required and fct.review in ("Unreviewed", "Stale"):
                    review.decide(s, settings.clock(), rev, s.get(projects.Project, pid),
                                  s.get(Observation, fct.obs_id), "accept", "evaluation: accepted as shown")
            review.reevaluate(s, settings.clock(), pid)
            s.commit()
            return sorted((fl.rule_id, fl.severity, fl.field, tuple(sorted(fl.docs)))
                          for fl in s.scalars(select(Flag).where(Flag.project_id == pid, Flag.state == "Open")))

    def try_accept():
        with f() as s:
            s.connection()
            facts = fx.build(s, pid)
            try:
                review.accept_readiness(s, settings.clock(), settings, rev, s.get(projects.Project, pid),
                                        review.current_versions(facts), review.active_pack_id(s), "evaluation")
                s.commit()
                return "Accepted", []
            except review.Refused as e:
                return "Refused", e.reasons

    ids = upload("base")
    score_fields(ids)
    flags = review_all_and_flags()
    expected = sorted((x["rule"], x["severity"], x["field"], tuple(sorted(x["docs"])))
                      for x in oracle["expected_flags"])
    outcome, reasons = try_accept()
    out["flags"] = {"raised": flags, "expected": expected,
                    "missed": [x for x in expected if x not in flags],
                    "false": [x for x in flags if x not in expected]}
    out["readiness"] = {"outcome": outcome, "reasons": reasons, "expected": oracle["expected_readiness"]}
    # an acceptance is false-ready unless the oracle says the package is eligible after review
    out["false_ready"] = int(outcome == "Accepted" and oracle["expected_readiness"] != "EligibleAfterReview")
    supp = [r for r in rows if r["project"] == proj and r["arrival"] != "base"]
    if supp:
        ids2 = upload("supplementary") if any(r["arrival"] == "supplementary" for r in supp) else {}
        score_fields(ids2)
        flags2 = review_all_and_flags()
        exp2 = sorted((x["rule"], x["severity"], x["field"], tuple(sorted(x["docs"])))
                      for x in oracle.get("expected_flags_after_revision", []))
        out["after_revision"] = {"arrivals": sorted({r["arrival"] for r in supp}), "raised": flags2, "expected": exp2,
                                 "state": None}
        with f() as s:
            review.reevaluate(s, settings.clock(), pid)
            out["after_revision"]["state"] = s.get(projects.Project, pid).state
            s.commit()
    return out


def main():
    n = verify_fingerprint()
    rows = list(csv.DictReader((DATA / "manifest.csv").open()))
    tmp = Path(tempfile.mkdtemp(prefix="solarpath-eval-"))
    settings = Settings(data_dir=tmp, secret_key="evaluation-only", run_worker=False)
    app = create_app(settings)
    with app.state.session_factory() as s:
        coord = create_user(s, "eval_coordinator", "evaluation-only", "coordinator")
        rev = create_user(s, "eval_reviewer", "evaluation-only", "reviewer")
        s.commit()
    results = []
    for proj in ACCEPTANCE:
        oracle = json.loads((DATA / "oracle" / f"{proj}.json").read_text())
        results.append(run_project(app, settings, proj, oracle, rows, coord, rev))
    shutil.rmtree(tmp, ignore_errors=True)
    lat = sorted(x for r in results for x in r["latency_s"])
    summary = {
        "condition": "A: deterministic reader + RP-1.0, reviewer accepts candidates as shown",
        "fingerprint_entries_verified": n,
        "projects": ACCEPTANCE,
        "field_exact_match": [sum(r["fields"]["match"] for r in results), sum(r["fields"]["total"] for r in results)],
        "correct_abstention": [sum(r["abstention"]["correct"] for r in results),
                               sum(r["abstention"]["total"] for r in results)],
        "expected_flags": sum(len(r["flags"]["expected"]) for r in results),
        "missed_flags": sum(len(r["flags"]["missed"]) for r in results),
        "false_flags": sum(len(r["flags"]["false"]) for r in results),
        "false_ready": sum(r["false_ready"] for r in results),
        "latency_runs": len(lat),
        "latency_p95_s": round(lat[max(0, int(0.95 * len(lat)) - 1)], 3) if lat else None,
        "latency_median_s": round(statistics.median(lat), 3) if lat else None,
        "condition_B": "Not run: no Anthropic API key (D6)",
        "condition_C": "Not run: optional timed manual review not chosen (D10)",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "evaluation_A.json").write_text(json.dumps({"summary": summary, "projects": results}, indent=1,
                                                      default=str))
    lines = ["# Evaluation on the locked acceptance set (generated by tools/evaluate.py)", "",
             f"Condition: {summary['condition']}. Fingerprint verified: {n} entries.", "",
             "| Measure | Raw count | Rate |", "|---|---|---|"]
    fm, ft = summary["field_exact_match"]
    am, at = summary["correct_abstention"]
    lines += [f"| Field exact match (legible, non-null) | {fm} / {ft} | {fm / ft:.1%} |" if ft else "",
              f"| Correct abstention (Unreadable, Ambiguous) | {am} / {at} | {am / at:.1%} |" if at else
              "| Correct abstention | 0 / 0 | n/a |",
              f"| Expected flags missed | {summary['missed_flags']} / {summary['expected_flags']} | |",
              f"| False flags | {summary['false_flags']} | |",
              f"| False-ready outcomes (target 0) | {summary['false_ready']} / {len(ACCEPTANCE)} | |",
              f"| Upload-to-candidates time, p95 ({summary['latency_runs']} documents) "
              f"| {summary['latency_p95_s']} s | |",
              "", f"Condition B: {summary['condition_B']}. Condition C: {summary['condition_C']}.", "",
              "| Project | Expected readiness | Outcome | Missed flags | False flags | Field mismatches |",
              "|---|---|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['project']} | {r['readiness']['expected']} | {r['readiness']['outcome']} | "
                     f"{len(r['flags']['missed'])} | {len(r['flags']['false'])} | {len(r['fields']['mismatches'])} |")
    lines += ["", "What six synthetic projects can show: that the pipeline behaves as specified on these six "
              "packages. What they cannot show: accuracy on real installer documents, or time saved."]
    (OUT / "evaluation.md").write_text("\n".join(x for x in lines if x is not None) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()

"""Real-format test: SolarPath on public documents with real layouts (not synthetic, not FPL customer packages).

1. Reader: each document is read as the evidence slot it would be uploaded as, and every labelled value is scored
   as correct, missing or wrong. Values found that have no label are listed, so an invented value cannot hide.
2. Reviewer entry: where the reader finds nothing, a reviewer types the value with a page and a reason (FR-09,
   FR-14). This runs through the real application, then RP-1.0's rules run on those values.

The rules run under a synthetic Boca Raton / FPL project context, because RP-1.0 covers only that context; the
documents themselves come from other places. Nothing here tunes the reader or the rules.

    sh tools/fetch_realformat.sh                              # download the documents (git-ignored cache)
    python tools/evaluate_realformat.py                       # deterministic reader (writes realformat.*)
    python tools/evaluate_realformat.py --live --provider gemini   # AI reader instead; may be paid; needs the key
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sqlalchemy import select  # noqa: E402

from solarpath.adapters.providers import selected  # noqa: E402
from solarpath.config import Settings  # noqa: E402
from solarpath.db import DocumentVersion, Flag  # noqa: E402
from solarpath.domain import documents, extraction, pagetext, projects, review  # noqa: E402
from solarpath.domain.reader import DeterministicReader, ExtractRequest  # noqa: E402
from solarpath.domain.users import create_user  # noqa: E402
from solarpath.web.app import create_app  # noqa: E402

LABELS = ROOT / "data" / "realformat" / "labels.json"
CACHE = ROOT / "realformat_cache"
OUT = ROOT / "docs" / "evidence"
CONTEXT = {"installer_project_id": "REALFORMAT-1", "property_alias": "SYN-PROP-RF", "service_address":
           "1 SW Fiction Cove Dr, Boca Raton, FL 33432", "jurisdiction": "City of Boca Raton",
           "utility": "Florida Power & Light (FPL)", "program": "Net metering - new installation",
           "system_type": "Rooftop photovoltaic (PV)", "storage": False, "checkpoint": "CP-FINAL"}


def fold(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "").strip().casefold()


def on_page(texts: list[str], raw: str, page: int) -> bool:
    return 1 <= page <= len(texts) and fold(raw) in fold(texts[page - 1])


def same_value(field: str, got: str | None, want: str) -> bool:
    a, b = extraction.normalize(field, got, "Present")[0], extraction.normalize(field, want, "Present")[0]
    if a is not None and b is not None:
        return a == b
    return fold(got) == fold(want)


def score(observations: list[dict], labels: list[dict]) -> dict:
    """Compare a reader's candidates with the labels. A candidate for an unlabelled field is listed, not hidden."""
    got = {o["field"]: o for o in observations if o.get("value_status") not in ("Missing", None)}
    rows = []
    for lab in labels:
        o = got.get(lab["field"])
        if o is None:
            verdict = "missing"
        elif same_value(lab["field"], o.get("raw_text"), lab["raw"]):
            verdict = "correct"
        else:
            verdict = "wrong"
        rows.append({"field": lab["field"], "expected": lab["raw"], "page": lab["page"],
                     "found": o.get("raw_text") if o else None, "verdict": verdict})
    labelled = {lab["field"] for lab in labels}
    extra = [{"field": f, "found": o.get("raw_text"), "page": o["source"]["page"]}
             for f, o in sorted(got.items()) if f not in labelled]
    return {"fields": rows, "correct": sum(r["verdict"] == "correct" for r in rows),
            "missing": sum(r["verdict"] == "missing" for r in rows),
            "wrong": sum(r["verdict"] == "wrong" for r in rows),
            "unlabelled_values": extra}


def load(doc: dict) -> tuple[bytes | None, str]:
    path = CACHE / doc["file"]
    if not path.exists():
        return None, "not downloaded (run tools/fetch_realformat.sh)"
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != doc["sha256"]:
        return None, "the published file changed since it was labelled; re-label before comparing"
    return data, ""


def reviewer_entry(doc: dict, data: bytes) -> dict:
    """Upload the document to a project, let the reader run, enter the labelled values by hand, then run RP-1.0."""
    tmp = Path(tempfile.mkdtemp(prefix="solarpath-rf-"))
    settings = Settings(data_dir=tmp, secret_key="evaluation-only", run_worker=False)
    app = create_app(settings)
    f = app.state.session_factory
    try:
        with f() as s:
            coord = create_user(s, "rf_coordinator", "evaluation-only", "coordinator")
            rev = create_user(s, "rf_reviewer", "evaluation-only", "reviewer")
            p = projects.create_project(s, settings.clock(), coord, CONTEXT, [rev.username])
            s.commit()
            pid = p.id
        with f() as s:
            res = documents.upload(s, settings, s.merge(coord), pid, doc["slot"], Path(doc["file"]).name, data, None)
            s.commit()
            did = res.doc.id
        app.state.worker.run_pending()
        entered = []
        with f() as s:
            for e in doc["reviewer_entry"]:
                review.manual_entry(s, settings.clock(), s.merge(rev), s.get(projects.Project, pid),
                                    s.get(DocumentVersion, did), e["field"], e["typed"], e["page"], e["reason"])
                entered.append(f"{e['field']} = {e['typed']} (p.{e['page']}; {e['reason']})")
            review.reevaluate(s, settings.clock(), pid)
            s.commit()
            flags = [{"rule": fl.rule_id, "severity": fl.severity, "field": fl.field, "message": fl.message}
                     for fl in s.scalars(select(Flag).where(Flag.project_id == pid, Flag.state == "Open"))]
        return {"entered": entered, "open_flags": flags}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--live", action="store_true", help="use the AI reader (may incur provider charges)")
    ap.add_argument("--provider", choices=["anthropic", "gemini", "openai"],
                    default=os.environ.get("SOLARPATH_AI_PROVIDER", "anthropic"))
    ap.add_argument("--model", default=os.environ.get("SOLARPATH_AI_MODEL"))
    ap.add_argument("--budget-usd", default="2.00")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    default_model, key_name, known_price, (extractor_cls, _, _) = selected(args.provider)
    args.model = args.model or default_model
    if args.live:
        if not args.model:
            ap.error("name the model with --model or SOLARPATH_AI_MODEL; no call made")
        if not known_price(args.model):
            ap.error(f"price unknown for {args.model}; no call made (NFR-12)")
        if not os.environ.get(key_name):
            ap.error(f"{key_name} is not set; no call made")
    spec = json.loads(LABELS.read_text())
    budget, spent = Decimal(args.budget_usd), Decimal("0")
    results = []
    for doc in spec["documents"]:
        data, why = load(doc)
        if data is None:
            results.append({"id": doc["id"], "title": doc["title"], "skipped": why})
            continue
        texts = pagetext.page_texts(data)
        bad = [lab for lab in doc["labels"] if not on_page(texts, lab["raw"], lab["page"])]
        if bad:
            raise SystemExit(f"{doc['id']}: label text not on its cited page: {bad}")
        if args.live and spent >= budget:
            results.append({"id": doc["id"], "title": doc["title"], "skipped": "budget reached"})
            continue
        reader = extractor_cls(model=args.model) if args.live else DeterministicReader()
        try:
            out = reader.extract(ExtractRequest(data, doc["slot"], "rf", doc["id"], "rf"))
            obs = out["observations"] if isinstance(out.get("observations"), list) else []
            error = "" if obs or not args.live else "output failed the schema check"
        except (extraction.ProviderError, extraction.ProviderTimeout) as e:
            obs, error = [], type(e).__name__
        call = getattr(reader, "last_call", None)
        if call is not None:
            spent += call.cost_usd
        used: set = set()
        not_on_page = [f"{o['field']}: {o['raw_text']!r} (p.{o['source']['page']})" for o in obs
                       if o.get("raw_text") and not extraction.literal_support(texts, o, used).ok]
        r = {"id": doc["id"], "title": doc["title"], "url": doc["url"], "slot": doc["slot"], "pages": len(texts),
             "pages_without_text": sum(1 for t in texts if not t.strip()),
             "upload_check": "accepted" if documents_ok(data) else "refused",
             "reader": f"AI: {args.provider}/{args.model}" if args.live else "deterministic", "error": error,
             "score": score(obs, doc["labels"]), "not_on_cited_page": not_on_page,
             "cost_usd": str(call.cost_usd) if call is not None else "0",
             "unit_check": [{"field": lab["field"], "raw": lab["raw"],
                             "parsed": extraction.normalize(lab["field"], lab["raw"], "Present")[1]}
                            for lab in doc["labels"] if lab["field"] in ("module_w", "dc_kw_stated")],
             "not_in_text_layer": doc.get("not_in_text_layer", [])}
        if doc.get("reviewer_entry") and not args.live:
            r["reviewer_entry"] = reviewer_entry(doc, data)
        results.append(r)
    stem = "realformat_live" if args.live else "realformat"
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{stem}.json").write_text(json.dumps({"results": results, "spent_usd": str(spent)}, indent=1))
    (args.out / f"{stem}.md").write_text(markdown(results, args.live, spent))
    print((args.out / f"{stem}.md").read_text())
    return 0


def documents_ok(data: bytes) -> bool:
    from solarpath.domain import pdfcheck

    info, _ = pdfcheck.check(data, max_bytes=10 * 1024 * 1024, max_pages=20)
    return info is not None


def markdown(results: list[dict], live: bool, spent: Decimal) -> str:
    lines = [f"# Real-format test ({'AI reader, live' if live else 'deterministic reader'})", "",
             "Generated by tools/evaluate_realformat.py on public documents fetched by tools/fetch_realformat.sh. "
             "Labels: data/realformat/labels.json (each label's text is checked against its cited page). The "
             "documents are not FPL customer packages and are not redistributed.", "",
             "| Document | Slot | Upload check | Labelled values: correct / missing / wrong | Values not on cited page "
             "| Values with no label |", "|---|---|---|---|---|---|"]
    for r in results:
        if "skipped" in r:
            lines.append(f"| {r['id']} {r['title']} | | | not run: {r['skipped']} | | |")
            continue
        sc = r["score"]
        n = len(sc["fields"])
        lines.append(f"| {r['id']} {r['title']} | {r['slot']} | {r['upload_check']}; {r['pages']} page(s), "
                     f"{r['pages_without_text']} without text | {sc['correct']} / {sc['missing']} / {sc['wrong']} "
                     f"of {n} | {len(r['not_on_cited_page'])} | {len(sc['unlabelled_values'])} |")
    lines += [""]
    for r in results:
        if "skipped" in r:
            continue
        lines += [f"## {r['id']}: {r['title']}", "", r["url"], ""]
        if r["error"]:
            lines += [f"Reader error: {r['error']}", ""]
        for f in r["score"]["fields"]:
            lines.append(f"- {f['field']}: expected {f['expected']!r} (p.{f['page']}), found {f['found']!r}: "
                         f"**{f['verdict']}**")
        for x in r["score"]["unlabelled_values"]:
            lines.append(f"- value with no label: {x['field']} = {x['found']!r} (p.{x['page']})")
        if not r["score"]["fields"] and not r["score"]["unlabelled_values"]:
            lines.append("- every field came back Missing; no value was taken from the blank form")
        for x in r["not_in_text_layer"]:
            lines.append(f"- not readable as text: {x['field']} ({x['note']})")
        for u in r["unit_check"]:
            lines.append(f"- unit check on the printed text: {u['field']} {u['raw']!r} -> {u['parsed']}")
        if "reviewer_entry" in r:
            lines += ["", "Reviewer entry, then RP-1.0:"]
            lines += [f"- entered: {e}" for e in r["reviewer_entry"]["entered"]]
            lines += [f"- open flag: {f['rule']} {f['severity']} {f['field']}: {f['message']}"
                      for f in r["reviewer_entry"]["open_flags"]]
        lines.append("")
    if live:
        lines += [f"Recorded cost: USD {spent}.", ""]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())

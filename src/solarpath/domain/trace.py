"""Read-only readiness trace: why is this project (not) ready, rule by rule, with sources.

The trace re-runs the pure RP-1.0 rule functions on the project's current facts and reads the
readiness guard's reasons. It writes nothing: no flags, no state, no audit rows. It answers the
question a coordinator or instructor asks first ("what is blocking this package, and where does
each value come from?") without opening the browser.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..db import Project, User
from . import access, review, rules
from . import facts as fx

GUARD_RULES = {  # not evaluated per document; enforced by a service on every write
    "R-12": "checked by the readiness guard inside the acceptance transaction",
    "R-13": "readiness never writes city, FPL, meter or permission-to-operate status",
}


def readiness_trace(s: Session, user: User, p: Project) -> dict:
    """Build the trace for a project the user may read. Raises access.Denied otherwise (FR-02)."""
    access.authorize(s, user, p.id, "readiness.read")
    facts = fx.build(s, p.id)
    specs = rules.evaluate(review._context(p), facts)
    by_rule: dict[str, list] = {}
    for sp in specs:
        by_rule.setdefault(sp.rule_id, []).append(sp)
    acked = review.acked_ids(s, p.id)
    open_by_key = {f.key: f for f in review.open_flags(s, p.id)}
    rows = []
    for rule in rules.RULEPACK["rules"]:
        rid = rule["id"]
        if rid in GUARD_RULES:
            rows.append({"rule": rid, "name": rule["name"], "result": "Guard", "findings": [],
                         "note": GUARD_RULES[rid]})
            continue
        found = by_rule.get(rid, [])
        findings = []
        for sp in found:
            flag = open_by_key.get(sp.key)
            findings.append({
                "severity": sp.severity, "field": sp.field, "message": sp.message,
                "sources": [f"{x['slot']} p.{x['page']}: {x['value']}" for x in sp.sources],
                "acknowledged": bool(flag and flag.id in acked),
            })
        rows.append({"rule": rid, "name": rule["name"], "result": _result(found), "findings": findings})
    reasons = review.guard_reasons(s, p, review.current_versions(facts), review.active_pack_id(s))
    return {
        "project": p.installer_project_id, "state": p.state, "rule_pack": review.active_pack_id(s),
        "documents": [{"slot": slot, "version": d.version, "file": d.filename, "sha256": d.sha256[:12]}
                      for slot, d in sorted(facts.docs.items())],
        "required_unreviewed": review.unreviewed_count(facts),
        "rules": rows,
        "guard_reasons": reasons,
        "can_accept": not reasons,
    }


def _result(found: list) -> str:
    if not found:
        return "Pass"
    order = ("OutOfScope", "Unresolved", "Blocking", "NeedsConfirmation")
    return next((sev for sev in order if any(sp.severity == sev for sp in found)), found[0].severity)


def to_markdown(t: dict) -> str:
    """Render a trace as Markdown, so it can be saved next to the demo evidence."""
    out = [f"# Readiness trace: {t['project']}", "",
           f"State **{t['state']}** · rule pack {t['rule_pack']} · "
           f"{t['required_unreviewed']} required value(s) awaiting a reviewer decision", "",
           "| Slot | Version | File | SHA-256 (first 12) |", "|---|---|---|---|"]
    out += [f"| {d['slot']} | v{d['version']} | {d['file']} | `{d['sha256']}` |" for d in t["documents"]]
    out += ["", "| Rule | Check | Result | Finding and sources |", "|---|---|---|---|"]
    for r in t["rules"]:
        detail = "<br>".join(
            f"{f['field']}: {f['message']}" + (f" ({'; '.join(f['sources'])})" if f["sources"] else "")
            + (" — acknowledged" if f["acknowledged"] else "")
            for f in r["findings"]) or r.get("note", "—")
        out.append(f"| {r['rule']} | {r['name']} | {r['result']} | {detail.replace('|', '/')} |")
    out += ["", "## Readiness guard", ""]
    ok = ["- No blocking reasons: a reviewer may accept internal readiness."]
    out += [f"- {x}" for x in t["guard_reasons"]] or ok
    out += ["", "_Read-only trace. Internal readiness is not FPL approval or permission to operate._", ""]
    return "\n".join(out)

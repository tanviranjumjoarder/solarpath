"""DeterministicReader: always-on baseline extractor (FR-07, FR-09; ADR-04).

Strategy: read the page text with pdfplumber, then try, in order, the form-box layout (geometry),
the label/value line layouts, and the prose templates. A field it cannot find is Missing; a page
with no content text is Unreadable; a value is never guessed. Output is the raw candidate payload
(candidate_observation.schema.json); normalization and the literal-support check happen later in
the pipeline so that every extractor is held to the same checks.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass

import pdfplumber

from . import lexicon as lx

BANNER = "SYNTHETIC EDUCATIONAL DATA"
_TITLES = ("Net Metering", "Equipment Spec", "System Information", "Permit and", "Coordinator Handoff",
           "Clarification")
INSPECTION_RE = re.compile(r"^(?P<status>.*?)\s+[—–-]\s+(?P<date>\S.*)$")
SLASH_DATE = re.compile(r"^\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*$")


@dataclass
class ExtractRequest:
    pdf_bytes: bytes
    slot: str
    project_id: str
    document_version_id: str
    extraction_run_id: str


TITLE_SLOTS = {"Net Metering Application Summary": "APP", "Equipment Specification Summary": "EQS",
               "System Information Sheet": "SLD", "Permit and Inspection Status Record": "PMT",
               "Coordinator Handoff": "HND", "Clarification Correspondence": "CLR"}


def slot_from_title(text: str) -> str:
    """Rule-based slot check: the document's own title line, or UNKNOWN (never a guess)."""
    head = "\n".join(text.splitlines()[:6])
    hits = {slot for title, slot in TITLE_SLOTS.items() if title in head}
    return hits.pop() if len(hits) == 1 else "UNKNOWN"


def date_status(raw: str) -> str:
    """dd/mm vs mm/dd cannot be told apart when both parts are 12 or less and differ."""
    m = SLASH_DATE.match(raw or "")
    if m and int(m.group(1)) <= 12 and int(m.group(2)) <= 12 and m.group(1) != m.group(2):
        return "Ambiguous"
    return "Present"


def _is_chrome(line: str) -> bool:
    return (line.startswith(BANNER) or line.startswith("Document ") and "fictional record" in line
            or "| Page " in line and BANNER in line or line.startswith("EDUCATIONAL ILLUSTRATION")
            or line.strip() == "INSTALLATION.")


def _expected_fields(slot: str) -> list[str]:
    return [f for f in lx.SLOT_FIELDS[slot] if f not in ("checklist", "notes")]


def _label_key(slot: str, key: str) -> str:
    return "inverter_model_sld" if (slot == "SLD" and key == "inverter_model") else key


def _label_map(slot: str, li: int) -> dict[str, str]:
    """label text -> field key (inspection rows map to their base key)."""
    out = {}
    for f in _expected_fields(slot):
        if f.startswith("inspection_") and f.endswith("_date"):
            continue
        base = f[:-7] if f.startswith("inspection_") and f.endswith("_status") else f
        out[lx.LABELS[_label_key(slot, base)][li]] = base
    return out


def _split_inspection(value: str) -> tuple[str, str]:
    m = INSPECTION_RE.match(value or "")
    return (m.group("status").strip(), m.group("date").strip()) if m else ((value or "").strip(), "")


class DeterministicReader:
    name = "deterministic"
    version = "1.0"

    def extract(self, req: ExtractRequest) -> dict:
        if req.slot not in lx.SLOT_FIELDS:  # CLR: free-text correspondence is read by people, not parsed
            return {"project_id": req.project_id, "document_version_id": req.document_version_id,
                    "extraction_run_id": req.extraction_run_id, "observations": []}
        with pdfplumber.open(io.BytesIO(req.pdf_bytes)) as pdf:
            pages = [(p.extract_text() or "", p.extract_words()) for p in pdf.pages]
        found: dict[str, tuple[str, int]] = {}  # field -> (raw, page)
        unreadable = True
        for pno, (text, words) in enumerate(pages, start=1):
            lines = [ln for ln in text.splitlines() if ln.strip() and not _is_chrome(ln) and not ln.startswith(_TITLES)]
            if lines:
                unreadable = False
            for k, v in self._parse_page(req.slot, text, lines, words).items():
                found.setdefault(k, (v, pno))
        obs = []
        for field in _expected_fields(req.slot):
            if unreadable:
                obs.append({"field": field, "raw_text": None, "value_status": "Unreadable", "source": {"page": 1},
                            "explanation": "Page has no machine-readable text (image-only)."})
                continue
            raw, page = found.get(field, ("", 1))
            raw = raw.strip()
            if raw in ("", "(not provided)"):
                obs.append({"field": field, "raw_text": None, "value_status": "Missing", "source": {"page": page}})
            else:
                status = date_status(raw) if field.endswith("_date") else "Present"
                obs.append({"field": field, "raw_text": raw[:500], "value_status": status, "source": {"page": page}})
        return {"project_id": req.project_id, "document_version_id": req.document_version_id,
                "extraction_run_id": req.extraction_run_id, "observations": obs}

    # ------------------------------------------------------------------ page parsing
    def _parse_page(self, slot, text, lines, words) -> dict[str, str]:
        for strategy in (self._prose, self._boxes, self._label_lines):
            got = strategy(slot, text, lines, words)
            if got:
                return got
        return {}

    def _store(self, out: dict, base: str, value: str) -> None:
        if base in lx.INSPECTIONS:
            status, date = _split_inspection(value)
            out[f"{base}_status"], out[f"{base}_date"] = status, date
        else:
            out[base] = value

    # layout L1 (label  value) and L3 (label: value)
    def _label_lines(self, slot, text, lines, words) -> dict[str, str]:
        best: dict[str, str] = {}
        for li, sep in ((0, ""), (2, ":")):
            labels = _label_map(slot, li)
            ordered = sorted(labels, key=len, reverse=True)
            out: dict[str, str] = {}
            last = None
            for ln in lines:
                if ln.strip() == "Checklist":
                    break
                hit = next((lab for lab in ordered if ln.startswith(lab + sep)
                            and (not sep and (len(ln) == len(lab) or ln[len(lab)] == " ") or sep)), None)
                if hit:
                    last = labels[hit]
                    out[last] = ln[len(hit) + len(sep):].strip()
                elif last is not None:
                    out[last] = (out[last] + " " + ln.strip()).strip()
            if len(out) > len(best):
                best = out
        if len(best) < 2:
            return {}
        result: dict[str, str] = {}
        for base, value in best.items():
            self._store(result, base, value)
        return result

    # layout L2: uppercase labels in two columns, value lines underneath
    def _boxes(self, slot, text, lines, words) -> dict[str, str]:
        labels = _label_map(slot, 1)
        mid = 300
        rows: dict[int, list] = {}
        for w in words:
            rows.setdefault(round(w["top"] / 3), []).append(w)
        segs = []  # (top, col, text)
        for key in sorted(rows):
            ws_ = sorted(rows[key], key=lambda w: w["x0"])
            top = min(w["top"] for w in ws_)
            full = " ".join(w["text"] for w in ws_)
            if _is_chrome(full) or full.startswith(_TITLES):
                continue
            if full == "Checklist":
                break
            for col, part in ((0, [w for w in ws_ if w["x0"] < mid]), (1, [w for w in ws_ if w["x0"] >= mid])):
                if part:
                    segs.append((top, col, " ".join(w["text"] for w in part)))
        content = segs
        label_hits = [(i, s) for i, s in enumerate(content) if s[2] in labels]
        if len(label_hits) < 2:
            return {}
        out: dict[str, str] = {}
        for i, (_, col, label) in label_hits:
            parts = []
            for _, col2, txt in content[i + 1:]:
                if col2 != col:
                    continue
                if txt in labels or txt in ("Checklist", "Notes") or txt.startswith("[x]") or txt.startswith("[ ]"):
                    break
                parts.append(txt)
            self._store(out, labels[label], " ".join(parts))
        return out

    # layout L4: prose templates
    def _prose(self, slot, text, lines, words) -> dict[str, str]:
        body = "\n".join(lines)
        out: dict[str, str] = {}
        for tpl in lx.PROSE.get(slot, []):
            pat = _compile(tpl)
            m = pat.search(body)
            if m:
                for k, v in m.groupdict().items():
                    if k.startswith("_"):
                        continue
                    if k.endswith(("_status", "_date")) and k.startswith("inspection_"):
                        out[k] = v.strip()
                    else:
                        out[k] = v.strip()
        return out


_CACHE: dict[str, re.Pattern] = {}


def _compile(tpl: str) -> re.Pattern:
    if tpl not in _CACHE:
        parts = re.split(r"(\{~?\w+\})", tpl)
        rx = ""
        for part in parts:
            m = re.fullmatch(r"\{(~?)(\w+)\}", part)
            if m and m.group(1):
                rx += r"\S+"
            elif m:
                rx += rf"(?P<{m.group(2)}>.+?)"
                if m.group(2).endswith("_make"):  # "SYNINV (fictional)": the make may itself end in "(...)"
                    rx += r"(?=\s+[^\s(])"
            else:
                lit = re.escape(part).replace(r"\ ", r"\s+")
                if part.startswith("."):  # a sentence-ending period, not the decimal point inside a value
                    lit = r"\.(?=\s|$)" + lit[2:]
                rx += lit
        _CACHE[tpl] = re.compile(rx, re.S)
    return _CACHE[tpl]

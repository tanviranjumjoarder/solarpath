"""Canonical page text: what the reviewer sees in the source viewer and what spans index into.

pdfplumber reads form-box pages (layout L2) row by row, which interleaves the two columns and cuts
wrapped values in half. For such pages the text is rebuilt column by column; every other page keeps
the plain reading order.
"""
from __future__ import annotations

import io

import pdfplumber

from . import lexicon as lx
from .reader import _TITLES, _is_chrome

MID_X = 300
_L2_LABELS = {lab[1] for lab in lx.LABELS.values()}


def _rows(words):
    rows: dict[int, list] = {}
    for w in words:
        rows.setdefault(round(w["top"] / 3), []).append(w)
    return [sorted(rows[k], key=lambda w: w["x0"]) for k in sorted(rows)]


def _page_text(page) -> str:
    rows = _rows(page.extract_words())
    texts = [" ".join(w["text"] for w in r) for r in rows]
    label_rows = sum(1 for r in rows for part in ([w for w in r if w["x0"] < MID_X], [w for w in r if w["x0"] >= MID_X])
                     if part and " ".join(w["text"] for w in part) in _L2_LABELS)
    if label_rows < 2:
        return page.extract_text() or ""
    head, left, right, foot = [], [], [], []
    for r, full in zip(rows, texts, strict=True):
        if _is_chrome(full) or full.startswith(_TITLES):
            (head if r[0]["top"] < page.height / 2 else foot).append(full)
            continue
        left.append(" ".join(w["text"] for w in r if w["x0"] < MID_X))
        right.append(" ".join(w["text"] for w in r if w["x0"] >= MID_X))
    return "\n".join(head + [x for x in left if x] + [x for x in right if x] + foot)


def page_texts(pdf_bytes: bytes) -> list[str]:
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        return [_page_text(p) for p in pdf.pages]

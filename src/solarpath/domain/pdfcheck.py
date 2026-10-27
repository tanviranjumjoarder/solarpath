"""Upload validation (FR-03). Returns a reason string instead of raising, so callers can audit it."""
from __future__ import annotations

import io
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PyPdfError

_BAD_ACTIONS = {"/JavaScript", "/JS", "/Launch"}


@dataclass
class PdfInfo:
    pages: int


def _action_names(obj, depth=0) -> set[str]:
    """Names of /S action types anywhere below obj (bounded depth)."""
    found: set[str] = set()
    if depth > 6 or obj is None:
        return found
    obj = obj.get_object() if hasattr(obj, "get_object") else obj
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "/S" and str(v) in _BAD_ACTIONS:
                found.add(str(v))
            if k in ("/JS",):
                found.add("/JavaScript")
            if k in ("/A", "/AA", "/Names", "/JavaScript", "/WC", "/WS", "/DS", "/WP", "/DP", "/O", "/C", "/K",
                     "/F", "/V", "/Kids", "/Next", "/E", "/X", "/D", "/U", "/Fo", "/Bl"):
                found |= _action_names(v, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            found |= _action_names(v, depth + 1)
    return found


def check(data: bytes, *, max_bytes: int, max_pages: int) -> tuple[PdfInfo | None, str]:
    if len(data) > max_bytes:
        return None, f"File is larger than the {max_bytes // (1024 * 1024)} MiB size limit."
    if not data.startswith(b"%PDF-"):
        return None, "File does not start with a PDF signature (magic bytes %PDF-)."
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            return None, "Encrypted PDFs are not accepted."
        n = len(reader.pages)
        if n > max_pages:
            return None, f"PDF has {n} pages; the limit is {max_pages} pages."
        root = reader.trailer["/Root"]
        if "/OpenAction" in root or "/AA" in root:
            return None, "PDF contains an open action or additional action (/OpenAction, /AA)."
        if _action_names(root.get("/Names")):
            return None, "PDF contains JavaScript or launch actions."
        for page in reader.pages:
            if "/AA" in page:
                return None, "PDF page contains an additional action (/AA)."
            for annot in page.get("/Annots") or []:
                if _action_names(annot):
                    return None, "PDF contains JavaScript or launch actions."
    except (PyPdfError, ValueError, KeyError, TypeError, RecursionError):
        return None, "File is not a readable PDF."
    return PdfInfo(pages=n), ""

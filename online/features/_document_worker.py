"""Single-use PDF text extraction worker; no file paths or network requests."""
from __future__ import annotations

import base64
import io
import json
import re
import sys

MAX_REQUEST = 12 * 1024 * 1024
MAX_PDF = 8 * 1024 * 1024


def _limits():
    try:
        import resource
        maximum = 768 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (maximum, maximum))
        resource.setrlimit(resource.RLIMIT_CPU, (15, 15))
        return "POSIX address-space ceiling 768 MiB; CPU ceiling 15 seconds"
    except (ImportError, ValueError, OSError, AttributeError):
        return "No worker memory ceiling on this platform; parent enforces a 20-second wall-clock timeout"


def extract(params):
    try:
        from pypdf import PdfReader
        import pypdf
    except ImportError:
        raise ValueError("PDF support is optional. Install the pack's requirements-documents.txt in the same Python environment as JARVIS.") from None
    if not isinstance(params, dict) or set(params) != {"pdf_base64", "action", "start", "count", "query"}:
        raise ValueError("Invalid PDF worker request.")
    action, start, count, query = (params[k] for k in ("action", "start", "count", "query"))
    if not isinstance(action, str) or action not in {"read", "find"}:
        raise ValueError("Invalid action.")
    if isinstance(start, bool) or not isinstance(start, int) or not 1 <= start <= 100_000:
        raise ValueError("Invalid first page.")
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 10:
        raise ValueError("Invalid page count.")
    if (not isinstance(query, str) or len(query) > 160
            or any(ord(c) < 32 or 127 <= ord(c) <= 159 or 0xD800 <= ord(c) <= 0xDFFF for c in query)
            or (action == "find" and not query.strip()) or (action == "read" and query)):
        raise ValueError("Invalid literal query.")
    try:
        raw = base64.b64decode(params["pdf_base64"], validate=True)
    except (ValueError, TypeError):
        raise ValueError("Invalid PDF bytes.") from None
    if len(raw) > MAX_PDF or not raw.startswith(b"%PDF-"):
        raise ValueError("PDF input exceeds the limit or has an invalid header.")
    reader = PdfReader(io.BytesIO(raw), strict=False)
    if reader.is_encrypted:
        raise ValueError("Encrypted PDFs are not supported; provide an accessible unencrypted copy.")
    total = len(reader.pages)
    if total > 2000:
        raise ValueError("PDF exceeds 2000 pages; split it into smaller documents.")
    if start > max(1, total):
        raise ValueError("start is beyond the PDF's last page.")
    end = min(start - 1 + count, total)
    matcher = re.compile(re.escape(query), re.IGNORECASE) if action == "find" else None
    passages, empty, used, examined = [], [], 0, start - 1
    limited = False
    for index in range(start - 1, end):
        if used >= 32_000:
            limited = True
            break
        text = reader.pages[index].extract_text() or ""
        examined = index + 1
        if not text.strip():
            empty.append(index + 1)
        match = matcher.search(text) if matcher else None
        if matcher and not match:
            continue
        begin = max(0, match.start() - 250) if match else 0
        limit = min(2000 if matcher else 8000, 32_000 - used)
        excerpt = text[begin:begin + limit]
        passages.append({"locator": f"PDF page {index + 1}", "page": index + 1,
                         "extracted_character_start": begin + 1, "text": excerpt,
                         "text_truncated": begin != 0 or len(excerpt) < len(text)})
        used += len(excerpt)
    return {"format": "pdf", "parser": "pypdf", "parser_version": pypdf.__version__,
            "total_pages": total, "requested_range": {"first_page": start if total else None, "last_page": end if total else None},
            "range_examined_through": examined, "range_scan_complete": not limited,
            "whole_document_range": start == 1 and end == total and not limited,
            "passages": passages, "empty_text_pages": empty,
            "output_limit_reached": limited, "next_start": examined + 1 if examined < total else None,
            "scope": "Physical PDF page numbers are 1-based and may differ from printed page labels. Only the stated range was text-extracted. No OCR, figures, layout validation, or reliable table/formula reconstruction. Empty text can indicate a scan or a blank page. Find returns one matching excerpt per page; a missing match is not proof the concept is absent."}


def main():
    constraints = _limits()
    try:
        raw = sys.stdin.buffer.read(MAX_REQUEST + 1)
        if len(raw) > MAX_REQUEST:
            raise ValueError("PDF worker request exceeds the limit.")
        result = extract(json.loads(raw))
        result["worker_limits"] = constraints
        response = {"ok": True, "result": result}
    except ValueError as exc:
        response = {"ok": False, "error": str(exc)[:300]}
    except Exception:
        response = {"ok": False, "error": "PDF could not be parsed within supported extraction limits; use a text export or a simpler PDF."}
    sys.stdout.buffer.write(json.dumps(response, ensure_ascii=False).encode("utf-8"))


if __name__ == "__main__":
    main()

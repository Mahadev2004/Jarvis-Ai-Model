"""Bounded arXiv/Crossref metadata retrieval; never claims to read full papers.

Official interfaces: https://info.arxiv.org/help/api/user-manual.html and
https://github.com/CrossRef/rest-api-doc . All network access is opt-in per call.
"""
from __future__ import annotations

from datetime import datetime, timezone
from html.parser import HTMLParser
import json
import re
import threading
import time
from urllib.parse import quote, unquote, urlencode, urlsplit
import xml.etree.ElementTree as ET

from core import outcome
from features._lab_common import fetch_bytes, fetch_json, relative_output, save_artifact
from features._workspace import WORKSPACE_SETTINGS, get_workspace_root

FEATURE_SETTINGS = WORKSPACE_SETTINGS
TOOL = {
    "name": "literature_research",
    "description": (
        "Find scientific papers on arXiv or Crossref, or look up a Crossref DOI. "
        "Returns source links, metadata and abstract excerpts, never full-text "
        "analysis or verified peer review. Optionally save a JSON reading list."
    ),
    "tier": "extra",
    "brief": "Find scientific papers and DOI metadata with cited abstracts.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "enum": ["arxiv_search", "crossref_search", "doi_lookup"]},
            "query": {"type": "STRING", "description": "Search words or bibliographic citation, up to 400 characters."},
            "doi": {"type": "STRING", "description": "Crossref DOI or doi.org URL, for doi_lookup."},
            "limit": {"type": "INTEGER", "description": "1 to 10 results; default 5."},
            "sort": {"type": "STRING", "enum": ["relevance", "newest"]},
            "save": {"type": "BOOLEAN", "description": "Save a JSON reading list in the configured workspace; default false."},
        },
        "required": ["action"],
    },
}

_ARXIV_LOCK = threading.Lock()
_ARXIV_NEXT = 0.0
_ATOM = "{http://www.w3.org/2005/Atom}"
_ARXIV = "{http://arxiv.org/schemas/atom}"
_SCOPE = "Metadata and abstract excerpts only. Full text, peer review and retraction status were not verified."
_HEADERS = {"User-Agent": "Mark-LVI-Lab/1.0 (scientific metadata reader)"}


class _InputError(ValueError):
    pass


class _SourceError(RuntimeError):
    pass


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def _text(value, limit=500) -> str:
    if not isinstance(value, str):
        return ""
    parser = _PlainText()
    parser.feed(value[:20_000])
    return " ".join(" ".join(parser.parts).split())[:limit]


def _doi(value) -> str:
    if not isinstance(value, str) or len(value) > 300:
        raise _InputError("Provide a DOI such as 10.1234/example or a doi.org URL.")
    raw = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value.strip(), flags=re.I)
    raw = unquote(raw)
    if not re.fullmatch(r"10\.\d{4,9}/[^\s\x00-\x1f\x7f]+", raw) or len(raw) > 250:
        raise _InputError("Provide a valid DOI beginning with 10. and a registrant number.")
    return raw


def _arxiv_fetch(url: str) -> bytes:
    """One connection at a time, with at least 3 seconds after every request.

    The lock also covers errors and cooldown so concurrent calls in this app
    cannot accidentally defeat arXiv's usage guideline. No automatic retries.
    """
    global _ARXIV_NEXT
    with _ARXIV_LOCK:
        delay = _ARXIV_NEXT - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        try:
            return fetch_bytes(url, allowed_hosts={"export.arxiv.org"}, max_bytes=1_000_000,
                               timeout=15, headers=_HEADERS)
        finally:
            _ARXIV_NEXT = time.monotonic() + 3.0


def _arxiv_search(query: str, limit: int, sort: str) -> tuple[list[dict], str]:
    # A natural-language query becomes quoted all-field terms, not arbitrary
    # Lucene operators. URL encoding is separate from query construction.
    terms = [word.replace("\\", "\\\\").replace('"', '\\"') for word in query.split()]
    if len(terms) > 32:
        raise _InputError("Use at most 32 search words.")
    url = "https://export.arxiv.org/api/query?" + urlencode({
        "search_query": " AND ".join(f'all:"{word}"' for word in terms),
        "start": 0, "max_results": limit,
        "sortBy": "submittedDate" if sort == "newest" else "relevance",
        "sortOrder": "descending",
    })
    xml = _arxiv_fetch(url).decode("utf-8-sig")
    if "<!DOCTYPE" in xml.upper() or "<!ENTITY" in xml.upper():
        raise _SourceError("arXiv returned unsupported XML declarations.")
    root = ET.fromstring(xml)
    if root.tag != _ATOM + "feed":
        raise _SourceError("arXiv did not return an Atom search feed.")
    records = []
    for entry in root.findall(_ATOM + "entry")[:limit]:
        identity = entry.findtext(_ATOM + "id", "")
        if "/api/errors" in identity:
            raise _SourceError("arXiv rejected this search. Try simpler search words.")
        parsed = urlsplit(identity)
        identifier = parsed.path.removeprefix("/abs/")
        if parsed.hostname not in {"arxiv.org", "export.arxiv.org"} or not parsed.path.startswith("/abs/"):
            raise _SourceError("arXiv returned a record without a valid source identifier.")
        if not re.fullmatch(r"(?:\d{4}\.\d{4,5}|[A-Za-z][A-Za-z.\-]+/\d{7})(?:v\d+)?", identifier):
            raise _SourceError("arXiv returned an unsupported source identifier.")
        record = {
            "title": _text(entry.findtext(_ATOM + "title", "")),
            "authors": [_text(author.findtext(_ATOM + "name", ""), 100)
                        for author in entry.findall(_ATOM + "author")[:12]],
            "published": _text(entry.findtext(_ATOM + "published", ""), 40),
            "updated": _text(entry.findtext(_ATOM + "updated", ""), 40),
            "source_url": "https://arxiv.org/abs/" + identifier,
            "abstract_excerpt": _text(entry.findtext(_ATOM + "summary", ""), 2000),
            "journal_reference": _text(entry.findtext(_ARXIV + "journal_ref", ""), 300),
            "review_status": "arXiv record; peer-review status unverified",
        }
        doi = entry.findtext(_ARXIV + "doi", "")
        if doi:
            try:
                record["doi"] = _doi(doi)
                record["doi_url"] = "https://doi.org/" + quote(record["doi"], safe="/")
            except _InputError:
                record["doi"] = None
        records.append(record)
    return records, url


def _crossref_record(work: dict) -> dict:
    if not isinstance(work, dict):
        raise _SourceError("Crossref returned an invalid metadata record.")
    try:
        doi = _doi(work.get("DOI"))
    except _InputError as exc:
        raise _SourceError("Crossref returned a record without a valid DOI.") from exc
    titles = work.get("title", [])
    authors = work.get("author", [])
    container = work.get("container-title", [])
    published = work.get("published", {})
    parts = published.get("date-parts", []) if isinstance(published, dict) else []
    date_parts = parts[0] if isinstance(parts, list) and parts and isinstance(parts[0], list) else []
    record = {
        "title": _text(titles[0]) if isinstance(titles, list) and titles else "",
        "doi": doi, "source_url": "https://doi.org/" + quote(doi, safe="/"),
        "authors": [" ".join(filter(None, (_text(a.get("given"), 60), _text(a.get("family"), 60))))
                    for a in (authors[:12] if isinstance(authors, list) else []) if isinstance(a, dict)],
        "published_date_parts": [v for v in date_parts[:3] if isinstance(v, int) and not isinstance(v, bool)],
        "work_type": _text(work.get("type"), 80),
        "container": _text(container[0], 300) if isinstance(container, list) and container else "",
        "abstract_excerpt": _text(work.get("abstract"), 2000),
        "review_status": "Not verified by this metadata lookup",
    }
    citations = work.get("is-referenced-by-count")
    record["crossref_citation_count"] = citations if isinstance(citations, int) and not isinstance(citations, bool) and citations >= 0 else None
    return record


def _crossref(query: str, doi: str | None, limit: int, sort: str) -> tuple[list[dict], str]:
    url = "https://api.crossref.org/works"
    if doi:
        url += "/" + quote(doi, safe="")
    else:
        params = {"query.bibliographic": query, "rows": limit}
        if sort == "newest":
            params.update({"sort": "published", "order": "desc"})
        url += "?" + urlencode(params)
    response = fetch_json(url, allowed_hosts={"api.crossref.org"}, max_bytes=2_000_000,
                          timeout=15, headers={**_HEADERS, "Accept": "application/json"})
    if not isinstance(response, dict) or response.get("status") != "ok" or not isinstance(response.get("message"), dict):
        raise _SourceError("Crossref did not return a valid metadata response.")
    message = response["message"]
    if doi:
        record = _crossref_record(message)
        if record["doi"].casefold() != doi.casefold():
            raise _SourceError("The returned DOI does not match the requested DOI.")
        return [record], url
    items = message.get("items")
    if not isinstance(items, list):
        raise _SourceError("Crossref did not return a work list.")
    return [_crossref_record(work) for work in items[:limit]], url


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict) or set(parameters) - {"action", "query", "doi", "limit", "sort", "save"}:
            raise _InputError("Use action, query or doi, limit, sort and save only.")
        action = parameters.get("action")
        if not isinstance(action, str) or action not in {"arxiv_search", "crossref_search", "doi_lookup"}:
            raise _InputError("Choose arxiv_search, crossref_search or doi_lookup.")
        limit = parameters.get("limit", 5)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 10:
            raise _InputError("Limit must be an integer from 1 to 10.")
        sort = parameters.get("sort", "relevance")
        if not isinstance(sort, str) or sort not in {"relevance", "newest"}:
            raise _InputError("Sort must be relevance or newest.")
        save = parameters.get("save", False)
        if not isinstance(save, bool):
            raise _InputError("Save must be true or false.")
        doi = None
        query = ""
        if action == "doi_lookup":
            doi = _doi(parameters.get("doi"))
        else:
            query = parameters.get("query")
            if not isinstance(query, str) or not query.strip():
                return outcome.ask("literature_research", "Which research topic or citation should I search for?")
            if len(query) > 400 or re.search(r"[\x00-\x1f\x7f]", query):
                raise _InputError("Use a query of at most 400 characters without control characters.")
            query = query.strip()
        if save:
            get_workspace_root()  # fail before a network request if export is unconfigured
        if action == "arxiv_search":
            records, url = _arxiv_search(query, limit, sort)
            source = "arXiv"
        else:
            records, url = _crossref(query, doi, limit, sort)
            source = "Crossref"
        report = {
            "source": source, "retrieved_utc": datetime.now(timezone.utc).isoformat(),
            "scope": _SCOPE, "query": doi or query, "query_url": url,
            "result_count": len(records), "records": records,
        }
        if save:
            path = save_artifact("literature", "reading-list", ".json",
                                 json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8"))
            report["saved_file"] = relative_output(path)
        return outcome.done("literature_research", source=source, results=len(records)) + "\n" + outcome.untrusted("literature", json.dumps(report, ensure_ascii=False, indent=2))
    except (_InputError, _SourceError) as exc:
        return outcome.failed("literature_research", str(exc))
    except Exception:
        # Network errors can carry complete URLs; never echo arbitrary errors.
        return outcome.failed("literature_research", "The request or export failed. Check connectivity, workspace settings, or service availability. DOI lookup covers Crossref-registered DOIs only; rate-limited services may need a later retry.")


TOOL["handler"] = run

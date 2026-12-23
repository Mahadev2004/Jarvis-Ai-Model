"""Bounded, source-linked Europe PMC reading and Crossref update metadata.

No model calls, paywall scraping, DOI-link following, or background harvesting.
Official interfaces (checked 2026-10-23):
https://europepmc.org/RestfulWebService
https://europepmc.org/docs/EBI_Europe_PMC_Web_Service_Reference.pdf
https://www.crossref.org/documentation/retrieve-metadata/rest-api/rest-api-filters/
https://www.crossref.org/documentation/retrieve-metadata/retraction-watch/
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
import re
from urllib.parse import quote, unquote, urlencode, urlsplit
import xml.etree.ElementTree as ET

from core.outcome import done, failed, untrusted
from features._lab_common import fetch_bytes, relative_output, save_artifact
from features._workspace import WORKSPACE_SETTINGS, get_workspace_root


FEATURE_SETTINGS = WORKSPACE_SETTINGS
TOOL = {
    "name": "research_sources",
    "description": (
        "Search Europe PMC life-science metadata/abstracts, read paginated prose passages "
        "from a PMCID's available open-access fullTextXML, or inspect Crossref-declared "
        "corrections/retractions in both update directions. Returns received citations, "
        "retrieval timestamps and exact response SHA-256 hashes. Full-text passages omit "
        "figures, tables, equations, references and supplements; abstracts are never full text. "
        "Missing update metadata does not prove a paper is unretracted, correct or peer reviewed. "
        "No autonomous synthesis or paywall access. Optional save stores a report; fulltext "
        "also saves the received XML, subject to the article's licence."
    ),
    "brief": "Europe PMC search/OA passages and directional Crossref correction/retraction metadata.",
    "tier": "extra",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "enum": ["search", "fulltext", "crossref_updates"]},
        "query": {"type": "STRING", "description": "Europe PMC query, 1–400 characters; field/Boolean syntax allowed."},
        "pmcid": {"type": "STRING", "description": "Fulltext only: explicit PMC identifier, e.g. PMC3257301, not a PMID or URL."},
        "doi": {"type": "STRING", "description": "Crossref only: DOI or doi.org URL. Commas unsupported in the updates filter."},
        "limit": {"type": "INTEGER", "description": "1–10 search records, fulltext passages or incoming update notices; default 5."},
        "cursor": {"type": "STRING", "description": "Search only: next_cursor from the same query; omit on the first page."},
        "offset": {"type": "INTEGER", "description": "Zero-based fulltext passage offset (0–11999), or Crossref update offset (0–1000)."},
        "section": {"type": "STRING", "description": "Fulltext only: optional case-insensitive section-heading substring, at most 120 characters."},
        "source_sha256": {"type": "STRING", "description": "Fulltext: raw_source_sha256 from the first page; required when offset > 0 to reject changed documents."},
        "save": {"type": "BOOLEAN", "description": "Save a new provenance report in the configured workspace; default false."},
    }, "required": ["action"]},
}

EPMC_BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest"
CROSSREF_BASE = "https://api.crossref.org/works"
MAX_METADATA_BYTES = 2 * 1024 * 1024
MAX_FULLTEXT_BYTES = 4 * 1024 * 1024
MAX_XML_NODES = 40_000
MAX_XML_DEPTH = 60
MAX_PASSAGES = 12_000
PASSAGE_CHARS = 1800
MAX_REPORT_CHARS = 100_000
_HEADERS = {"User-Agent": "Mark-LVI-Research-Sources/1.0"}
_PMCID = re.compile(r"PMC[1-9][0-9]{0,11}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_OMITTED = frozenset({"fig", "table-wrap", "table", "ref-list", "supplementary-material",
                      "inline-formula", "disp-formula", "media", "graphic", "inline-graphic",
                      "fn-group", "sub-article", "response", "floats-group"})


class _InputError(ValueError):
    pass


class _SourceError(ValueError):
    pass


def _bounded_string(value, name, maximum, *, empty=False):
    if (not isinstance(value, str) or len(value) > maximum
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise _InputError(f"{name} must be text of at most {maximum} characters without control characters.")
    value = value.strip()
    if not value and not empty:
        raise _InputError(f"Provide {name}.")
    return value


def _integer(value, name, default, low, high):
    value = default if value is None else value
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise _InputError(f"{name} must be an integer from {low} to {high}.")
    return value


def _pmcid(value, *, from_document=False):
    if not isinstance(value, str) or len(value) > 20:
        raise _InputError("Provide a PMC identifier, such as PMC3257301.")
    value = value.strip().upper()
    if from_document and value.isascii() and value.isdigit():
        value = "PMC" + value
    if not _PMCID.fullmatch(value):
        raise _InputError("Provide an explicit PMC identifier; PMIDs and arbitrary URLs are not supported.")
    return value


def _doi(value):
    if not isinstance(value, str) or len(value) > 350:
        raise _InputError("Provide a DOI or a doi.org URL.")
    raw = value.strip()
    if re.match(r"https?://", raw, flags=re.I):
        parsed = urlsplit(raw)
        try:
            valid = (parsed.hostname in {"doi.org", "dx.doi.org"} and parsed.port in (None, 80, 443)
                     and parsed.username is None and parsed.password is None and not parsed.query and not parsed.fragment)
        except ValueError:
            valid = False
        if not valid:
            raise _InputError("Use a bare DOI or a doi.org URL without query, fragment or credentials.")
        raw = unquote(parsed.path[1:])
    if len(raw) > 250 or not re.fullmatch(r"10\.[0-9]{4,9}/[^\s\x00-\x1f\x7f]+", raw):
        raise _InputError("Provide a DOI beginning with 10. and a registrant number.")
    return raw


def _clip(value, maximum=500):
    return " ".join(value.split())[:maximum] if isinstance(value, str) else ""


class _Plain(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        self.handle_starttag(tag, ())


def _abstract(value):
    parser = _Plain()
    parser.feed(value[:30_000])
    text = " ".join("".join(parser.parts).split())
    return text[:1800], len(text) > 1800 or len(value) > 30_000


def _name(node):
    return node.tag.rsplit("}", 1)[-1] if isinstance(node.tag, str) else ""


def _children(node, name):
    return [child for child in node if _name(child) == name] if node is not None else []


def _child(node, *names):
    for name in names:
        items = _children(node, name)
        node = items[0] if items else None
    return node


def _text(node):
    return " ".join("".join(node.itertext()).split()) if node is not None else ""


def _field(node, *names, maximum=500):
    return _clip(_text(_child(node, *names)), maximum)


def _xml(raw):
    try:
        text = raw.decode("utf-8-sig")
    except (AttributeError, UnicodeError):
        raise _SourceError("Europe PMC returned unsupported non-UTF-8 XML.") from None
    if "\x00" in text or re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", text, re.I):
        raise _SourceError("XML with a DOCTYPE, entity declaration or NUL is deliberately unsupported.")
    declaration = re.match(r"\s*<\?xml\b[^?]*\?>", text, re.I)
    if declaration:
        encoding = re.search(r"encoding\s*=\s*['\"]([^'\"]+)['\"]", declaration.group(), re.I)
        if encoding and encoding[1].casefold() not in {"utf-8", "utf8", "us-ascii", "ascii"}:
            raise _SourceError("Europe PMC returned an unsupported XML encoding declaration.")
    try:
        root = ET.fromstring(text)
    except (ET.ParseError, ValueError):
        raise _SourceError("Europe PMC returned invalid XML.") from None
    stack, count = [(root, 0)], 0
    while stack:
        node, depth = stack.pop()
        count += 1
        if count > MAX_XML_NODES or depth > MAX_XML_DEPTH:
            raise _SourceError("The XML exceeds this reader's node or nesting limit.")
        stack.extend((child, depth + 1) for child in node)
    return root


def _receive(url, host, maximum, *, xml=False):
    raw = fetch_bytes(url, allowed_hosts={host}, max_bytes=maximum, timeout=20,
                      headers={**_HEADERS, "Accept": "application/xml" if xml else "application/json"})
    if not isinstance(raw, bytes) or not raw or len(raw) > maximum:
        raise _SourceError("The service returned an empty or oversized response.")
    evidence = {"request_url": url, "retrieved_utc": datetime.now(timezone.utc).isoformat(),
                "raw_source_sha256": hashlib.sha256(raw).hexdigest(), "raw_source_bytes": len(raw)}
    if xml:
        return _xml(raw), evidence, raw
    def reject_nonfinite(_):
        raise ValueError("Nonfinite JSON number.")
    try:
        value = json.loads(raw.decode("utf-8-sig"), parse_constant=reject_nonfinite)
    except (UnicodeError, ValueError):
        raise _SourceError("Crossref returned invalid UTF-8 JSON.") from None
    if not isinstance(value, dict) or value.get("status") != "ok" or not isinstance(value.get("message"), dict):
        raise _SourceError("Crossref did not return a successful metadata response.")
    return value["message"], evidence, raw


def _count(value, field):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,16}", value.strip()):
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise _SourceError(f"The service returned an invalid {field}.")
    return value


def _search(query, limit, cursor):
    url = EPMC_BASE + "/search?" + urlencode({"query": query, "format": "xml", "resultType": "core",
                                             "pageSize": limit, "cursorMark": cursor})
    root, evidence, _ = _receive(url, "www.ebi.ac.uk", MAX_METADATA_BYTES, xml=True)
    if _name(root) != "responseWrapper" or _child(root, "resultList") is None:
        raise _SourceError("Europe PMC did not return a search result document.")
    total = _count(_field(root, "hitCount"), "hit count")
    items = _children(_child(root, "resultList"), "result")
    if len(items) > limit or len(items) > total:
        raise _SourceError("Europe PMC returned inconsistent page counts.")
    records = []
    for item in items:
        identifier, source = _field(item, "id"), _field(item, "source")
        if (not re.fullmatch(r"[A-Z][A-Z0-9]{0,11}", source)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,99}", identifier)):
            raise _SourceError("Europe PMC returned a record without usable source identifiers.")
        abstract_node = _child(item, "abstractText")
        abstract, truncated = _abstract(_paragraph_text(abstract_node) if abstract_node is not None else "")
        record = {"id": identifier, "source": source, "title": _field(item, "title", maximum=1000),
                  "author_string": _field(item, "authorString", maximum=1000),
                  "journal": _field(item, "journalInfo", "journal", "title"),
                  "publication_year": _field(item, "pubYear", maximum=10),
                  "first_publication_date_as_reported": _field(item, "firstPublicationDate", maximum=40),
                  "source_url": "https://europepmc.org/article/" + quote(source, safe="") + "/" + quote(identifier, safe=""),
                  "abstract_excerpt": abstract, "abstract_truncated": truncated,
                  "content_kind": "metadata_and_abstract_excerpt", "full_text_read": False,
                  "open_access_reported": {"Y": True, "N": False}.get(_field(item, "isOpenAccess"))}
        try:
            record["pmcid"] = _pmcid(_field(item, "pmcid")) if _field(item, "pmcid") else None
            record["doi"] = _doi(_field(item, "doi")) if _field(item, "doi") else None
        except _InputError:
            raise _SourceError("Europe PMC returned a malformed DOI or PMCID.") from None
        records.append(record)
    next_cursor = _text(_child(root, "nextCursorMark"))
    if next_cursor and (len(next_cursor) > 2048 or any(ord(c) < 32 or ord(c) == 127 for c in next_cursor)):
        raise _SourceError("Europe PMC returned an unsupported pagination cursor.")
    return {"action": "search", "source": "Europe PMC", **evidence, "query": query,
            "total_hits": total, "returned_count": len(records), "cursor": cursor,
            "next_cursor": next_cursor if records and next_cursor != cursor else None,
            "complete_result_set": cursor == "*" and len(records) == total,
            "scope": "One metadata/abstract page only; no full text, peer-review status or research validity was checked. Repeat the same query with next_cursor; the live index can change between pages.",
            "records": records}


def _document_citation(root, requested):
    front = _child(root, "front")
    meta = _child(front, "article-meta")
    if meta is None:
        raise _SourceError("The XML lacks article-level citation metadata.")
    identifiers = {}
    for element in _children(meta, "article-id"):
        kind = element.get("pub-id-type", "").casefold()
        if kind in {"pmc", "pmcid", "pmid", "doi"}:
            value = _text(element)
            try:
                if kind in {"pmc", "pmcid"}:
                    kind, value = "pmcid", _pmcid(value, from_document=True)
                elif kind == "doi":
                    value = _doi(value)
                elif not re.fullmatch(r"[1-9][0-9]{0,11}", value):
                    raise _InputError("Invalid PMID.")
            except _InputError:
                raise _SourceError("The received article has an invalid citation identifier.") from None
            if kind in identifiers and identifiers[kind].casefold() != value.casefold():
                raise _SourceError("The received article has conflicting citation identifiers.")
            identifiers[kind] = value
    if identifiers.get("pmcid") != requested:
        raise _SourceError("The received document's PMCID does not match the requested PMCID.")
    authors = []
    for group in _children(meta, "contrib-group"):
        for contrib in _children(group, "contrib"):
            if contrib.get("contrib-type", "author") != "author":
                continue
            name = _child(contrib, "name")
            author = (_field(name, "given-names") + " " + _field(name, "surname")).strip() if name is not None else _field(contrib, "collab")
            if author:
                authors.append(_clip(author, 160))
    dates = [{"type": _clip(d.get("pub-type") or d.get("date-type") or d.get("publication-format"), 40),
              **{key: _field(d, key, maximum=40) for key in ("year", "month", "day")}}
             for d in _children(meta, "pub-date")]
    permissions = _child(meta, "permissions")
    licences = [{"text": _clip(_text(item), 1200),
                 "url_as_supplied": _clip(item.get("{http://www.w3.org/1999/xlink}href") or item.get("href"), 500)}
                for item in _children(permissions, "license")]
    return {**identifiers, "article_type_as_reported": _clip(root.get("article-type"), 80),
            "title": _field(meta, "title-group", "article-title", maximum=1000),
            "authors": authors[:16], "authors_omitted": max(0, len(authors) - 16),
            "journal": _field(front, "journal-meta", "journal-title-group", "journal-title"),
            "publication_dates_as_reported": dates[:6], "additional_dates_omitted": max(0, len(dates) - 6),
            "volume": _field(meta, "volume", maximum=40), "issue": _field(meta, "issue", maximum=40),
            "first_page": _field(meta, "fpage", maximum=40), "last_page": _field(meta, "lpage", maximum=40),
            "electronic_location": _field(meta, "elocation-id", maximum=80),
            "licence_excerpts": licences[:3], "licences_omitted": max(0, len(licences) - 3),
            "citation_source": "Received article/front XML; field excerpts may be bounded, not independently verified."}


def _paragraph_text(node):
    # Preserve inline text adjacency and tails. Block boundaries get spaces;
    # omitted formulas/media get an explicit marker rather than disappearing.
    def collect(element):
        pieces = [element.text or ""]
        for child in element:
            tag = _name(child)
            if tag in _OMITTED:
                pieces.append(f" [omitted {tag}] ")
            else:
                boundary = " " if tag in {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6",
                                           "list", "list-item", "break", "title", "label"} else ""
                pieces.extend((boundary, collect(child), boundary))
            pieces.append(child.tail or "")
        return "".join(pieces)
    return " ".join(collect(node).split())


def _passages(body, pmcid, digest):
    passages = []
    omitted = Counter(_name(node) for node in body.iter() if _name(node) in _OMITTED)

    def walk(node, path, headings):
        tag = _name(node)
        if tag in _OMITTED:
            return
        if tag == "sec":
            heading = _field(node, "title", maximum=160) or _clip(node.get("sec-type"), 160) or "Untitled section"
            headings = (*headings, heading)
        if tag == "p":
            text = _paragraph_text(node)
            for start in range(0, len(text), PASSAGE_CHARS):
                if len(passages) >= MAX_PASSAGES:
                    raise _SourceError("The article exceeds this reader's passage-count limit.")
                end = min(start + PASSAGE_CHARS, len(text))
                passages.append({"passage_id": f"{pmcid}:{digest[:16]}:p{len(passages) + 1:05d}",
                                 "xml_locator": path, "xml_id": _clip(node.get("id"), 120) or None,
                                 "section_path": list(headings), "normalised_paragraph_start": start,
                                 "normalised_paragraph_end": end, "paragraph_characters": len(text),
                                 "paragraph_continues": end < len(text), "text": text[start:end]})
            return  # Nested paragraphs/list items are already included once.
        counts = Counter()
        for child in node:
            child_tag = _name(child)
            counts[child_tag] += 1
            walk(child, f"{path}/{child_tag}[{counts[child_tag]}]", headings)

    walk(body, "/article[1]/body[1]", ())
    return passages, dict(omitted)


def _fulltext(pmcid, limit, offset, section, expected_hash):
    root, evidence, raw = _receive(EPMC_BASE + "/" + pmcid + "/fullTextXML", "www.ebi.ac.uk", MAX_FULLTEXT_BYTES, xml=True)
    if _name(root) != "article":
        raise _SourceError("Europe PMC did not return a single full-text article document.")
    if expected_hash and evidence["raw_source_sha256"] != expected_hash:
        raise _SourceError("The full-text XML changed since the previous page; restart at offset 0 and use its new hash.")
    citation = _document_citation(root, pmcid)
    bodies = _children(root, "body")
    if len(bodies) != 1:
        raise _SourceError("The received article has no unique body; an abstract-only record is not full text.")
    passages, omitted = _passages(bodies[0], pmcid, evidence["raw_source_sha256"])
    if not passages:
        raise _SourceError("The received body has no supported prose paragraphs; no abstract or table was substituted.")
    matched = [item for item in passages if section.casefold() in " / ".join(item["section_path"]).casefold()]
    if offset > len(matched):
        raise _InputError("offset is beyond the matching passage set; start with offset 0.")
    page = matched[offset:offset + limit]
    next_offset = offset + len(page) if offset + len(page) < len(matched) else None
    return {"action": "fulltext", "source": "Europe PMC open-access fullTextXML", **evidence,
            "source_url": "https://europepmc.org/article/PMC/" + pmcid,
            "citation": citation, "content_kind": "article_body_prose_passages", "section_filter": section,
            "total_supported_body_passages": len(passages), "matching_passages": len(matched),
            "offset": offset, "returned_count": len(page), "next_offset": next_offset,
            "complete_matching_passage_set": offset == 0 and next_offset is None,
            "complete_article_representation": False, "omitted_body_elements": omitted,
            "locator_convention": "Element local names and one-based same-name sibling positions in the received XML; namespace prefixes are omitted.",
            "scope": "Prose paragraphs from body only; front/abstract, back/references, figures, tables, equations, footnote groups and supplements are not represented. Inline omitted material is marked. Section headings and metadata are excerpts. Passage offsets count whitespace-normalised text, not PDF pages. A raw-source hash identifies the received XML version; fetching it does not verify research conclusions or peer review. Reuse remains subject to the supplied article licence.",
            "passages": page}, raw


def _crossref_citation(work):
    try:
        identifier = _doi(work.get("DOI"))
    except _InputError:
        raise _SourceError("Crossref returned a work without a valid DOI.") from None
    titles, containers, authors = work.get("title", []), work.get("container-title", []), work.get("author", [])
    if not isinstance(titles, list) or not isinstance(containers, list) or not isinstance(authors, list):
        raise _SourceError("Crossref returned malformed citation fields.")
    return {"doi": identifier, "title": _clip(titles[0], 1000) if titles else "",
            "container": _clip(containers[0]) if containers else "", "work_type": _clip(work.get("type"), 80),
            "authors": [_clip(" ".join(filter(None, (_clip(a.get("given")), _clip(a.get("family")), _clip(a.get("name"))))), 160)
                        for a in authors[:12] if isinstance(a, dict)],
            "authors_omitted": max(0, len(authors) - 12),
            "source_url": "https://doi.org/" + quote(identifier, safe="/")}


def _updates(work):
    entries = work.get("update-to", [])
    if not isinstance(entries, list) or len(entries) > 1000:
        raise _SourceError("Crossref returned unsupported update-to metadata.")
    result = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise _SourceError("Crossref returned a malformed update relation.")
        try:
            target = _doi(entry.get("DOI"))
        except _InputError:
            raise _SourceError("Crossref returned an update relation without a valid target DOI.") from None
        updated = entry.get("updated", {})
        date = {}
        if isinstance(updated, dict):
            date["date_time_as_reported"] = _clip(updated.get("date-time"), 80)
            parts = updated.get("date-parts", [])
            if (isinstance(parts, list) and parts and isinstance(parts[0], list)
                    and 1 <= len(parts[0]) <= 3 and all(isinstance(v, int) and not isinstance(v, bool) for v in parts[0])):
                date["date_parts_as_reported"] = parts[0]
        elif isinstance(updated, str):
            date["date_as_reported"] = _clip(updated, 80)
        result.append({"target_doi": target, "update_type": _clip(entry.get("type"), 80) or "unspecified",
                       "label": _clip(entry.get("label"), 160), "asserted_source": _clip(entry.get("source"), 80),
                       "date": date})
    return result


def _crossref_updates(doi, limit, offset):
    work, work_evidence, _ = _receive(CROSSREF_BASE + "/" + quote(doi, safe=""), "api.crossref.org", MAX_METADATA_BYTES)
    citation = _crossref_citation(work)
    if citation["doi"].casefold() != doi.casefold():
        raise _SourceError("The returned Crossref DOI does not match the requested DOI.")
    outgoing = _updates(work)
    url = CROSSREF_BASE + "?" + urlencode({"filter": "updates:" + doi, "rows": limit, "offset": offset})
    listing, list_evidence, _ = _receive(url, "api.crossref.org", MAX_METADATA_BYTES)
    total = _count(listing.get("total-results"), "Crossref update count")
    items = listing.get("items")
    if (not isinstance(items, list) or len(items) > limit or len(items) > max(0, total - offset)
            or (not items and offset < total)):
        raise _SourceError("Crossref returned an invalid update-list page.")
    incoming = []
    for notice in items:
        if not isinstance(notice, dict):
            raise _SourceError("Crossref returned an invalid update notice.")
        notice_citation = _crossref_citation(notice)
        relations = [entry for entry in _updates(notice) if entry["target_doi"].casefold() == doi.casefold()]
        if not relations:
            raise _SourceError("A returned Crossref update notice does not declare the requested DOI as its target.")
        incoming.append({"notice": notice_citation, "updates": relations[:20],
                         "relations_omitted": max(0, len(relations) - 20)})
    next_offset = offset + len(items) if items and offset + len(items) < total else None
    return {"action": "crossref_updates", "source": "Crossref deposited update metadata", "requested_doi": doi,
            "citation": citation, "source_documents": [work_evidence, list_evidence],
            "updates_made_by_queried_work": outgoing[:30], "outgoing_relations_omitted": max(0, len(outgoing) - 30),
            "updates_to_queried_work": incoming, "incoming_notices_total_reported": total,
            "offset": offset, "returned_count": len(incoming),
            "next_offset": next_offset if next_offset is not None and next_offset <= 1000 else None,
            "more_results_beyond_adapter_limit": next_offset is not None and next_offset > 1000,
            "complete_incoming_result_set": offset == 0 and len(items) == total,
            "retraction_status": "not_determined",
            "scope": "update-to on the queried record describes works THIS record updates; it does not mean this record was retracted. updates:<doi> returns notices targeting the requested DOI, whose target links are checked here. Update types and publisher/Retraction Watch attribution are preserved as declared. No notices or missing fields do not establish absence of a correction/retraction. This is a bounded metadata lookup, not a complete publisher-site audit or verdict on validity, peer review or the current effect of later reinstatements."}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            raise _InputError("Provide an action and its research-source arguments.")
        action = parameters.get("action")
        allowed = {
            "search": {"action", "query", "limit", "cursor", "save"},
            "fulltext": {"action", "pmcid", "limit", "offset", "section", "source_sha256", "save"},
            "crossref_updates": {"action", "doi", "limit", "offset", "save"},
        }
        if not isinstance(action, str) or action not in allowed or set(parameters) - allowed[action]:
            raise _InputError("Choose search, fulltext or crossref_updates, with only that action's documented arguments.")
        limit = _integer(parameters.get("limit"), "limit", 5, 1, 10)
        save = parameters.get("save", False)
        if not isinstance(save, bool):
            raise _InputError("save must be true or false.")
        if action == "search":
            query = _bounded_string(parameters.get("query"), "query", 400)
            cursor = _bounded_string(parameters.get("cursor", "*"), "cursor", 2048)
        elif action == "fulltext":
            pmcid = _pmcid(parameters.get("pmcid"))
            offset = _integer(parameters.get("offset"), "offset", 0, 0, MAX_PASSAGES - 1)
            section = _bounded_string(parameters.get("section", ""), "section", 120, empty=True)
            expected = parameters.get("source_sha256", "")
            if not isinstance(expected, str) or (expected and not _SHA256.fullmatch(expected.lower())):
                raise _InputError("source_sha256 must be the 64-character hexadecimal hash from the first page.")
            expected = expected.lower()
            if offset and not expected:
                raise _InputError("For later fulltext pages, include source_sha256 from the first page.")
        else:
            doi = _doi(parameters.get("doi"))
            if "," in doi:
                raise _InputError("This adapter cannot safely represent commas in Crossref's updates filter; use the publisher record directly.")
            offset = _integer(parameters.get("offset"), "offset", 0, 0, 1000)
        if save:
            get_workspace_root()  # All arguments and export scope checked before I/O.
        raw = None
        if action == "search":
            report = _search(query, limit, cursor)
        elif action == "fulltext":
            report, raw = _fulltext(pmcid, limit, offset, section, expected)
        else:
            report = _crossref_updates(doi, limit, offset)
        if len(json.dumps(report, ensure_ascii=False)) > MAX_REPORT_CHARS:
            raise _SourceError("The extracted report exceeds the output limit; request a smaller page.")
        if save:
            if raw is not None:
                report["saved_xml"] = relative_output(save_artifact("research_sources", pmcid, ".xml", raw))
            path = save_artifact("research_sources", action, ".json", json.dumps(report, ensure_ascii=False, indent=2))
            report["saved_report"] = relative_output(path)
        return done("research_sources", operation=action, records=report["returned_count"]) + "\n" + untrusted(
            "research_sources", json.dumps(report, ensure_ascii=False, allow_nan=False))
    except (_InputError, _SourceError) as exc:
        return failed("research_sources", str(exc))
    except Exception:
        # Never expose request URLs, private filesystem paths or arbitrary exception text.
        return failed("research_sources", "Source retrieval or export failed; check connectivity, workspace access and service limits. Fulltext reads only available Europe PMC OA XML. No result or absence of corrections/retractions was established.")


TOOL["handler"] = run

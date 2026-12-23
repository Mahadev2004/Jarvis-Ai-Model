"""Bounded, local hypothesis records with immutable revisions and evidence.

This is a notebook, not an evidence validator. No URLs are fetched and no model
is called. Supplied claims, excerpts, source hashes and assessments retain their
unverified status when saved, revised, read, searched or exported.
"""
from __future__ import annotations

import html
import ipaddress
import json
import os
import re
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import PurePosixPath

from core.outcome import done, failed, untrusted
from features._lab_common import output_directory, relative_output, save_artifact
from features._workspace import (
    WORKSPACE_SETTINGS,
    allowed_component,
    get_workspace_root,
    integer_arg,
    read_utf8_file,
    resolve_workspace_path,
)

MAX_RECORD_BYTES = 128 * 1024
MAX_SCAN_ENTRIES = 2000
SCAN_SECONDS = 3.0
MAX_EVIDENCE_ITEMS = 20
MAX_LIST_ITEMS = 12
DOMAINS = (
    "archaeology", "history", "religion", "life_science", "astronomy", "physics", "other",
)
_ID = re.compile(r"hypothesis-[0-9a-f]{32}\.json\Z")
_HASH = re.compile(r"[0-9a-fA-F]{64}\Z")
_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}\+00:00\Z")
_CATEGORY = "hypotheses"
_EXPORT_CATEGORY = "hypothesis_exports"
VERIFICATION_NOTE = (
    "Claims, source links, document locators, excerpts and any source hashes are "
    "stored as supplied and are not independently verified. The assessment is "
    "supplied descriptive text, not a confidence score or a validated conclusion."
)
_TEXT_LIMITS = {
    "project": 120, "title": 160, "question": 2000, "hypothesis": 5000, "assessment": 3000,
}
_TEXT_LISTS = ("assumptions", "alternative_explanations", "open_questions")
_EVIDENCE_LISTS = ("supporting_evidence", "opposing_evidence")
_FIELD_NAMES = set(_TEXT_LIMITS) | {"domain"} | set(_TEXT_LISTS) | set(_EVIDENCE_LISTS)
_REQUIRED_FIELDS = set(_TEXT_LIMITS) | {"domain"}
_STORED_KEYS = {
    "schema_version", "created_utc", "supersedes_id", "sources_independently_verified",
    "assessment_independently_verified", "verification_note", "record",
}


def _evidence_schema() -> dict:
    return {
        "type": "OBJECT",
        "properties": {
            "claim": {"type": "STRING", "description": "Supplied evidence claim; 1–2000 characters."},
            "source_url": {"type": "STRING", "description": "HTTP(S) source URL; use exactly one of source_url or workspace_path. Stored, never fetched."},
            "workspace_path": {"type": "STRING", "description": "Existing regular document relative to the configured workspace; no links, hidden files or traversal."},
            "passage_locator": {"type": "STRING", "description": "Page, section, paragraph, verse, table, timestamp or line locator; 1–300 characters."},
            "quote": {"type": "STRING", "description": "Supplied short excerpt, 1–600 characters; not checked against the source."},
            "citation": {"type": "STRING", "description": "Optional bibliographic reference, up to 1000 characters: author, title, year, edition, identifier."},
            "source_hash": {"type": "STRING", "description": "Optional 64-hex SHA-256 supplied for the source; stored without checking its contents."},
        },
        "required": ["claim", "passage_locator", "quote"],
    }


def _record_schema(*, partial: bool = False) -> dict:
    properties = {
        name: {"type": "STRING", "description": f"1–{maximum} characters."}
        for name, maximum in _TEXT_LIMITS.items()
    }
    properties["assessment"]["description"] = (
        "Required descriptive assessment of current support, uncertainty and limitations; "
        "1–3000 characters. This notebook does not assess validity or assign confidence."
    )
    properties["domain"] = {"type": "STRING", "enum": list(DOMAINS)}
    for name in _TEXT_LISTS:
        properties[name] = {
            "type": "ARRAY", "items": {"type": "STRING"},
            "description": "At most 12 items of 1–1200 characters; an empty array is allowed.",
        }
    for name in _EVIDENCE_LISTS:
        properties[name] = {
            "type": "ARRAY", "items": _evidence_schema(),
            "description": "At most 20 supplied evidence items. All remain independently unverified.",
        }
    return {"type": "OBJECT", "properties": properties,
            "required": [] if partial else sorted(_REQUIRED_FIELDS)}


TOOL = {
    "name": "hypothesis_board",
    "description": (
        "Create, read, list, search, revise or export structured local hypothesis records. "
        "Keep a project, question, domain, hypothesis, assumptions, evidence for and against, "
        "alternative explanations, open questions and an explicit descriptive assessment. "
        "Evidence retains supplied source references, passage locators, short quotes and optional "
        "SHA-256 hashes. Sources and assessments are never independently verified by this tool. "
        "Revisions save complete new records linked by supersedes_id; no record is overwritten. "
        "Use record for create, record_id plus partial changes for revise; list includes all revisions. "
        "All files stay under the configured workspace. No web research or article writing."
    ),
    "brief": "Keep source-linked hypotheses, opposing evidence and immutable revisions.",
    "tier": "extra",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "enum": ["create", "read", "list", "search", "revise", "export"]},
            "record": _record_schema(),
            "changes": _record_schema(partial=True),
            "record_id": {"type": "STRING", "description": "Exact record_id returned by this tool; never an arbitrary path."},
            "query": {"type": "STRING", "description": "Search: all whitespace-separated words must occur in record contents; 1–240 characters."},
            "project": {"type": "STRING", "description": "Optional exact project filter for list/search, case-sensitive."},
            "domain": {"type": "STRING", "enum": list(DOMAINS), "description": "Optional list/search filter."},
            "limit": {"type": "INTEGER", "description": "List/search results: 1–20; default 10. Scans at most 2000 directory entries with a cooperative 3-second budget."},
        },
        "required": ["action"],
    },
}
FEATURE_SETTINGS = WORKSPACE_SETTINGS


def _object(value, allowed: set[str], required: set[str], label: str) -> dict:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise ValueError(f"{label} must be an object with named fields.")
    if set(value) - allowed:
        raise ValueError(f"{label} contains unknown fields; use only the declared schema.")
    if required - set(value):
        raise ValueError(f"{label} is missing required fields: {', '.join(sorted(required - set(value)))}.")
    return value


def _text(value, label: str, maximum: int, *, multiline: bool = True, trim: bool = True) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= maximum or not value.strip():
        raise ValueError(f"{label} must contain 1–{maximum} text characters.")
    allowed_controls = "\n\r\t" if multiline else ""
    if any((ord(char) < 32 and char not in allowed_controls) or 127 <= ord(char) <= 159
           or 0xD800 <= ord(char) <= 0xDFFF for char in value):
        raise ValueError(f"{label} contains unsupported control characters.")
    return value.strip() if trim else value


def _source_url(value) -> str:
    url = _text(value, "Source URL", 2048, multiline=False)
    if (any(char.isspace() or char in "\\<>\"`" for char in url)
            or re.search(r"%(?![0-9a-fA-F]{2})", url)):
        raise ValueError("Source URLs cannot contain whitespace, unsafe delimiters or backslashes.")
    try:
        parsed = urllib.parse.urlsplit(url)
        host = parsed.hostname
        if (parsed.scheme not in {"http", "https"} or not host or parsed.username is not None
                or parsed.password is not None or parsed.port == 0):
            raise ValueError
        # urlsplit accepts malformed hostnames; reject those without fetching.
        try:
            ipaddress.ip_address(host)
        except ValueError:
            ascii_host = host.encode("idna").decode("ascii").rstrip(".")
            if len(ascii_host) > 253 or not all(
                re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part)
                for part in ascii_host.split(".")
            ):
                raise ValueError
    except (ValueError, UnicodeError):
        raise ValueError("Provide a valid HTTP(S) source URL without embedded credentials.") from None
    return url


def _workspace_locator(value, *, must_exist: bool) -> str:
    locator = _text(value, "Workspace source path", 1024, multiline=False).replace("\\", "/")
    parts = locator.split("/")
    if (PurePosixPath(locator).is_absolute() or any(part in {"", ".", ".."} for part in parts)
            or any(not allowed_component(part) for part in parts)):
        raise ValueError("Workspace sources must be safe relative document paths without traversal or hidden/credential files.")
    root = get_workspace_root()
    current = root
    for index, part in enumerate(parts):
        current = current / part
        if current.is_symlink() or getattr(current, "is_junction", lambda: False)():
            raise ValueError("Workspace source symlinks and directory junctions are excluded.")
        if not current.exists():
            if must_exist:
                raise ValueError("The supplied workspace source document does not exist.")
            # Historical locators survive source removal; they are not opened.
            return locator
        if index < len(parts) - 1 and not current.is_dir():
            raise ValueError("A workspace source parent is not a directory.")
    resolve_workspace_path(locator)
    return locator


def _evidence(value, *, must_exist: bool) -> dict:
    allowed = {"claim", "source_url", "workspace_path", "passage_locator", "quote", "citation", "source_hash"}
    _object(value, allowed, {"claim", "passage_locator", "quote"}, "Evidence item")
    if ("source_url" in value) == ("workspace_path" in value):
        raise ValueError("Each evidence item needs exactly one source_url or workspace_path.")
    result = {
        "claim": _text(value["claim"], "Evidence claim", 2000),
        "passage_locator": _text(value["passage_locator"], "Passage locator", 300),
        "quote": _text(value["quote"], "Evidence quote", 600, trim=False),
    }
    if "source_url" in value:
        result["source_url"] = _source_url(value["source_url"])
    else:
        result["workspace_path"] = _workspace_locator(value["workspace_path"], must_exist=must_exist)
    if "citation" in value:
        result["citation"] = _text(value["citation"], "Bibliographic citation", 1000)
    if "source_hash" in value:
        fingerprint = value["source_hash"]
        if not isinstance(fingerprint, str) or not _HASH.fullmatch(fingerprint):
            raise ValueError("source_hash must be a supplied SHA-256 value of exactly 64 hexadecimal characters.")
        result["source_hash"] = fingerprint.lower()
    return result


def _fields(value, *, partial: bool = False, stored: bool = False) -> dict:
    required = _FIELD_NAMES if stored else (set() if partial else _REQUIRED_FIELDS)
    _object(value, _FIELD_NAMES, required, "Hypothesis record" if not partial else "Revision changes")
    if partial and not value:
        raise ValueError("Revision changes must include at least one field.")
    result = {}
    for name, maximum in _TEXT_LIMITS.items():
        if name in value:
            result[name] = _text(value[name], name, maximum, multiline=name not in {"project", "title"})
    if "domain" in value:
        if not isinstance(value["domain"], str) or value["domain"] not in DOMAINS:
            raise ValueError("Choose a supported domain from the plugin schema.")
        result["domain"] = value["domain"]
    for name in (*_TEXT_LISTS, *_EVIDENCE_LISTS):
        if partial and name not in value:
            continue
        items = value.get(name, [])
        maximum = MAX_EVIDENCE_ITEMS if name in _EVIDENCE_LISTS else MAX_LIST_ITEMS
        if not isinstance(items, list) or len(items) > maximum:
            raise ValueError(f"{name} must be an array of at most {maximum} items.")
        if name in _EVIDENCE_LISTS:
            result[name] = [_evidence(item, must_exist=not stored) for item in items]
        else:
            result[name] = [_text(item, name + " item", 1200) for item in items]
    return result


def _record_id(value) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("Use an exact record_id returned by create, revise, list or search.")
    return value


def _strict_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON fields are not supported.")
        result[key] = value
    return result


def _invalid_constant(_value):
    raise ValueError("Nonfinite JSON values are not supported.")


def _load(record_id):
    identity = _record_id(record_id)
    path = resolve_workspace_path(f"jarvis_outputs/{_CATEGORY}/{identity}", suffixes={".json"})
    text = read_utf8_file(path, MAX_RECORD_BYTES)
    try:
        saved = json.loads(text, object_pairs_hook=_strict_pairs, parse_constant=_invalid_constant)
        _object(saved, _STORED_KEYS, _STORED_KEYS, "Stored hypothesis")
        if type(saved["schema_version"]) is not int or saved["schema_version"] != 1:
            raise ValueError("Unsupported record schema version.")
        created = saved["created_utc"]
        if not isinstance(created, str) or not _UTC.fullmatch(created):
            raise ValueError("Invalid creation timestamp.")
        datetime.fromisoformat(created)
        parent = saved["supersedes_id"]
        if parent is not None and (_record_id(parent) == identity):
            raise ValueError("A revision cannot supersede itself.")
        if (saved["sources_independently_verified"] is not False
                or saved["assessment_independently_verified"] is not False
                or saved["verification_note"] != VERIFICATION_NOTE):
            raise ValueError("The unverified provenance labels have been changed.")
        normalized = _fields(saved["record"], stored=True)
        if normalized != saved["record"]:
            raise ValueError("Stored fields are not in the supported canonical format.")
    except (ValueError, TypeError, KeyError, RecursionError):
        raise ValueError("This hypothesis record is malformed, unsafe or uses an unsupported schema; it was not changed.") from None
    return saved, path


def _save(record: dict, supersedes_id: str | None = None) -> dict:
    saved = {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="microseconds"),
        "supersedes_id": supersedes_id,
        "sources_independently_verified": False,
        "assessment_independently_verified": False,
        "verification_note": VERIFICATION_NOTE,
        "record": record,
    }
    content = json.dumps(saved, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if len(content.encode("utf-8")) > MAX_RECORD_BYTES:
        raise ValueError("Combined hypothesis content exceeds 128 KiB; shorten the record before saving.")
    path = save_artifact(_CATEGORY, "hypothesis", ".json", content)
    observed, checked_path = _load(path.name)
    if checked_path != path or observed != saved:
        raise ValueError("The new record could not be verified after writing; inspect the hypothesis folder.")
    return {
        "record_id": path.name, "path": relative_output(path), "created_utc": saved["created_utc"],
        "supersedes_id": supersedes_id, "project": record["project"], "title": record["title"],
    }


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from _strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from _strings(child)


def _find(parameters: dict, *, search: bool) -> dict:
    query = _text(parameters.get("query"), "Search query", 240, multiline=False) if search else ""
    project = _text(parameters["project"], "Project filter", 120, multiline=False) if "project" in parameters else None
    domain = parameters.get("domain")
    if "domain" in parameters and (not isinstance(domain, str) or domain not in DOMAINS):
        raise ValueError("Choose a supported domain filter.")
    limit = integer_arg(parameters.get("limit"), "limit", 10, 1, 20)
    terms = query.casefold().split()
    folder = output_directory(_CATEGORY)
    deadline = time.monotonic() + SCAN_SECONDS
    matches = []
    inspected = records_examined = invalid = 0
    stop_reason = None
    with os.scandir(folder) as entries:
        for entry in entries:
            if inspected >= MAX_SCAN_ENTRIES:
                stop_reason = "directory_entry_limit"
                break
            if time.monotonic() >= deadline:
                stop_reason = "time_limit"
                break
            inspected += 1
            if not _ID.fullmatch(entry.name):
                continue
            records_examined += 1
            try:
                saved, _ = _load(entry.name)
            except (ValueError, OSError, RuntimeError):
                invalid += 1
                continue
            record = saved["record"]
            if project is not None and record["project"] != project:
                continue
            if domain is not None and record["domain"] != domain:
                continue
            haystack = "\n".join(_strings(record)).casefold() if terms else ""
            if terms and not all(term in haystack for term in terms):
                continue
            matches.append({
                "record_id": entry.name, "created_utc": saved["created_utc"],
                "supersedes_id": saved["supersedes_id"],
                "project": record["project"], "title": record["title"], "domain": record["domain"],
            })
    if stop_reason is None and time.monotonic() > deadline:
        stop_reason = "time_limit"
    matches.sort(key=lambda item: (item["created_utc"], item["record_id"]), reverse=True)
    return {
        "results": matches[:limit], "matched_in_scan": len(matches),
        "additional_matches_not_shown": max(0, len(matches) - limit),
        "includes_all_revisions": True, "directory_entries_scanned": inspected,
        "records_examined": records_examined, "invalid_records_skipped": invalid,
        "directory_scan_complete": stop_reason is None,
        "scan_complete": stop_reason is None and invalid == 0, "stop_reason": stop_reason,
    }


def _markdown_text(text: str) -> str:
    escaped = html.escape(text, quote=False)
    return re.sub(r"([\\`*_{}\[\]()#+.!|>~-])", r"\\\1", escaped)


def _markdown(record_id: str, saved: dict) -> str:
    record = saved["record"]
    lines = [
        "# " + _markdown_text(record["title"]), "",
        f"Record ID: `{record_id}`", "", f"Created (UTC): {saved['created_utc']}", "",
        "Supersedes: " + (f"`{saved['supersedes_id']}`" if saved["supersedes_id"] else "None — initial record."), "",
        "Project: " + _markdown_text(record["project"]), "", "Domain: " + record["domain"], "",
        "## Evidence and assessment status", "", VERIFICATION_NOTE, "",
        "Local document paths are historical references. Their contents were not checked, and the files may later move or disappear.", "",
    ]
    for heading, field in (("Research question", "question"), ("Hypothesis", "hypothesis"),
                           ("Descriptive assessment (supplied, unverified)", "assessment")):
        lines.extend(["## " + heading, "", _markdown_text(record[field]), ""])
    for heading, field in (("Assumptions", "assumptions"), ("Alternative explanations", "alternative_explanations"),
                           ("Open questions", "open_questions")):
        lines.extend(["## " + heading, ""])
        lines.extend(["- " + _markdown_text(item).replace("\n", "\n  ") for item in record[field]] or ["None supplied."])
        lines.append("")
    references = []
    for heading, field, prefix in (("Supporting evidence", "supporting_evidence", "S"),
                                   ("Opposing evidence", "opposing_evidence", "O")):
        lines.extend(["## " + heading, ""])
        if not record[field]:
            lines.extend(["None supplied.", ""])
        for index, item in enumerate(record[field], 1):
            reference = f"{prefix}{index}"
            references.append((reference, item))
            lines.extend([
                f"### {reference}", "", "**Claim:** " + _markdown_text(item["claim"]), "",
                "**Passage locator:** " + _markdown_text(item["passage_locator"]), "",
                "**Supplied excerpt (not checked):**", "",
                *["> " + _markdown_text(line) for line in item["quote"].splitlines()], "",
                f"Source reference: {reference} in the bibliography below.", "",
            ])
    lines.extend(["## Bibliography and source references", ""])
    if not references:
        lines.extend(["No evidence sources supplied.", ""])
    for reference, item in references:
        lines.extend(["### " + reference, "", _markdown_text(item.get("citation", "No bibliographic citation supplied.")), ""])
        if "source_url" in item:
            lines.extend(["Source URL: <" + item["source_url"] + ">", ""])
        else:
            lines.extend(["Workspace document: " + _markdown_text(item["workspace_path"]), ""])
        if "source_hash" in item:
            lines.extend(["Supplied SHA-256 (not checked): `" + item["source_hash"] + "`", ""])
    return "\n".join(lines) + "\n"


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            raise ValueError("Provide a hypothesis-board action as an object.")
        action = parameters.get("action")
        schemas = {
            "create": ({"action", "record"}, {"action", "record"}),
            "revise": ({"action", "record_id", "changes"}, {"action", "record_id", "changes"}),
            "read": ({"action", "record_id"}, {"action", "record_id"}),
            "export": ({"action", "record_id"}, {"action", "record_id"}),
            "list": ({"action", "project", "domain", "limit"}, {"action"}),
            "search": ({"action", "query", "project", "domain", "limit"}, {"action", "query"}),
        }
        if not isinstance(action, str) or action not in schemas:
            raise ValueError("Choose create, read, list, search, revise or export.")
        _object(parameters, *schemas[action], "Action parameters")
        if action == "create":
            payload = _save(_fields(parameters["record"]))
        elif action == "revise":
            saved, _ = _load(parameters["record_id"])
            changes = _fields(parameters["changes"], partial=True)
            revised = {**saved["record"], **changes}
            if revised == saved["record"]:
                raise ValueError("Revision changes do not change any record field; no new file was written.")
            payload = _save(revised, parameters["record_id"])
        elif action in {"list", "search"}:
            payload = _find(parameters, search=action == "search")
        else:
            saved, path = _load(parameters["record_id"])
            payload = {"record_id": path.name, "path": relative_output(path), **saved}
            if action == "export":
                markdown = _markdown(path.name, saved)
                if len(markdown.encode("utf-8")) > MAX_RECORD_BYTES:
                    raise ValueError("The complete Markdown export exceeds 128 KiB; no partial export was written.")
                exported = save_artifact(_EXPORT_CATEGORY, saved["record"]["title"], ".md", markdown)
                checked = resolve_workspace_path(relative_output(exported), suffixes={".md"})
                if checked != exported or read_utf8_file(checked, MAX_RECORD_BYTES) != markdown:
                    raise ValueError("The new export could not be verified after writing.")
                payload = {"record_id": path.name, "path": relative_output(exported), "format": "markdown"}
        payload.update({"sources_independently_verified": False, "assessment_independently_verified": False,
                        "verification_note": VERIFICATION_NOTE})
        return done("hypothesis_board", operation=action) + "\n" + untrusted(
            "hypothesis_data", json.dumps(payload, ensure_ascii=False, allow_nan=False)
        )
    except (ValueError, TypeError, OSError, RuntimeError) as exc:
        return failed("hypothesis_board", str(exc)[:500])


TOOL["handler"] = run

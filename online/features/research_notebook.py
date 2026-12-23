"""A local, source-linked research notebook with append-only notes."""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
from datetime import datetime, timezone

from core.outcome import done, failed, untrusted
from core.undo import push_undo
from features._lab_common import output_directory, relative_output, save_artifact
from features._workspace import WORKSPACE_SETTINGS, integer_arg, read_utf8_file, resolve_workspace_path

TOOL = {
    "name": "research_notebook",
    "description": "Save, list, search, read or export local research notes with source URLs and tags. Notes are new files under the configured workspace's jarvis_outputs/notebook folder. Use to retain hypotheses, reading summaries and experiment decisions between JARVIS sessions. Existing notes are never overwritten. Source links are stored as supplied, not independently verified; avoid treating a saved note as new scientific evidence.",
    "brief": "Keep source-linked research notes and export them as Markdown.",
    "tier": "extra",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "enum": ["save", "list", "search", "read", "export"]},
        "title": {"type": "STRING"}, "body": {"type": "STRING"},
        "sources": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Up to20 HTTPS source URLs; stored, not fetched."},
        "tags": {"type": "ARRAY", "items": {"type": "STRING"}},
        "query": {"type": "STRING", "description": "All whitespace-separated query words must match the note."},
        "note_id": {"type": "STRING", "description": "Exact note_id returned by save/list/search; not an arbitrary path."},
        "limit": {"type": "INTEGER", "description": "1–20 results; default10."},
    }, "required": ["action"]},
}
FEATURE_SETTINGS = WORKSPACE_SETTINGS
_NOTE = re.compile(r"note-[0-9a-f]{32}\.json\Z")
MAX_NOTE_BYTES = 128 * 1024


def _note_fields(params):
    title, body = params.get("title"), params.get("body")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 160 or any(ord(c) < 32 for c in title):
        raise ValueError("Note title must contain 1–160 characters without control characters.")
    if not isinstance(body, str) or not 1 <= len(body.strip()) <= 20_000 or "\x00" in body:
        raise ValueError("Note body must contain 1–20000 text characters.")
    sources, tags = params.get("sources", []), params.get("tags", [])
    if not isinstance(sources, list) or len(sources) > 20:
        raise ValueError("Provide at most20 source URLs.")
    for url in sources:
        if not isinstance(url, str) or len(url) > 2000 or any(c.isspace() or ord(c) < 32 for c in url):
            raise ValueError("Each source must be an HTTPS URL of at most2000 characters.")
        try:
            parsed = urllib.parse.urlsplit(url)
            valid = parsed.scheme == "https" and parsed.hostname and parsed.username is None and parsed.password is None and parsed.port in (None, 443)
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("Source links must use HTTPS and cannot embed credentials.")
    if not isinstance(tags, list) or len(tags) > 10 or any(
        not isinstance(tag, str) or not 1 <= len(tag.strip()) <= 40 or any(ord(c) < 32 for c in tag)
        for tag in tags
    ):
        raise ValueError("Provide at most10 tags of 1–40 characters each.")
    return {"title": title.strip(), "body": body.strip(), "sources": list(dict.fromkeys(sources)),
            "tags": list(dict.fromkeys(tag.strip() for tag in tags))}


def _load(note_id):
    if not isinstance(note_id, str) or not _NOTE.fullmatch(note_id):
        raise ValueError("Use an exact note_id returned by save, list or search.")
    path = resolve_workspace_path(f"jarvis_outputs/notebook/{note_id}", suffixes={".json"})
    try:
        data = json.loads(read_utf8_file(path, MAX_NOTE_BYTES))
        if not isinstance(data, dict) or data.get("schema_version") != 1:
            raise ValueError
        fields = _note_fields(data)
        created = data.get("created_utc")
        if not isinstance(created, str) or len(created) > 40:
            raise ValueError
        datetime.fromisoformat(created)
    except (ValueError, TypeError, KeyError):
        raise ValueError("This notebook entry is malformed or exceeds the supported limits.") from None
    return {"note_id": note_id, "created_utc": created, **fields}, path


def _find(params, search=False):
    query = params.get("query", "")
    if not isinstance(query, str) or len(query) > 200 or (search and not query.strip()):
        raise ValueError("Search needs a query of 1–200 characters.")
    limit = integer_arg(params.get("limit"), "limit", 10, 1, 20)
    folder = output_directory("notebook")
    deadline = time.monotonic() + 3
    terms = query.casefold().split() if search else []
    matches = []
    inspected, skipped, complete = 0, 0, True
    for path in folder.iterdir():
        inspected += 1
        if inspected > 2000 or time.monotonic() > deadline:
            complete = False
            break
        if not _NOTE.fullmatch(path.name):
            continue
        try:
            note, _ = _load(path.name)
        except (ValueError, OSError):
            skipped += 1
            continue
        haystack = " ".join([note["title"], note["body"], *note["tags"], *note["sources"]]).casefold()
        if all(term in haystack for term in terms):
            matches.append({k: note[k] for k in ("note_id", "title", "created_utc", "tags")})
    matches.sort(key=lambda item: (item["created_utc"], item["note_id"]), reverse=True)
    return {"results": matches[:limit], "matched_in_scan": len(matches), "scan_complete": complete,
            "invalid_entries_skipped": skipped, "additional_matches_not_shown": max(0, len(matches) - limit)}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            raise ValueError("Provide a notebook action.")
        action = parameters.get("action")
        if action == "save":
            note = {"schema_version": 1, "created_utc": datetime.now(timezone.utc).isoformat(), **_note_fields(parameters)}
            content = json.dumps(note, ensure_ascii=False, indent=2) + "\n"
            if len(content.encode("utf-8")) > MAX_NOTE_BYTES:
                raise ValueError("Combined note and source links exceed the 128 KiB limit.")
            path = save_artifact("notebook", "note", ".json", content)
            relative = relative_output(path)
            fingerprint = hashlib.sha256(content.encode("utf-8")).hexdigest()

            def undo_note():
                checked = resolve_workspace_path(relative, suffixes={".json"})
                if checked != path:
                    raise ValueError("The configured workspace changed; the note was kept.")
                if checked.stat().st_size != len(content.encode("utf-8")):
                    raise ValueError("Note changed after creation; it was kept.")
                current = read_utf8_file(checked, MAX_NOTE_BYTES).encode("utf-8")
                if hashlib.sha256(current).hexdigest() != fingerprint:
                    raise ValueError("Note changed after creation; it was kept.")
                checked.unlink()
                return done("research_notebook_undo", removed=relative)

            push_undo("Save research note: " + note["title"], undo_note)
            payload = {"note_id": path.name, "path": relative, "title": note["title"], "sources_verified": False}
        elif action in {"list", "search"}:
            payload = _find(parameters, action == "search")
        elif action in {"read", "export"}:
            note, _ = _load(parameters.get("note_id"))
            payload = {**note, "sources_verified": False}
            if action == "export":
                # Notebook Markdown is data, never executed or inserted into HTML.
                markdown = f"# {note['title']}\n\nCreated (UTC): {note['created_utc']}\n\n{note['body']}\n\n## Sources\n\n"
                markdown += "\n".join("- " + url for url in note["sources"]) or "No sources supplied."
                markdown += "\n\nTags: " + ", ".join(note["tags"]) + "\n\nSource URLs were stored as supplied; they were not independently verified.\n"
                path = save_artifact("notebook_exports", note["title"], ".md", markdown)
                payload = {"note_id": note["note_id"], "path": relative_output(path)}
        else:
            raise ValueError("Choose save, list, search, read or export.")
        return done("research_notebook", operation=action) + "\n" + untrusted("notebook_data", json.dumps(payload, ensure_ascii=False))
    except (ValueError, TypeError, OSError, RuntimeError) as exc:
        return failed("research_notebook", str(exc)[:500])


TOOL["handler"] = run

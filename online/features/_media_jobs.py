"""Small durable journal for paid media requests; contains no API keys/prompts.

The exclusive initial write prevents submitting an identical request twice,
including after a restart. An interrupted submission without a provider ID is
deliberately ambiguous and is never retried automatically.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

from features._lab_common import output_directory
from features._workspace import read_utf8_file

_LOCK = threading.RLock()
_ID = re.compile(r"[0-9a-f]{32}\Z")
MAX_JOURNAL_BYTES = 16_384
MAX_JOURNAL_ENTRIES = 2000
_STATES = {"submitting", "in_progress", "file_processing", "completed", "failed", "unknown", "retrieval_error"}
_FIELDS = {"job_id", "state", "created_at", "updated_at", "kind", "model", "aspect_ratio",
           "duration_seconds", "resolution", "operation_id", "file_id", "output", "bytes", "sha256", "reason"}


def validate(value: dict) -> dict:
    """Treat persisted records as data, including their claimed output path."""
    if not isinstance(value, dict) or not isinstance(value.get("job_id"), str) or not _ID.fullmatch(value["job_id"]):
        raise ValueError("The media job journal has an invalid identity.")
    if set(value) - _FIELDS:
        raise ValueError("The media job journal contains unsupported fields.")
    kind, state = value.get("kind"), value.get("state")
    if not isinstance(kind, str) or kind not in {"image", "video"} or not isinstance(state, str) or state not in _STATES:
        raise ValueError("The media job journal has an invalid media kind or state.")
    if not isinstance(value.get("model"), str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", value["model"]):
        raise ValueError("The media job journal has an invalid model.")
    for name, pattern in (("operation_id", r"[A-Za-z0-9_-]{1,512}"), ("file_id", r"[A-Za-z0-9_-]{1,100}")):
        if name in value and (not isinstance(value[name], str) or not re.fullmatch(pattern, value[name])):
            raise ValueError("The media job journal has an invalid provider resource ID.")
    if state in {"in_progress", "file_processing", "completed", "retrieval_error"} and not value.get("operation_id"):
        raise ValueError("The media job journal is missing its provider interaction ID.")
    if state == "file_processing" and not value.get("file_id"):
        raise ValueError("The media job journal is missing its provider file ID.")
    if "reason" in value and (not isinstance(value["reason"], str) or len(value["reason"]) > 300):
        raise ValueError("The media job journal has an invalid diagnostic.")
    if state == "completed":
        suffix = "png" if kind == "image" else "mp4"
        output, size, digest = value.get("output"), value.get("bytes"), value.get("sha256")
        if not isinstance(output, str) or not re.fullmatch(r"jarvis_outputs/creative/[a-z0-9-]{1,100}\." + suffix, output):
            raise ValueError("Completed media must be in the creative output folder with its expected extension.")
        limit = (20 if kind == "image" else 64) * 1024 * 1024
        if isinstance(size, bool) or not isinstance(size, int) or not 0 < size <= limit:
            raise ValueError("The media job journal has an invalid output size.")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("The media job journal is missing a valid output checksum.")
    return value


def _path(job_id: str) -> Path:
    if not isinstance(job_id, str) or not _ID.fullmatch(job_id):
        raise ValueError("Use the 32-character job ID returned by creative_studio.")
    path = output_directory("media_jobs") / f"{job_id}.json"
    if path.is_symlink():
        raise ValueError("A media job journal cannot be a symlink.")
    return path


def load(job_id: str) -> dict | None:
    with _LOCK:
        path = _path(job_id)
        if not path.exists():
            return None
        try:
            value = json.loads(read_utf8_file(path, MAX_JOURNAL_BYTES))
        except (UnicodeError, json.JSONDecodeError):
            raise ValueError("The media job journal is damaged; it was not overwritten.") from None
        if not isinstance(value, dict) or value.get("job_id") != job_id:
            raise ValueError("The media job journal has an invalid identity.")
        return validate(value)


def reserve(job_id: str, metadata: dict) -> tuple[dict, bool]:
    """Create durable state BEFORE the one billable request; return (job,new)."""
    with _LOCK:
        path = _path(job_id)
        value = validate({**metadata, "job_id": job_id, "state": "submitting", "created_at": time.time()})
        payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
        if len(payload) > MAX_JOURNAL_BYTES:
            raise ValueError("Media job metadata exceeds its size limit.")
        flags = (os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
                 | getattr(os, "O_BINARY", 0))
        try:
            fd = os.open(path, flags, 0o600)
        except FileExistsError:
            old = load(job_id)
            if old is None:
                raise ValueError("The existing media job could not be read.")
            return old, False
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        return value, True


def update(job_id: str, **changes) -> dict:
    with _LOCK:
        value = load(job_id)
        if value is None:
            raise ValueError("Unknown media job; no request was made.")
        value.update(changes)
        value["updated_at"] = time.time()
        validate(value)
        payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
        if len(payload) > MAX_JOURNAL_BYTES:
            raise ValueError("Media job metadata exceeds its size limit.")
        path = _path(job_id)
        temp = path.parent / f"{job_id}-{uuid.uuid4().hex}.tmp"
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, path)
        finally:
            if temp.exists():
                temp.unlink()
        return value


def recent(limit: int = 20) -> list[dict]:
    folder = output_directory("media_jobs")
    paths = []
    with os.scandir(folder) as entries:
        for scanned, entry in enumerate(entries, start=1):
            if scanned > MAX_JOURNAL_ENTRIES:
                raise ValueError("The media journal folder has too many entries; archive older files before listing.")
            if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                continue
            path = Path(entry.path)
            if path.suffix == ".json" and _ID.fullmatch(path.stem):
                paths.append(path)
    paths.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [job for path in paths[:limit] if (job := load(path.stem)) is not None]

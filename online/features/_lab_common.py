"""Small shared helpers for the research/creator pack (not a discoverable tool).

Writes go to new files below the UI-selected workspace. HTTPS readers accept an
explicit host allowlist and bounded responses. These helpers are not a process
sandbox and cannot defeat a hostile process racing ancestor-directory changes.
"""
from __future__ import annotations

import json
import os
import re
import stat
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from features._workspace import get_workspace_root, resolve_workspace_path

MAX_ARTIFACT_BYTES = 256 * 1024 * 1024


def output_directory(category: str) -> Path:
    """Create/revalidate an owned output directory; never follow child links."""
    if not isinstance(category, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", category):
        raise ValueError("Invalid output category.")
    root = get_workspace_root()
    current = root
    for component in ("jarvis_outputs", category):
        current = current / component
        try:
            current.mkdir(mode=0o700)
        except FileExistsError:
            pass
        if current.is_symlink() or getattr(current, "is_junction", lambda: False)():
            raise ValueError("Output folders cannot be symlinks or directory junctions.")
        if not stat.S_ISDIR(current.lstat().st_mode):
            raise ValueError("An output folder path is occupied by a non-directory.")
        current.resolve(strict=True).relative_to(root)
    return resolve_workspace_path(current.relative_to(root).as_posix(), directory=True)


def relative_output(path: Path) -> str:
    return Path(path).relative_to(get_workspace_root()).as_posix()


def save_artifact(category: str, stem: str, suffix: str, data: bytes | str) -> Path:
    """Write an exclusive, uniquely named artifact and verify its stored size."""
    if not isinstance(suffix, str) or not re.fullmatch(r"\.[a-z0-9]{1,10}", suffix):
        raise ValueError("Invalid artifact extension.")
    if not isinstance(stem, str) or not isinstance(data, (str, bytes)):
        raise ValueError("Artifact name and contents have unsupported types.")
    payload = data.encode("utf-8") if isinstance(data, str) else data
    if len(payload) > MAX_ARTIFACT_BYTES:
        raise ValueError("Artifact exceeds the 256 MiB output limit.")
    safe_stem = re.sub(r"[^a-z0-9]+", "-", stem.casefold()).strip("-")[:60] or "artifact"
    folder = output_directory(category)
    target = folder / f"{safe_stem}-{uuid.uuid4().hex}{suffix}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(target, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
            if os.fstat(stream.fileno()).st_size != len(payload):
                raise OSError("Output size verification failed.")
    except BaseException:
        try:
            target.unlink()
        except OSError:
            pass
        raise
    return target


def _validate_url(url: str, allowed_hosts: set[str]) -> str:
    if not isinstance(url, str) or len(url) > 16_384 or any(ord(c) < 32 for c in url):
        raise ValueError("Invalid service URL.")
    parsed = urllib.parse.urlsplit(url)
    try:
        valid_port = parsed.port in (None, 443)
    except ValueError:
        valid_port = False
    if (parsed.scheme != "https" or parsed.hostname not in allowed_hosts
            or parsed.username is not None or parsed.password is not None
            or not valid_port or parsed.fragment):
        raise ValueError("Only the documented HTTPS service hosts are allowed.")
    return url


class _AllowedRedirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_hosts: set[str]):
        self.allowed_hosts = allowed_hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_url(newurl, self.allowed_hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_bytes(
    url: str, *, allowed_hosts: set[str], max_bytes: int = 2 * 1024 * 1024,
    timeout: float = 15, headers: dict | None = None,
) -> bytes:
    """Read one bounded HTTPS response without retrying a remote operation.

    Errors intentionally omit URLs and exception text: query strings or headers
    can contain API keys. A blocked/oversized response is never a partial success.
    """
    hosts = {str(host).lower() for host in allowed_hosts}
    _validate_url(url, hosts)
    if (isinstance(max_bytes, bool) or not isinstance(max_bytes, int)
            or not 1 <= max_bytes <= MAX_ARTIFACT_BYTES):
        raise ValueError("Invalid response size limit.")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 120:
        raise ValueError("Invalid request timeout.")
    request_headers = {"User-Agent": "Mark-LVI-Research-Pack/1.0", "Accept-Encoding": "identity"}
    request_headers.update(headers or {})
    request = urllib.request.Request(url, headers=request_headers, method="GET")
    opener = urllib.request.build_opener(_AllowedRedirects(hosts))
    deadline = time.monotonic() + timeout
    try:
        with opener.open(request, timeout=timeout) as response:
            _validate_url(response.geturl(), hosts)
            encoding = response.headers.get("Content-Encoding", "identity").lower()
            if encoding not in ("", "identity"):
                raise ValueError("Unexpected compressed service response.")
            declared_size = response.headers.get("Content-Length")
            if declared_size is not None:
                try:
                    parsed_size = int(declared_size)
                except (ValueError, TypeError, OverflowError):
                    raise ValueError("Invalid service response length.") from None
                if parsed_size < 0:
                    raise ValueError("Invalid service response length.")
                if parsed_size > max_bytes:
                    raise ValueError("Service response exceeds the size limit.")
            chunks = []
            size = 0
            while True:
                if time.monotonic() > deadline:
                    raise TimeoutError
                chunk = response.read(min(65_536, max_bytes + 1 - size))
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
                if size > max_bytes:
                    raise ValueError("Service response exceeds the size limit.")
            return b"".join(chunks)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code == 429:
            raise ValueError("Service rate limit reached (HTTP 429); wait before trying again.") from None
        raise ValueError(f"Service request failed (HTTP {code}); check service availability and configured access.") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ValueError("Service could not be reached before the timeout; check your connection and try later.") from None


def fetch_json(url: str, **kwargs):
    try:
        return json.loads(fetch_bytes(url, **kwargs).decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("Service returned an invalid UTF-8 JSON response.") from None

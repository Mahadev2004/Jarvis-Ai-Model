"""Source-only proposal storage and recoverable, supervised Mark updates.

This module never imports candidate code, invokes a process, or accesses a
network.  The review controller must stop Mark and obtain the owner's approval
before calling mutation methods.  These are workflow checks, not an OS security
boundary against other code running with the same Windows account.

Each changed file has a durable before/after image before the first live write.
Replacement of several files is not atomic; the journal supports recovery after
an interrupted process.  User edits that match neither image stop recovery.
"""
from __future__ import annotations

import ast
from contextlib import contextmanager
from datetime import datetime, timezone
import difflib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tempfile
import time
import uuid


VERSION = "1.0.0"
SCHEMA_VERSION = 1
MAX_FILES = 8
MAX_FILE_BYTES = 512 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024
MAX_RECORD_BYTES = 16 * 1024 * 1024
MAX_PROPOSALS = 64
MAX_STORE_BYTES = 256 * 1024 * 1024
_ID = re.compile(r"[0-9a-f]{32}\Z")
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_PY_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\.py\Z")
_AREAS = frozenset({"core", "actions", "providers", "plugins"})
_PROTECTED = frozenset({
    "plugins/self_upgrade.py", "plugins/_workspace.py",
    "core/confirm.py", "core/undo.py", "core/outcome.py",
    "core/plugin_loader.py", "core/action_loader.py",
})
_TERMINAL = frozenset({"kept", "rolled_back"})
_STATES = frozenset({"prepared", "applying", "applied_pending_review", "kept",
                     "rolling_back", "rolled_back", "recovery_required"})
_SOURCE_KEYS = frozenset({"path", "sha256", "content"})
_NO_EXPECTATION = object()
_PROPOSAL_KEYS = frozenset({"schema_version", "version", "repo", "id", "created_utc",
                          "goal", "model_note", "snapshots", "changes", "static_report", "digest"})


class UpgradeError(ValueError):
    """An upgrade could not be validated or completed safely."""


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _encode(value) -> bytes:
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise UpgradeError("The upgrade record is not bounded UTF-8 JSON data.") from None


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise UpgradeError("Duplicate JSON fields are not allowed.")
        result[key] = value
    return result


def _decode(raw: bytes):
    if len(raw) > MAX_RECORD_BYTES:
        raise UpgradeError("The upgrade record exceeds its size limit.")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise UpgradeError("The upgrade record is not valid, unique-key UTF-8 JSON.") from None


def _identifier(value: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise UpgradeError("Use the complete 32-character proposal ID returned by Mark.")
    return value


def _fingerprint(value: str) -> str:
    if not isinstance(value, str) or not _HASH.fullmatch(value):
        raise UpgradeError("The exact SHA-256 proposal fingerprint is required.")
    return value


def _link(info) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _check_chain(path: Path, *, missing_leaf: bool = False) -> None:
    """Reject ordinary symlinks, junctions/reparse points and non-directories."""
    for item in reversed(path.parents):
        try:
            info = item.lstat()
        except OSError:
            raise UpgradeError("An upgrade path has an inaccessible parent directory.") from None
        if _link(info) or not stat.S_ISDIR(info.st_mode):
            raise UpgradeError("Symlinks, junctions and non-directory parents are not supported.")
    try:
        info = path.lstat()
    except FileNotFoundError:
        if missing_leaf:
            return
        raise UpgradeError("A required upgrade path is missing.") from None
    except OSError:
        raise UpgradeError("An upgrade path is not accessible.") from None
    if _link(info):
        raise UpgradeError("Symlinks, junctions and reparse points are not supported.")


def _regular(path: Path, maximum: int, *, missing_ok: bool = False) -> bytes | None:
    _check_chain(path, missing_leaf=missing_ok)
    try:
        info = path.lstat()
    except FileNotFoundError:
        if missing_ok:
            return None
        raise UpgradeError("A required source or upgrade record is missing.") from None
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_nlink", 1) != 1:
        raise UpgradeError("Only ordinary, unlinked regular files are supported.")
    if info.st_size > maximum:
        raise UpgradeError("A source or upgrade record exceeds its size limit.")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if (not stat.S_ISREG(opened.st_mode) or getattr(opened, "st_nlink", 1) != 1
                    or (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino)):
                raise UpgradeError("A source or upgrade record changed while opening it.")
            raw = stream.read(maximum + 1)
    except OSError:
        raise UpgradeError("A source or upgrade record could not be read.") from None
    if len(raw) > maximum:
        raise UpgradeError("A source or upgrade record exceeds its size limit.")
    return raw


def _fsync_dir(path: Path) -> None:
    if os.name == "nt":
        return  # Windows does not expose portable directory fsync through os.open.
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic_bytes(path: Path, raw: bytes, *, mode: int = 0o600,
                  expected_before=_NO_EXPECTATION) -> None:
    _check_chain(path.parent)
    _check_chain(path, missing_leaf=True)
    if path.exists():
        _regular(path, MAX_RECORD_BYTES)
    fd, temporary = tempfile.mkstemp(prefix=".upgrade-write-", dir=path.parent)
    temp = Path(temporary)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp, mode)
        _check_chain(path, missing_leaf=True)
        if expected_before is not _NO_EXPECTATION:
            before = _regular(path, MAX_FILE_BYTES, missing_ok=True)
            if (None if before is None else _digest(before)) != expected_before:
                raise UpgradeError("A live source changed while preparing replacement; its new contents were preserved.")
        os.replace(temp, path)
        _fsync_dir(path.parent)
    finally:
        if temp.exists():
            temp.unlink()


def _write_json(path: Path, value) -> None:
    raw = _encode(value)
    if len(raw) > MAX_RECORD_BYTES:
        raise UpgradeError("The upgrade record exceeds its size limit.")
    _atomic_bytes(path, raw)


def _replace_source(path: Path, raw: bytes, *, mode: int, expected_before) -> None:
    # Timestamp-based .pyc files include integer mtime and source size.  A
    # same-size edit in the same second must not reuse the previous bytecode.
    previous_ns = path.stat().st_mtime_ns if path.exists() else time.time_ns()
    _atomic_bytes(path, raw, mode=mode, expected_before=expected_before)
    changed_ns = max(time.time_ns(), (previous_ns // 1_000_000_000 + 2) * 1_000_000_000)
    os.utime(path, ns=(changed_ns, changed_ns))
    _fsync_dir(path.parent)


def _unlink_source(path: Path, *, expected_before: str) -> None:
    raw = _regular(path, MAX_FILE_BYTES, missing_ok=True)
    if raw is None or _digest(raw) != expected_before:
        raise UpgradeError("A newly added source changed before removal; its new contents were preserved.")
    path.unlink()
    _fsync_dir(path.parent)


def _read_json(path: Path, *, missing_ok: bool = False):
    raw = _regular(path, MAX_RECORD_BYTES, missing_ok=missing_ok)
    return None if raw is None else _decode(raw)


def _text(value, *, empty: bool = True) -> bytes:
    if not isinstance(value, str) or "\x00" in value or (not empty and not value.strip()):
        raise UpgradeError("Source content must be complete UTF-8 text without NUL bytes.")
    try:
        raw = value.encode("utf-8")
    except UnicodeError:
        raise UpgradeError("Source content contains invalid Unicode.") from None
    if len(raw) > MAX_FILE_BYTES:
        raise UpgradeError("A source file exceeds the 512 KiB limit.")
    return raw


def _source_text(raw: bytes) -> str:
    try:
        text = raw.decode("utf-8")
    except UnicodeError:
        raise UpgradeError("Only UTF-8 Python source files are supported.") from None
    _text(text)
    return text


def _static_report(changes: list[dict]) -> dict:
    files = []
    for change in changes:
        raw = _text(change["content"])
        try:
            tree = ast.parse(raw, filename=change["path"], feature_version=(3, 11))
            compile(tree, change["path"], "exec", dont_inherit=True)
        except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
            line = getattr(exc, "lineno", None)
            where = f" at line {line}" if isinstance(line, int) else ""
            raise UpgradeError(f"Python 3.11 syntax validation failed for {change['path']}{where}.") from None
        files.append({"path": change["path"], "sha256": _digest(raw), "syntax": "passed"})
    return {
        "kind": "python_ast_only", "python_grammar": "3.11", "syntax_passed": True,
        "files": files, "candidate_code_executed": False, "runtime_tests_run": False,
        "plugin_imports_tested": False, "accounts_or_devices_tested": False,
        "scope": "Static Python syntax only. Runtime behavior and startup require separate owner review.",
    }


def default_state_dir(repo: Path) -> Path:
    return repo.parent / (repo.name + "-upgrades")


class UpgradeStore:
    """Bounded proposal store; construction and read methods perform no writes."""

    def __init__(self, repo: Path, state_dir: Path | None = None):
        self.repo = Path(repo).absolute()
        _check_chain(self.repo)
        if not self.repo.is_dir() or self.repo == Path(self.repo.anchor):
            raise UpgradeError("Select Mark's existing repository directory.")
        _regular(self.repo / "main.py", MAX_FILE_BYTES)
        self.repo = self.repo.resolve(strict=True)
        self.state_dir = Path(state_dir).absolute() if state_dir is not None else default_state_dir(self.repo)
        _check_chain(self.state_dir, missing_leaf=True)
        self.state_dir = self.state_dir.resolve(strict=False)
        if (self.state_dir == self.repo or self.state_dir.is_relative_to(self.repo)
                or self.repo.is_relative_to(self.state_dir)):
            raise UpgradeError("Upgrade state must be in a separate directory outside live Mark.")
        self._identity = os.path.normcase(str(self.repo))
        if self.state_dir.exists():
            self._check_store()

    def _check_store(self) -> None:
        _check_chain(self.state_dir)
        if not self.state_dir.is_dir():
            raise UpgradeError("The upgrade state path must be a directory.")
        marker = _read_json(self.state_dir / "store.json", missing_ok=True)
        if marker is None:
            if any(self.state_dir.iterdir()):
                raise UpgradeError("The upgrade directory already contains unrelated files.")
            return
        if marker != {"schema_version": SCHEMA_VERSION, "repo": self._identity}:
            raise UpgradeError("The upgrade directory belongs to another installation or version.")

    def _ensure_store(self) -> None:
        _check_chain(self.state_dir, missing_leaf=True)
        if not self.state_dir.exists():
            self.state_dir.mkdir(mode=0o700)
            _fsync_dir(self.state_dir.parent)
        self._check_store()
        if not (self.state_dir / "store.json").exists():
            _write_json(self.state_dir / "store.json", {"schema_version": SCHEMA_VERSION, "repo": self._identity})
        for name in ("proposals", "transactions"):
            path = self.state_dir / name
            _check_chain(path, missing_leaf=True)
            path.mkdir(mode=0o700, exist_ok=True)
            if not path.is_dir():
                raise UpgradeError("An upgrade storage directory is not a directory.")

    def initialize(self) -> None:
        """Explicitly create the store for the owner's interactive review window."""
        with self._lock():
            pass

    @contextmanager
    def _lock(self):
        self._ensure_store()
        path = self.state_dir / "operation.lock"
        _check_chain(path, missing_leaf=True)
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags, 0o600)
        locked = False
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or getattr(info, "st_nlink", 1) != 1:
                raise UpgradeError("The upgrade lock is not an ordinary file.")
            if info.st_size == 0:
                os.write(fd, b"0")
                os.fsync(fd)
            os.lseek(fd, 0, os.SEEK_SET)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
            except OSError:
                raise UpgradeError("Another upgrade operation is already running.") from None
            yield
        finally:
            if locked:
                os.lseek(fd, 0, os.SEEK_SET)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def _path(self, name: str, *, new: bool = False) -> Path:
        if not isinstance(name, str) or "\\" in name or len(name) > 160:
            raise UpgradeError("Use a supported repository-relative Python path with forward slashes.")
        parts = PurePosixPath(name).parts
        if not parts or "/".join(parts) != name or any(part in {".", ".."} for part in parts):
            raise UpgradeError("Source paths must stay inside Mark's supported source directories.")
        if len(parts) == 1:
            valid = name in {"main.py", "ui.py"} and not new
        else:
            valid = len(parts) == 2 and parts[0] in _AREAS and bool(_PY_NAME.fullmatch(parts[1]))
            if new:
                valid = valid and parts[0] == "plugins"
        stem = parts[-1].split(".", 1)[0].upper()
        reserved = stem in {"CON", "PRN", "AUX", "NUL"} or bool(re.fullmatch(r"(?:COM|LPT)[1-9]", stem))
        protected = name.casefold() in _PROTECTED or (len(parts) == 2 and parts[0] == "plugins"
                    and parts[1].casefold().startswith(("_mark_upgrade", "_self_upgrade")))
        if not valid or reserved or protected:
            raise UpgradeError("This path is protected or outside the source-only upgrade scope.")
        path = self.repo.joinpath(*parts)
        _check_chain(path, missing_leaf=True)
        # Enforce exact spelling and reject case aliases even on Linux test hosts.
        matches = [entry.name for entry in path.parent.iterdir() if entry.name.casefold() == path.name.casefold()]
        if len(matches) > 1 or (matches and matches[0] != path.name):
            raise UpgradeError("Source paths contain an ambiguous or differently cased filename.")
        return path

    def list_sources(self, limit: int = 200) -> list[str]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise UpgradeError("Source list limit must be between 1 and 500.")
        candidates = ["main.py", "ui.py"]
        for area in sorted(_AREAS):
            folder = self.repo / area
            if folder.exists():
                _check_chain(folder)
                for entry in sorted(folder.iterdir(), key=lambda item: item.name.casefold()):
                    if entry.suffix.casefold() == ".py":
                        candidates.append(f"{area}/{entry.name}")
                    if len(candidates) > 2000:
                        raise UpgradeError("The source inventory is too large; select files explicitly.")
        result = []
        for name in sorted(candidates):
            try:
                path = self._path(name)
                if _regular(path, MAX_FILE_BYTES, missing_ok=True) is not None:
                    result.append(name)
            except UpgradeError:
                continue
            if len(result) == limit:
                break
        return result

    def snapshot(self, files: list[str], new_files: list[str] | None = None) -> list[dict]:
        if new_files is None:
            new_files = []
        if (not isinstance(files, list) or not isinstance(new_files, list)
                or not 1 <= len(files) + len(new_files) <= MAX_FILES):
            raise UpgradeError("Select between 1 and 8 source files in total.")
        result, seen, total = [], set(), 0
        for name, new in [(x, False) for x in files] + [(x, True) for x in new_files]:
            path = self._path(name, new=new)
            if name.casefold() in seen:
                raise UpgradeError("Duplicate or case-colliding source paths are not allowed.")
            seen.add(name.casefold())
            raw = _regular(path, MAX_FILE_BYTES, missing_ok=new)
            if new and raw is not None:
                raise UpgradeError("A requested new plugin file already exists.")
            total += len(raw or b"")
            if total > MAX_TOTAL_BYTES:
                raise UpgradeError("Selected source files exceed the 2 MiB limit.")
            result.append({"path": name, "sha256": None if raw is None else _digest(raw),
                           "content": "" if raw is None else _source_text(raw)})
        return sorted(result, key=lambda item: item["path"])

    def _validate_snapshots(self, snapshots) -> list[dict]:
        if not isinstance(snapshots, list) or not 1 <= len(snapshots) <= MAX_FILES:
            raise UpgradeError("The proposal requires 1–8 source snapshots.")
        seen, total = set(), 0
        for item in snapshots:
            if not isinstance(item, dict) or set(item) != _SOURCE_KEYS:
                raise UpgradeError("A source snapshot has invalid fields.")
            name, before, content = item["path"], item["sha256"], item["content"]
            self._path(name, new=before is None)
            if name.casefold() in seen:
                raise UpgradeError("Duplicate or case-colliding source paths are not allowed.")
            seen.add(name.casefold())
            raw = _text(content)
            if before is None:
                if raw:
                    raise UpgradeError("A new source snapshot must have no existing content.")
            elif _fingerprint(before) != _digest(raw):
                raise UpgradeError("A source snapshot fingerprint does not match its content.")
            total += len(raw)
        if total > MAX_TOTAL_BYTES:
            raise UpgradeError("Selected source snapshots exceed the 2 MiB limit.")
        return sorted(snapshots, key=lambda item: item["path"])

    def _fresh(self, snapshots: list[dict]) -> None:
        for item in snapshots:
            path = self._path(item["path"], new=item["sha256"] is None)
            raw = _regular(path, MAX_FILE_BYTES, missing_ok=True)
            if (None if raw is None else _digest(raw)) != item["sha256"]:
                raise UpgradeError(f"Live source changed: {item['path']}. Prepare and review a fresh proposal.")

    def _storage_budget(self, extra: int) -> None:
        used, count = 0, 0
        for folder, directories, files in os.walk(self.state_dir, followlinks=False):
            base = Path(folder)
            _check_chain(base)
            for name in directories:
                _check_chain(base / name)
            for name in files:
                path = base / name
                _check_chain(path)
                info = path.stat()
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise UpgradeError("Upgrade storage contains a non-regular or linked file.")
                used += info.st_size
                count += 1
                if count > 3000 or used + extra > MAX_STORE_BYTES:
                    raise UpgradeError("Upgrade storage reached its 256 MiB budget; archive old records manually.")
        if shutil.disk_usage(self.state_dir).free < extra + 16 * 1024 * 1024:
            raise UpgradeError("Not enough free storage to prepare an upgrade and its recovery files.")

    def create_proposal(self, goal: str, snapshots: list[dict], changes: list[dict], model_note: str = "") -> dict:
        if not isinstance(goal, str) or not 1 <= len(goal.strip()) <= 4000:
            raise UpgradeError("Describe an upgrade goal in 1–4,000 characters.")
        if not isinstance(model_note, str) or len(model_note) > 12000:
            raise UpgradeError("The model note exceeds its supported size.")
        snapshots = self._validate_snapshots(snapshots)
        selected = {item["path"]: item for item in snapshots}
        if not isinstance(changes, list) or not 1 <= len(changes) <= MAX_FILES:
            raise UpgradeError("A proposal must change between 1 and 8 selected source files.")
        clean, seen, total = [], set(), 0
        for item in changes:
            if not isinstance(item, dict) or set(item) != {"path", "content"}:
                raise UpgradeError("Each proposed change must contain exactly path and content.")
            name = item["path"]
            if not isinstance(name, str) or name not in selected or name.casefold() in seen:
                raise UpgradeError("A proposal changed an unselected or duplicate source path.")
            seen.add(name.casefold())
            raw = _text(item["content"])
            total += len(raw)
            if total > MAX_TOTAL_BYTES:
                raise UpgradeError("Proposed source content exceeds the 2 MiB limit.")
            if selected[name]["sha256"] == _digest(raw):
                continue
            clean.append({"path": name, "content": item["content"], "sha256": _digest(raw)})
        if not clean:
            raise UpgradeError("The proposal contains no source changes.")
        clean.sort(key=lambda item: item["path"])
        report = _static_report(clean)
        proposal = {"schema_version": SCHEMA_VERSION, "version": VERSION, "repo": self._identity,
                    "id": uuid.uuid4().hex, "created_utc": _stamp(), "goal": goal.strip(),
                    "model_note": model_note, "snapshots": snapshots, "changes": clean,
                    "static_report": report}
        proposal["digest"] = _digest(_encode(proposal))
        with self._lock():
            self._fresh(snapshots)
            directory = self.state_dir / "proposals"
            if len([entry for entry in directory.iterdir() if _ID.fullmatch(entry.name)]) >= MAX_PROPOSALS:
                raise UpgradeError("The proposal limit is reached; archive old records manually.")
            self._storage_budget(len(_encode(proposal)) + 4096)
            target = directory / proposal["id"]
            temporary = Path(tempfile.mkdtemp(prefix=".prepare-", dir=directory))
            try:
                _write_json(temporary / "proposal.json", proposal)
                os.replace(temporary, target)
                _fsync_dir(directory)
            finally:
                # A failed preparation has no live-code effect or durable history.
                if temporary.exists():
                    shutil.rmtree(temporary)
        return self.summary(proposal["id"])

    def _proposal_dir(self, identifier: str) -> Path:
        _identifier(identifier)
        return self.state_dir / "proposals" / identifier

    def get_proposal(self, identifier: str) -> dict:
        directory = self._proposal_dir(identifier)
        proposal = _read_json(directory / "proposal.json")
        if (not isinstance(proposal, dict) or set(proposal) != _PROPOSAL_KEYS
                or proposal["schema_version"] != SCHEMA_VERSION or proposal["version"] != VERSION
                or proposal["repo"] != self._identity or proposal["id"] != identifier):
            raise UpgradeError("The saved proposal does not match this installation or format.")
        fingerprint = _fingerprint(proposal["digest"])
        if _digest(_encode({key: value for key, value in proposal.items() if key != "digest"})) != fingerprint:
            raise UpgradeError("The saved proposal was modified after preparation.")
        snapshots = self._validate_snapshots(proposal["snapshots"])
        selected = {item["path"]: item for item in snapshots}
        changes = proposal["changes"]
        if not isinstance(changes, list) or not 1 <= len(changes) <= MAX_FILES:
            raise UpgradeError("The proposal has an invalid change list.")
        seen, total = set(), 0
        for item in changes:
            if not isinstance(item, dict) or set(item) != _SOURCE_KEYS:
                raise UpgradeError("The proposal has an invalid change record.")
            name = item["path"]
            if not isinstance(name, str) or name not in selected or name.casefold() in seen:
                raise UpgradeError("The proposal changes an unselected or duplicate file.")
            seen.add(name.casefold())
            raw = _text(item["content"])
            total += len(raw)
            if _fingerprint(item["sha256"]) != _digest(raw):
                raise UpgradeError("A proposed source fingerprint does not match its content.")
        if total > MAX_TOTAL_BYTES or proposal["static_report"] != _static_report(changes):
            raise UpgradeError("The saved proposal's static report or source size is invalid.")
        proposal["status"] = self._proposal_status(identifier, fingerprint)
        return proposal

    def _proposal_status(self, identifier: str, fingerprint: str) -> str:
        journal = self.state_dir / "transactions" / identifier / "journal.json"
        if journal.exists():
            return self._journal(identifier, fingerprint)["state"]
        status = _read_json(self._proposal_dir(identifier) / "status.json", missing_ok=True)
        if status is None:
            return "prepared"
        if status != {"id": identifier, "digest": fingerprint, "state": "discarded"}:
            raise UpgradeError("The proposal status record is invalid.")
        return "discarded"

    def summary(self, identifier: str) -> dict:
        proposal = self.get_proposal(identifier)
        return {key: proposal[key] for key in ("id", "digest", "status", "goal", "created_utc", "static_report")} | {
            "changed_files": [item["path"] for item in proposal["changes"]],
            "changed_bytes": sum(len(_text(item["content"])) for item in proposal["changes"]),
            "review_required": proposal["status"] == "prepared",
            "source_only": True,
        }

    def list_proposals(self, limit: int = 20) -> list[dict]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_PROPOSALS:
            raise UpgradeError("Proposal list limit must be between 1 and 64.")
        folder = self.state_dir / "proposals"
        if not folder.exists():
            return []
        _check_chain(folder)
        identifiers = []
        for path in folder.iterdir():
            _check_chain(path)
            if path.name.startswith(".prepare-") and path.is_dir():
                continue  # Interrupted pre-publication staging, never a candidate.
            if not _ID.fullmatch(path.name) or not path.is_dir():
                raise UpgradeError("The proposal store contains an unexpected entry.")
            identifiers.append(path.name)
            if len(identifiers) > MAX_PROPOSALS:
                raise UpgradeError("The proposal store exceeds its supported record count.")
        records = [self.summary(identifier) for identifier in identifiers]
        return sorted(records, key=lambda item: (item["created_utc"], item["id"]), reverse=True)[:limit]

    def validate(self, identifier: str) -> dict:
        proposal = self.get_proposal(identifier)
        fresh = True
        try:
            self._fresh(proposal["snapshots"])
        except UpgradeError:
            fresh = False
        return {"id": identifier, "digest": proposal["digest"], "status": proposal["status"],
                "static_report": proposal["static_report"], "baseline_matches": fresh,
                "ready_for_owner_review": fresh and proposal["status"] == "prepared"}

    def diff(self, identifier: str) -> str:
        proposal = self.get_proposal(identifier)
        old = {item["path"]: item for item in proposal["snapshots"]}
        chunks = []
        for change in proposal["changes"]:
            previous = old[change["path"]]
            def lf_lines(text):
                parts = text.split("\n")
                return [part + "\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])
            lines = difflib.unified_diff(lf_lines(previous["content"]), lf_lines(change["content"]),
                      fromfile="/dev/null" if previous["sha256"] is None else "a/" + change["path"],
                      tofile="b/" + change["path"], lineterm="\n")
            for line in lines:
                chunks.append(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
        return "".join(chunks)

    def discard(self, identifier: str) -> dict:
        with self._lock():
            proposal = self.get_proposal(identifier)
            if proposal["status"] != "prepared":
                raise UpgradeError("Only an unapplied proposal can be discarded.")
            if (self.state_dir / "transactions" / identifier).exists():
                raise UpgradeError("An update attempt exists; use recovery instead of discarding it.")
            _write_json(self._proposal_dir(identifier) / "status.json",
                        {"id": identifier, "digest": proposal["digest"], "state": "discarded"})
        return self.summary(identifier)

    def _journal(self, identifier: str, fingerprint: str | None = None) -> dict:
        path = self.state_dir / "transactions" / _identifier(identifier) / "journal.json"
        record = _read_json(path)
        required = {"schema_version", "id", "digest", "repo", "state", "plan", "plan_digest",
                    "created_utc", "updated_utc", "completed", "previous_id"}
        if (not isinstance(record, dict) or set(record) != required or record["schema_version"] != SCHEMA_VERSION
                or record["id"] != identifier or record["repo"] != self._identity or record["state"] not in _STATES
                or not isinstance(record["completed"], int) or isinstance(record["completed"], bool)):
            raise UpgradeError("The recovery journal has invalid fields.")
        _fingerprint(record["digest"])
        if fingerprint is not None and record["digest"] != _fingerprint(fingerprint):
            raise UpgradeError("The recovery journal belongs to a different proposal fingerprint.")
        if _fingerprint(record["plan_digest"]) != _digest(_encode(record["plan"])):
            raise UpgradeError("The recovery plan was modified.")
        plan = record["plan"]
        if not isinstance(plan, list) or not 1 <= len(plan) <= MAX_FILES or not 0 <= record["completed"] <= len(plan):
            raise UpgradeError("The recovery plan has an invalid file count.")
        seen = set()
        for index, item in enumerate(plan):
            if not isinstance(item, dict) or set(item) != {"path", "before_sha256", "after_sha256", "mode", "index"}:
                raise UpgradeError("The recovery plan has an invalid file entry.")
            self._path(item["path"], new=item["before_sha256"] is None)
            if item["path"].casefold() in seen or item["index"] != index:
                raise UpgradeError("The recovery plan has duplicate or reordered entries.")
            seen.add(item["path"].casefold())
            if item["before_sha256"] is not None:
                _fingerprint(item["before_sha256"])
            _fingerprint(item["after_sha256"])
            if isinstance(item["mode"], bool) or not isinstance(item["mode"], int) or not 0 <= item["mode"] <= 0o777:
                raise UpgradeError("The recovery plan has an invalid source file mode.")
        return record

    @staticmethod
    def _receipt(journal: dict) -> dict:
        return {key: journal[key] for key in ("id", "digest", "repo", "state", "created_utc", "updated_utc", "previous_id")} | {
            "files": [{key: item[key] for key in ("path", "before_sha256", "after_sha256")} for item in journal["plan"]],
            "completed": journal["completed"], "runtime_tests_run": False,
            "startup_owner_confirmed": journal["state"] == "kept",
        }

    def current_transaction(self) -> dict | None:
        if not self.state_dir.exists():
            return None
        pointer = _read_json(self.state_dir / "current.json", missing_ok=True)
        if pointer is None:
            return None
        if not isinstance(pointer, dict) or set(pointer) != {"id", "digest"}:
            raise UpgradeError("The current update pointer is invalid.")
        return self._receipt(self._journal(_identifier(pointer["id"]), _fingerprint(pointer["digest"])))

    def _save_journal(self, journal: dict) -> None:
        journal["updated_utc"] = _stamp()
        _write_json(self.state_dir / "transactions" / journal["id"] / "journal.json", journal)

    def _image(self, journal: dict, item: dict, kind: str) -> bytes | None:
        expected = item["before_sha256"] if kind == "before" else item["after_sha256"]
        if expected is None:
            return None
        path = self.state_dir / "transactions" / journal["id"] / f"{item['index']:03d}.{kind}"
        raw = _regular(path, MAX_FILE_BYTES)
        if _digest(raw) != expected:
            raise UpgradeError("A recovery source image was changed or corrupted.")
        return raw

    def _current_hash(self, item: dict) -> str | None:
        raw = _regular(self._path(item["path"], new=item["before_sha256"] is None), MAX_FILE_BYTES, missing_ok=True)
        return None if raw is None else _digest(raw)

    def apply(self, identifier: str, expected_digest: str) -> dict:
        """Apply only after the review controller checks owner approval and exit.

        No process check lives here: this function is not a model-callable tool.
        A repeated call after an attempt starts is rejected, not retried.
        """
        with self._lock():
            proposal = self.get_proposal(identifier)
            if proposal["digest"] != _fingerprint(expected_digest):
                raise UpgradeError("The candidate changed after the owner opened its review.")
            if proposal["status"] != "prepared":
                raise UpgradeError("This proposal was already applied, discarded, or requires recovery.")
            current = self.current_transaction()
            if current and current["state"] not in _TERMINAL:
                raise UpgradeError("Another update is unresolved. Keep or restore it first.")
            self._fresh(proposal["snapshots"])
            originals = {item["path"]: item for item in proposal["snapshots"]}
            folder = self.state_dir / "transactions" / identifier
            if folder.exists():
                # Before current.json was written, no live write was possible.
                # Reuse that complete pre-apply journal only on a fresh explicit call.
                journal = self._journal(identifier, expected_digest)
                if journal["state"] != "prepared" or (current and current["id"] == identifier):
                    raise UpgradeError("An earlier update attempt must be recovered before retrying.")
                expected_plan = [{"path": change["path"], "before_sha256": originals[change["path"]]["sha256"],
                                  "after_sha256": change["sha256"], "index": index}
                                 for index, change in enumerate(proposal["changes"])]
                actual_plan = [{key: item[key] for key in ("path", "before_sha256", "after_sha256", "index")}
                               for item in journal["plan"]]
                if actual_plan != expected_plan or journal["previous_id"] != (current["id"] if current else None):
                    raise UpgradeError("The prepared recovery plan no longer matches this approved proposal and baseline.")
                for item in journal["plan"]:
                    self._image(journal, item, "before")
                    self._image(journal, item, "after")
            else:
                total = sum(len(_text(item["content"])) for item in proposal["changes"])
                total += sum(len(_text(originals[item["path"]]["content"])) for item in proposal["changes"])
                self._storage_budget(total + 32768)
                temporary = Path(tempfile.mkdtemp(prefix=".prepare-", dir=folder.parent))
                try:
                    plan = []
                    for index, change in enumerate(proposal["changes"]):
                        before = originals[change["path"]]
                        path = self._path(change["path"], new=before["sha256"] is None)
                        mode = stat.S_IMODE(path.stat().st_mode) & 0o777 if before["sha256"] is not None else 0o644
                        item = {"path": change["path"], "before_sha256": before["sha256"],
                                "after_sha256": change["sha256"], "mode": mode, "index": index}
                        if before["sha256"] is not None:
                            _atomic_bytes(temporary / f"{index:03d}.before", _text(before["content"]))
                        _atomic_bytes(temporary / f"{index:03d}.after", _text(change["content"]))
                        plan.append(item)
                    journal = {"schema_version": SCHEMA_VERSION, "id": identifier, "digest": expected_digest,
                               "repo": self._identity, "state": "prepared", "plan": plan,
                               "plan_digest": _digest(_encode(plan)), "created_utc": _stamp(), "updated_utc": _stamp(),
                               "completed": 0, "previous_id": current["id"] if current else None}
                    _write_json(temporary / "journal.json", journal)
                    os.replace(temporary, folder)
                    _fsync_dir(folder.parent)
                finally:
                    if temporary.exists():
                        shutil.rmtree(temporary)
            _write_json(self.state_dir / "current.json", {"id": identifier, "digest": expected_digest})
            journal["state"] = "applying"
            self._save_journal(journal)
            try:
                # Recheck all selected context, not only files being replaced.
                self._fresh(proposal["snapshots"])
                for item in journal["plan"]:
                    if self._current_hash(item) != item["before_sha256"]:
                        raise UpgradeError("Live code changed during the update; recovery is required.")
                    path = self._path(item["path"], new=item["before_sha256"] is None)
                    _replace_source(path, self._image(journal, item, "after"), mode=item["mode"],
                                    expected_before=item["before_sha256"])
                    journal["completed"] += 1
                    self._save_journal(journal)
                journal["state"] = "applied_pending_review"
                self._save_journal(journal)
            except (OSError, UpgradeError):
                journal["state"] = "recovery_required"
                try:
                    self._save_journal(journal)
                except (OSError, UpgradeError):
                    pass  # The previous durable state still contains all originals.
                raise UpgradeError("The update did not complete. Close Mark and use recovery; no automatic retry was made.") from None
            return self._receipt(journal)

    def _matching_current(self, identifier: str, expected_digest: str) -> dict:
        current = self.current_transaction()
        if current is None or current["id"] != _identifier(identifier) or current["digest"] != _fingerprint(expected_digest):
            raise UpgradeError("Only the current update with its exact fingerprint can be kept or restored.")
        return self._journal(identifier, expected_digest)

    def confirm_working(self, identifier: str, expected_digest: str) -> dict:
        with self._lock():
            journal = self._matching_current(identifier, expected_digest)
            if journal["state"] != "applied_pending_review":
                raise UpgradeError("This update is not awaiting its startup review.")
            for item in journal["plan"]:
                if self._current_hash(item) != item["after_sha256"]:
                    raise UpgradeError("Updated source changed before startup review; the update was not marked working.")
            journal["state"] = "kept"
            self._save_journal(journal)
            return self._receipt(journal)

    def _rollback_locked(self, journal: dict) -> dict:
        if journal["state"] == "rolled_back":
            raise UpgradeError("This update has already been restored.")
        # Preflight every source and every image before restoring any file.
        for item in journal["plan"]:
            self._image(journal, item, "before")
            self._image(journal, item, "after")
            if self._current_hash(item) not in {item["before_sha256"], item["after_sha256"]}:
                raise UpgradeError(f"Source has separate edits: {item['path']}. Recovery stopped without overwriting those edits.")
        journal["state"] = "rolling_back"
        self._save_journal(journal)
        try:
            for item in reversed(journal["plan"]):
                current = self._current_hash(item)
                if current not in {item["before_sha256"], item["after_sha256"]}:
                    raise UpgradeError("Source changed during recovery; the independent edit was preserved.")
                if current == item["after_sha256"]:
                    path = self._path(item["path"], new=item["before_sha256"] is None)
                    if item["before_sha256"] is None:
                        _unlink_source(path, expected_before=item["after_sha256"])
                    else:
                        _replace_source(path, self._image(journal, item, "before"), mode=item["mode"],
                                        expected_before=item["after_sha256"])
            journal["state"] = "rolled_back"
            journal["completed"] = 0
            self._save_journal(journal)
        except (OSError, UpgradeError):
            journal["state"] = "recovery_required"
            try:
                self._save_journal(journal)
            except (OSError, UpgradeError):
                pass
            raise UpgradeError("Recovery was interrupted. Originals remain saved; resolve the filesystem issue and run recovery again.") from None
        return self._receipt(journal)

    def rollback(self, identifier: str, expected_digest: str) -> dict:
        with self._lock():
            return self._rollback_locked(self._matching_current(identifier, expected_digest))

    def recover(self) -> dict:
        """Restore an unresolved transaction after the controller checks Mark exit."""
        with self._lock():
            current = self.current_transaction()
            if current is None or current["state"] in _TERMINAL:
                return {"state": "nothing_to_recover", "runtime_tests_run": False}
            return self._rollback_locked(self._journal(current["id"], current["digest"]))

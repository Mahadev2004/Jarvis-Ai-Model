"""Bounded Windows Package Manager operations and local installation receipts.

No process, network request or filesystem write occurs on import. This helper
does not implement a general shell. WinGet and the user's OS remain trusted.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import uuid

from features._workspace import get_workspace_root

REPO = Path(__file__).resolve().parents[1]
SOURCE = {"Name": "winget", "Arg": "https://cdn.winget.microsoft.com/cache",
          "Identifier": "Microsoft.Winget.Source_8wekyb3d8bbwe",
          "Type": "Microsoft.PreIndexed.Package"}
MAX_OUTPUT = 256 * 1024
MAX_RECORD = 128 * 1024
MAX_EXPORT = 4 * 1024 * 1024
READ_TIMEOUT = 45
INSTALL_TIMEOUT = 1800
PLAN_TTL = 3600
NO_MATCH = 0x8A150014
SOURCE_AGREEMENTS = 0x8A150046
PACKAGE_AGREEMENTS = 0x8A150041
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,95}\Z")
_VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+()-]{0,63}\Z")
_JOB = re.compile(r"software-[0-9a-f]{32}\Z")
_ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
_LOCK = threading.Lock()


class SoftwareError(ValueError):
    pass


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise SoftwareError("Duplicate JSON fields are unsupported.")
        result[key] = value
    return result


def decode(raw):
    try:
        return json.loads(raw, object_pairs_hook=pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise SoftwareError("Invalid or unsupported JSON data.") from None


def clean(text):
    text = _ANSI.sub("", text).replace("\r", "\n")
    lines = []
    for line in text.splitlines():
        # Drop common ASCII progress spinners; never interpret localized labels.
        line = "".join(c for c in line if c == "\t" or ord(c) >= 32).strip()
        if line and line not in {"-", "\\", "|", "/"}:
            lines.append(line)
    return "\n".join(lines)


def package_id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise SoftwareError("Use an exact WinGet package identifier, not a URL or command.")
    return value


def version(value):
    if (not isinstance(value, str) or not _VERSION.fullmatch(value)
            or value.casefold() in {"latest", "unknown"}):
        raise SoftwareError("Supply the exact numeric/named version shown by WinGet; 'latest' is not a pinned version.")
    return value


def query(value):
    if (not isinstance(value, str) or not 1 <= len(value.strip()) <= 100
            or value.lstrip().startswith("-")
            or any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in value)):
        raise SoftwareError("Supply 1–100 ordinary search characters, not command switches.")
    return value.strip()


def architecture():
    value = platform.machine().casefold()
    known = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64", "x86": "x86", "i386": "x86", "i686": "x86"}
    if value not in known:
        raise SoftwareError("This computer's Windows architecture could not be identified.")
    return known[value]


def resolve_winget():
    if os.name != "nt":
        raise SoftwareError("Software installation is supported on Windows only.")
    excluded = [REPO.resolve(), Path.cwd().resolve()]
    try:
        excluded.append(get_workspace_root())
    except (ValueError, OSError, RuntimeError):
        pass
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        folder = Path(entry.strip('"'))
        if not entry or not folder.is_absolute():
            continue
        try:
            candidate = folder / "winget.exe"
            if any(candidate == root or candidate.is_relative_to(root)
                   for root in excluded if root != Path(root.anchor)):
                continue
            if not candidate.is_file():
                continue
            resolved = candidate.resolve()
            if any(resolved == root or resolved.is_relative_to(root)
                   for root in excluded if root != Path(root.anchor)):
                continue
            if resolved.suffix.casefold() != ".exe":
                continue
            return candidate.absolute()
        except (OSError, ValueError, RuntimeError):
            continue
    raise SoftwareError("winget.exe was not found on an external absolute PATH. Install/update Microsoft's App Installer, then restart Mark.")


@dataclass
class CommandResult:
    returncode: int
    stdout: str
    stderr: str = ""
    timed_out: bool = False
    truncated: bool = False


def execute(executable, arguments, *, timeout=READ_TIMEOUT):
    """Drain both pipes with fixed memory limits; never execute shell text."""
    with tempfile.TemporaryDirectory(prefix="mark-software-command-") as cwd:
        try:
            child = subprocess.Popen([str(executable), *arguments], cwd=cwd,
                                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, shell=False)
        except OSError:
            raise SoftwareError("Windows could not start WinGet. No installation result was inferred.") from None
        output, errors = bytearray(), bytearray()
        cut = threading.Event()

        def drain(stream, target):
            try:
                while True:
                    chunk = stream.read(4096)
                    if not chunk:
                        return
                    room = MAX_OUTPUT - len(target)
                    target.extend(chunk[:max(0, room)])
                    if len(chunk) > room:
                        cut.set()  # Keep draining, including during an installation.
            except (OSError, ValueError):
                cut.set()

        readers = [threading.Thread(target=drain, args=(child.stdout, output), daemon=True),
                   threading.Thread(target=drain, args=(child.stderr, errors), daemon=True)]
        for reader in readers:
            reader.start()
        timed_out = False
        try:
            child.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            child.kill()  # Only this process; installer descendants can remain.
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
        finally:
            for reader in readers:
                reader.join(timeout=1)
            for reader, stream in zip(readers, (child.stdout, child.stderr)):
                if reader.is_alive():
                    cut.set()
                else:
                    stream.close()
        return CommandResult(int(child.returncode or 0),
                             output.decode("utf-8-sig", errors="replace"),
                             errors.decode("utf-8-sig", errors="replace"),
                             timed_out, cut.is_set())


def checked(result):
    if result.timed_out:
        raise SoftwareError("WinGet's read operation timed out. No installation was requested.")
    if result.truncated:
        raise SoftwareError("WinGet returned incomplete/oversized output. Narrow the query; no installation was requested.")
    code = result.returncode & 0xffffffff
    if code:
        if code == SOURCE_AGREEMENTS:
            raise SoftwareError("WinGet source terms need your review. In PowerShell run 'winget search --query Shotcut --source winget', review the displayed source terms, then retry in Mark.")
        if code == NO_MATCH:
            raise SoftwareError("No exact package/version matched the request in the selected WinGet source.")
        if code == 0x8A150010:
            raise SoftwareError("This exact version has no installer applicable to the selected architecture/scope.")
        raise SoftwareError(f"WinGet could not complete the read (0x{code:08X}). Check WinGet/network access; no installation was requested.")
    return clean(result.stdout)


def source_identity(executable):
    value = decode(checked(execute(executable, ["source", "export", "--name", "winget", "--disable-interactivity"])))
    if not isinstance(value, dict) or any(value.get(k) != v for k, v in SOURCE.items()):
        raise SoftwareError("The source named winget does not match Microsoft's documented community source. No install is allowed.")
    return dict(SOURCE)


def connection():
    executable = resolve_winget()
    identity = source_identity(executable)
    return executable, identity


def selection_args(identifier, selected_version=None, *, scope="default", arch=None):
    package_id(identifier)
    if scope not in {"default", "user", "machine"}:
        raise SoftwareError("scope must be default, user or machine.")
    result = ["--id", identifier, "--exact", "--source", "winget"]
    if selected_version is not None:
        result += ["--version", version(selected_version)]
    if scope != "default":
        result += ["--scope", scope]
    if arch is not None:
        if arch not in {"x64", "x86", "arm64"}:
            raise SoftwareError("Unsupported Windows architecture.")
        result += ["--architecture", arch]
    return result


def show(executable, identifier, selected_version=None, *, scope="default", arch=None):
    text = checked(execute(executable, ["show", *selection_args(identifier, selected_version, scope=scope, arch=arch), "--disable-interactivity"]))
    if not text or len(text) > 24_000 or "\ufffd" in text:
        raise SoftwareError("Package metadata was empty, oversized or undecodable; no install plan was prepared.")
    return text


def inventory(executable, identifier):
    package_id(identifier)
    with tempfile.TemporaryDirectory(prefix="mark-software-inventory-") as folder:
        target = Path(folder) / "inventory.json"
        result = execute(executable, ["export", "--output", str(target), "--source", "winget",
                                      "--include-versions", "--disable-interactivity"], timeout=90)
        if (result.returncode & 0xffffffff == NO_MATCH
                and not result.timed_out and not result.truncated):
            return {"matches": [], "scope_verified": False, "catalog_correlation_only": True}
        checked(result)
        if not target.is_file() or link(target) or target.stat().st_size > MAX_EXPORT:
            raise SoftwareError("WinGet did not produce a complete bounded installed-package inventory.")
        data = decode(target.read_bytes())
        if not isinstance(data, dict) or not isinstance(data.get("Sources"), list):
            raise SoftwareError("Unsupported WinGet installed-package export schema.")
        matches = []
        for source in data["Sources"]:
            if not isinstance(source, dict):
                raise SoftwareError("Invalid installed-package source entry.")
            details = source.get("SourceDetails", {})
            expected = {"Argument" if k == "Arg" else k: v for k, v in SOURCE.items()}
            if not isinstance(details, dict) or any(details.get(k) != v for k, v in expected.items()):
                raise SoftwareError("Unexpected source identity in the installed-package export; installation presence cannot be established.")
            packages = source.get("Packages")
            if not isinstance(packages, list):
                raise SoftwareError("Invalid installed-package inventory entries.")
            for package in packages:
                if not isinstance(package, dict) or not isinstance(package.get("PackageIdentifier"), str) or not package["PackageIdentifier"]:
                    raise SoftwareError("Invalid installed-package inventory entry.")
                if package["PackageIdentifier"] == identifier:
                    observed = package.get("Version")
                    matches.append({"package_id": identifier, "version": observed if isinstance(observed, str) else None})
        return {"matches": matches, "scope_verified": False, "catalog_correlation_only": True}


def exact_registered(evidence, requested_version):
    entries = evidence.get("matches", [])
    return bool(entries) and all(p.get("version") == requested_version for p in entries)


def local_profile():
    result = {"os": platform.system(), "machine": platform.machine(), "logical_cpu_count": os.cpu_count(),
              "ram_total_gib": None, "ram_available_gib": None,
              "gpu_vram": "Not probed; use the user's stated GPU/VRAM or Windows Task Manager.",
              "scope": "Point-in-time resource inventory, not a compatibility benchmark."}
    if os.name == "nt":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in
                ("total", "available", "page_total", "page_available", "virtual_total", "virtual_available", "extended")]
        data = MemoryStatus()
        data.length = ctypes.sizeof(data)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(data)):
            result.update(ram_total_gib=round(data.total / 2**30, 2), ram_available_gib=round(data.available / 2**30, 2))
    drive = Path(os.environ.get("SystemDrive", str(REPO.anchor)))
    if os.name == "nt":
        drive = Path(str(drive) + "\\")
    try:
        result["system_drive_free_gib"] = round(shutil.disk_usage(drive).free / 2**30, 2)
    except OSError:
        result["system_drive_free_gib"] = None
    return result


def link(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def ordinary(path):
    if link(path) or (path.exists() and not path.is_file()):
        raise SoftwareError("A software-manager state path is not an ordinary file.")
    return path


def state_folder(root=None):
    root = Path(root) if root is not None else get_workspace_root()
    if not root.is_dir() or root != root.resolve():
        raise SoftwareError("The selected workspace is unavailable or changed.")
    current = root
    for part in ("jarvis_outputs", "software_manager"):
        current = current / part
        if link(current) or (current.exists() and not current.is_dir()):
            raise SoftwareError("Software output folders cannot be links/junctions or ordinary files.")
        current.mkdir(exist_ok=True)
    return current


def read_json(path, maximum=MAX_RECORD):
    ordinary(path)
    if not path.is_file() or path.stat().st_size > maximum:
        raise SoftwareError("The requested software record is missing or oversized.")
    with path.open("rb") as stream:
        raw = stream.read(maximum + 1)
    if len(raw) > maximum:
        raise SoftwareError("The software record exceeds its size limit.")
    return decode(raw)


def write_json(path, value, *, new=False):
    ordinary(path)
    payload = encode(value)
    if len(payload) > MAX_RECORD:
        raise SoftwareError("The software record exceeds its size limit.")
    if new:
        with path.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        return
    staged = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with staged.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        ordinary(path)
        os.replace(staged, path)
    finally:
        if staged.exists():
            staged.unlink()


def record_path(job_id, root=None):
    if not isinstance(job_id, str) or not _JOB.fullmatch(job_id):
        raise SoftwareError("Use the exact software job_id returned by prepare_install.")
    return ordinary(state_folder(root) / (job_id + ".json"))


def load_record(job_id, root=None):
    record = read_json(record_path(job_id, root))
    if (not isinstance(record, dict) or record.get("schema_version") != 1
            or record.get("job_id") != job_id or not isinstance(record.get("plan"), dict)
            or record.get("plan_hash") != digest(encode(record["plan"]))):
        raise SoftwareError("The saved installation plan is invalid or changed.")
    plan = record["plan"]
    if set(plan) != {"package_id", "version", "scope", "architecture", "source", "metadata", "metadata_hash", "created_epoch", "executable"}:
        raise SoftwareError("The saved plan has an unsupported schema.")
    selection_args(plan["package_id"], plan["version"], scope=plan["scope"], arch=plan["architecture"])
    if plan["source"] != SOURCE or not isinstance(plan["metadata"], str) or digest(plan["metadata"].encode("utf-8")) != plan["metadata_hash"]:
        raise SoftwareError("The approved source/metadata record is invalid.")
    if not isinstance(plan["created_epoch"], (int, float)) or isinstance(plan["created_epoch"], bool):
        raise SoftwareError("Invalid plan creation time.")
    return record


def update_record(record, root, **changes):
    updated = {**record, **changes, "updated_utc": stamp()}
    write_json(record_path(record["job_id"], root), updated)
    return updated


def guard_folder():
    current = REPO / "config"
    if link(current) or not current.is_dir():
        raise SoftwareError("Mark's config directory must exist as an ordinary folder.")
    return current


@contextmanager
def installation_lock():
    """One installation at a time across Mark processes, in this repository."""
    if not _LOCK.acquire(blocking=False):
        raise SoftwareError("A software operation is already running in this Mark process.")
    stream = None
    acquired = False
    try:
        path = ordinary(guard_folder() / "software_manager.lock")
        stream = path.open("a+b")
        if path.stat().st_size == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            acquired = True
        except OSError:
            raise SoftwareError("Another Mark process is using the software installer.") from None
        yield
    finally:
        if stream is not None:
            if acquired:
                stream.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream, fcntl.LOCK_UN)
            stream.close()
        _LOCK.release()


def guard():
    path = ordinary(guard_folder() / "software_manager_guard.json")
    return read_json(path, 16 * 1024) if path.exists() else None


def set_guard(value):
    path = ordinary(guard_folder() / "software_manager_guard.json")
    if value is None:
        if path.exists():
            path.unlink()
    else:
        write_json(path, value)

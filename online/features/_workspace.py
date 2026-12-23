"""Shared, dependency-free filesystem scope for the workspace skill pack.

The configured directory is chosen in the UI, never by a model tool argument.
These checks constrain this pack; they do not sandbox other Python plugins.
"""
from __future__ import annotations

import os
import re
import stat
from pathlib import Path, PurePosixPath

from memory.config_manager import get_plugin_config


WORKSPACE_SETTINGS = {
    "namespace": "workspace_skills",
    "title": "Workspace skills",
    "fields": [{
        "key": "root",
        "label": "Workspace folder (absolute path)",
        "type": "text",
        "default": "",
        "placeholder": "An existing folder containing your notes, CSVs or repositories",
    }],
}

# Skip common credential stores and generated trees. This is a useful default,
# not a guarantee that an arbitrary document cannot contain private information.
SKIP_DIRECTORIES = frozenset({
    "node_modules", "__pycache__", "venv", "env", "dist", "build",
    "target", "vendor", "certs", "credentials", "secrets", "whatsapp_web",
})
_SECRET_NAMES = frozenset({
    "api_keys.json", "credentials.json", "secrets.json", "secrets.txt",
    "credentials.txt", "passwords.txt", "id_rsa", "id_ed25519", "id_dsa",
    "token.json", "tokens.json", "service_account.json",
})
_SECRET_SUFFIXES = frozenset({".pem", ".key", ".p12", ".pfx", ".keystore"})


def _is_link(path: Path) -> bool:
    return path.is_symlink() or bool(
        getattr(path, "is_junction", lambda: False)()
    )


def get_workspace_root() -> Path:
    raw = get_plugin_config("workspace_skills").get("root", "")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(
            "Set an absolute Workspace folder in PLUGIN SETTINGS before using this skill."
        )
    path = Path(raw.strip()).expanduser()
    if not path.is_absolute():
        raise ValueError("The Workspace folder must be an absolute path.")
    try:
        root = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ValueError("The configured Workspace folder is not accessible.") from exc
    if not root.is_dir() or root == Path(root.anchor):
        raise ValueError("Choose an existing project or documents folder as the Workspace folder.")
    return root


def allowed_component(name: str) -> bool:
    lower = name.casefold()
    return bool(name) and not (
        name.startswith(".") or lower in SKIP_DIRECTORIES
        or lower in _SECRET_NAMES or Path(lower).suffix in _SECRET_SUFFIXES
        or ":" in name or re.search(r"[\x00-\x1f\x7f]", name)
    )


def resolve_workspace_path(
    relative_path: str, *, suffixes: set[str] | None = None, directory: bool = False
) -> Path:
    """Resolve a relative, existing path without following child symlinks.

    A user may deliberately configure a symlink as the workspace itself; its
    canonical target becomes the root. Links *inside* that root are rejected.
    """
    if not isinstance(relative_path, str) or not relative_path.strip():
        raise ValueError("Provide a path relative to the configured Workspace folder.")
    raw = relative_path.strip().replace("\\", "/")
    logical = PurePosixPath(raw)
    if logical.is_absolute() or any(p == ".." for p in logical.parts):
        raise ValueError("Paths must stay inside the configured Workspace folder.")
    if any(not allowed_component(p) for p in logical.parts):
        raise ValueError("Hidden, generated, credential or unsafe paths are excluded.")
    root = get_workspace_root()
    target = root
    try:
        for part in logical.parts:
            target = target / part
            if _is_link(target):
                raise ValueError("Symlinks and directory junctions inside the workspace are excluded.")
        target = target.resolve(strict=True)
        target.relative_to(root)
    except (OSError, RuntimeError) as exc:
        raise ValueError("The requested workspace path is not accessible.") from exc
    except ValueError as exc:
        # Keep actionable scope/link errors while also covering relative_to.
        if str(exc).startswith(("Symlinks", "Paths")):
            raise
        raise ValueError("Paths must stay inside the configured Workspace folder.") from exc
    if directory:
        if not target.is_dir():
            raise ValueError("The requested path must be a directory.")
    else:
        if not target.is_file():
            raise ValueError("The requested path must be a regular file.")
        if suffixes is not None and target.suffix.casefold() not in suffixes:
            raise ValueError("Unsupported file type; expected " + ", ".join(sorted(suffixes)) + ".")
    return target


def read_utf8_file(path: Path, max_bytes: int) -> str:
    """Read a regular UTF-8 file completely or fail, with a strict byte limit.

    Revalidate the path and file descriptor to reject ordinary link/special-file
    mistakes. This is not protection against a hostile process racing ancestor
    directory changes; process isolation would be a separate feature.
    """
    root = get_workspace_root()
    try:
        relative = path.relative_to(root).as_posix()
    except ValueError as exc:
        raise ValueError("Paths must stay inside the configured Workspace folder.") from exc
    checked = resolve_workspace_path(relative)
    if max_bytes < 1:
        raise ValueError("The byte limit must be positive.")
    if checked.stat().st_size > max_bytes:
        raise ValueError(f"File exceeds the {max_bytes:,}-byte limit; use a smaller file.")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(checked, flags)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("The requested path must be a regular file.")
        data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"File exceeds the {max_bytes:,}-byte limit; nothing was analyzed.")
    if b"\x00" in data:
        raise ValueError("Binary files are not supported by this text skill.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("File is not UTF-8 text; save a UTF-8 copy and try again.") from exc


def integer_arg(value, name: str, default: int, low: int, high: int) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{name} must be an integer from {low} to {high}.")
    return value

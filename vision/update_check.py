"""Compare installed program files only. Skip credentials, caches and user data."""
import hashlib
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "JarvisAbhay"
STAMP = HOME / "checked-build.txt"
FOLDERS = ("vision", "brain", "stt", "tts", "skills", "memory", "utils", "online", "identity")


def signature(root=ROOT):
    digest = hashlib.sha256(sys.implementation.cache_tag.encode())
    files = [root/name for name in ("jarvis.py","Start-JARVIS.cmd","Start-JARVIS.pyw",
             "main.py","console_lite.py","requirements.txt","requirements-offline.txt")]
    for name in FOLDERS:
        for path in (root/name).rglob("*"):
            if path.suffix.lower() in (".py",".pyw",".ico",".cmd",".css",".html",".js") or (
                    path.name.startswith("requirements") or path.name in ("tinyasr.json","hands.json")):
                files.append(path)
    for path in sorted(files):
        if path.is_file() and not path.is_symlink():
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def pending():
    try:
        build = signature()
        if STAMP.exists() and STAMP.read_text() == build and (HOME/"last-check.json").is_file():
            return None
        return build
    except OSError:
        return ""


def request():
    STAMP.unlink(missing_ok=True)


def record(build):
    if build:
        HOME.mkdir(parents=True,exist_ok=True)
        STAMP.write_text(build)

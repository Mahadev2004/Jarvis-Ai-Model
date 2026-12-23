from __future__ import annotations
import copy
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

SCHEMA_VERSION = 1
PROJECT_DIRNAME = "spatial_engineer_projects"
MAX_PARTS = 256
MAX_NAME = 80
MAX_NOTE = 2000
SAFE_SLUG = re.compile(r"[^a-z0-9_-]+")
KINDS = {"box", "cylinder"}
_LOCK_GUARD = threading.Lock()
_LOCKS: dict[str, threading.RLock] = {}


class EngineerError(ValueError):
    pass


def _lock_for(slug: str) -> threading.RLock:
    with _LOCK_GUARD:
        lock = _LOCKS.get(slug)
        if lock is None:
            lock = threading.RLock()
            _LOCKS[slug] = lock
        return lock


def _num(value, low=-1e6, high=1e6) -> float:
    if type(value) not in (int, float):
        raise EngineerError("Expected a finite number.")
    number = float(value)
    if not math.isfinite(number) or not low <= number <= high:
        raise EngineerError("Number is outside the supported range.")
    return number


def _name(value, label="name") -> str:
    if not isinstance(value, str):
        raise EngineerError(f"{label} must be text.")
    text = " ".join(value.split()).strip()
    if not text or len(text) > MAX_NAME:
        raise EngineerError(f"{label} must contain 1-{MAX_NAME} characters.")
    return text


def slugify(name: str) -> str:
    value = SAFE_SLUG.sub("-", _name(name).lower()).strip("-_")[:48]
    return value or "project"


def _atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8") + b"\n"
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise EngineerError("Project file was not found.") from None
    except (OSError, ValueError, UnicodeError):
        raise EngineerError("Project file could not be read as valid JSON.") from None


def project_root(workspace: Path) -> Path:
    root = workspace / PROJECT_DIRNAME
    root.mkdir(parents=True, exist_ok=True)
    return root


def list_projects(workspace: Path) -> list[dict]:
    result = []
    for folder in sorted(project_root(workspace).iterdir()):
        if folder.is_dir() and (folder / "project.json").is_file():
            try:
                project = _load(folder / "project.json")
                result.append({
                    "id": project["id"],
                    "name": project["name"],
                    "slug": folder.name,
                    "updated_at": project.get("updated_at"),
                    "parts": len(project.get("parts", [])),
                })
            except Exception:
                continue
    return result


def _new_state(name: str) -> dict:
    now = time.time()
    return {
        "schema_version": SCHEMA_VERSION,
        "id": uuid.uuid4().hex[:12],
        "name": _name(name),
        "revision": 0,
        "created_at": now,
        "updated_at": now,
        "parts": [],
        "selection": None,
        "history_cursor": 0,
    }


def _history_files(folder: Path) -> list[Path]:
    return sorted((folder / "history").glob("*.json"))


def _write_history(folder: Path, state: dict, reason: str) -> int:
    history = folder / "history"
    history.mkdir(exist_ok=True)
    seq = max([
        int(path.stem.split("-", 1)[0])
        for path in history.glob("*.json")
        if path.stem.split("-", 1)[0].isdigit()
    ] or [0]) + 1
    snapshot = copy.deepcopy(state)
    snapshot["_history_reason"] = reason
    snapshot["_history_seq"] = seq
    _atomic_json(history / f"{seq:06d}-{slugify(reason)[:32]}.json", snapshot)
    return seq


def create_project(workspace: Path, name: str) -> dict:
    base = slugify(name)
    root = project_root(workspace)
    slug = base
    suffix = 2
    while (root / slug).exists():
        slug = f"{base}-{suffix}"
        suffix += 1
    folder = root / slug
    folder.mkdir(parents=True)
    (folder / "history").mkdir()
    (folder / "versions").mkdir()
    (folder / "exports").mkdir()
    state = _new_state(name)
    state["slug"] = slug
    state["history_cursor"] = _write_history(folder, state, "create_project")
    _atomic_json(folder / "project.json", state)
    return copy.deepcopy(state)


def project_folder(workspace: Path, slug: str) -> Path:
    if not isinstance(slug, str) or slug != slugify(slug):
        raise EngineerError("Use the exact project slug returned by Mark.")
    root = project_root(workspace).resolve()
    folder = (root / slug).resolve()
    try:
        folder.relative_to(root)
    except ValueError:
        raise EngineerError("Project paths must stay inside the workspace.") from None
    if not (folder / "project.json").is_file():
        raise EngineerError("Project was not found.")
    return folder


def load_project(workspace: Path, slug: str) -> dict:
    with _lock_for(slug):
        return copy.deepcopy(_load(project_folder(workspace, slug) / "project.json"))


def _commit(workspace: Path, slug: str, state: dict, reason: str) -> dict:
    with _lock_for(slug):
        folder = project_folder(workspace, slug)
        state = copy.deepcopy(state)
        history_files = _history_files(folder)
        cursor = int(state.get("history_cursor", len(history_files)))
        if cursor < len(history_files):
            for stale in history_files[cursor:]:
                stale.unlink(missing_ok=True)
        state["revision"] = int(state.get("revision", 0)) + 1
        state["updated_at"] = time.time()
        state["history_cursor"] = _write_history(folder, state, reason)
        _atomic_json(folder / "project.json", state)
        return copy.deepcopy(state)


def _part_index(state: dict, part_id: str) -> int:
    for index, part in enumerate(state["parts"]):
        if part["id"] == part_id:
            return index
    raise EngineerError("Part was not found in the current project.")


def _transform(value=None) -> dict:
    value = value or {}
    if not isinstance(value, dict) or set(value) - {"x", "y", "z", "rx", "ry", "rz"}:
        raise EngineerError("Transform accepts x, y, z, rx, ry and rz only.")
    return {key: _num(value.get(key, 0), -100000, 100000) for key in ("x", "y", "z", "rx", "ry", "rz")}


def _dims(kind: str, value) -> dict:
    if not isinstance(value, dict):
        raise EngineerError("dimensions must be an object.")
    if kind == "box":
        required = {"length", "width", "height"}
        if set(value) != required:
            raise EngineerError("Box dimensions require exactly length, width and height.")
        return {key: _num(value[key], 0.01, 100000) for key in ("length", "width", "height")}
    if kind == "cylinder":
        required = {"radius", "height"}
        if set(value) != required:
            raise EngineerError("Cylinder dimensions require exactly radius and height.")
        return {key: _num(value[key], 0.01, 100000) for key in ("radius", "height")}
    raise EngineerError("Unsupported part kind.")


def add_part(workspace: Path, slug: str, kind: str, name: str, dimensions: dict, transform=None, material="", notes=""):
    with _lock_for(slug):
        state = load_project(workspace, slug)
        if len(state["parts"]) >= MAX_PARTS:
            raise EngineerError(f"Project already has the {MAX_PARTS}-part limit.")
        if kind not in KINDS:
            raise EngineerError("kind must be box or cylinder.")
        part = {
            "id": uuid.uuid4().hex[:10],
            "name": _name(name),
            "kind": kind,
            "dimensions": _dims(kind, dimensions),
            "transform": _transform(transform),
            "material": str(material or "")[:80],
            "notes": str(notes or "")[:MAX_NOTE],
        }
        state["parts"].append(part)
        state["selection"] = part["id"]
        return _commit(workspace, slug, state, f"add_{kind}"), copy.deepcopy(part)


def modify_part(workspace: Path, slug: str, part_id: str, patch: dict):
    if not isinstance(patch, dict) or not patch or set(patch) - {"name", "dimensions", "transform", "material", "notes"}:
        raise EngineerError("Part patch contains unsupported fields.")
    with _lock_for(slug):
        state = load_project(workspace, slug)
        index = _part_index(state, part_id)
        part = copy.deepcopy(state["parts"][index])
        if "name" in patch:
            part["name"] = _name(patch["name"])
        if "dimensions" in patch:
            if not isinstance(patch["dimensions"], dict):
                raise EngineerError("dimensions patch must be an object.")
            merged = {**part["dimensions"], **patch["dimensions"]}
            part["dimensions"] = _dims(part["kind"], merged)
        if "transform" in patch:
            if not isinstance(patch["transform"], dict):
                raise EngineerError("transform patch must be an object.")
            merged = {**part["transform"], **patch["transform"]}
            part["transform"] = _transform(merged)
        if "material" in patch:
            part["material"] = str(patch["material"] or "")[:80]
        if "notes" in patch:
            part["notes"] = str(patch["notes"] or "")[:MAX_NOTE]
        state["parts"][index] = part
        state["selection"] = part["id"]
        return _commit(workspace, slug, state, "modify_part"), copy.deepcopy(part)


def delete_part(workspace: Path, slug: str, part_id: str):
    with _lock_for(slug):
        state = load_project(workspace, slug)
        index = _part_index(state, part_id)
        part = state["parts"].pop(index)
        if state.get("selection") == part_id:
            state["selection"] = None
        return _commit(workspace, slug, state, "delete_part"), copy.deepcopy(part)


def select_part(workspace: Path, slug: str, part_id: str) -> dict:
    with _lock_for(slug):
        state = load_project(workspace, slug)
        _part_index(state, part_id)
        state["selection"] = part_id
        return _commit(workspace, slug, state, "select_part")


def measure_part(workspace: Path, slug: str, part_id: str) -> dict:
    state = load_project(workspace, slug)
    part = state["parts"][_part_index(state, part_id)]
    dims = part["dimensions"]
    if part["kind"] == "box":
        volume = dims["length"] * dims["width"] * dims["height"]
        bbox = {"x": dims["length"], "y": dims["height"], "z": dims["width"]}
    else:
        volume = math.pi * dims["radius"] ** 2 * dims["height"]
        bbox = {"x": 2 * dims["radius"], "y": dims["height"], "z": 2 * dims["radius"]}
    return {
        "part": copy.deepcopy(part),
        "volume_model_units3": volume,
        "bounding_box_model_units": bbox,
        "scope": "Geometric properties only; no material strength or physical simulation.",
    }


def undo(workspace: Path, slug: str) -> dict:
    with _lock_for(slug):
        folder = project_folder(workspace, slug)
        state = _load(folder / "project.json")
        files = _history_files(folder)
        cursor = int(state.get("history_cursor", len(files)))
        if cursor <= 1:
            raise EngineerError("Nothing to undo.")
        target = _load(files[cursor - 2])
        target.pop("_history_reason", None)
        target.pop("_history_seq", None)
        target["history_cursor"] = cursor - 1
        target["revision"] = int(state.get("revision", 0)) + 1
        target["updated_at"] = time.time()
        _atomic_json(folder / "project.json", target)
        return copy.deepcopy(target)


def redo(workspace: Path, slug: str) -> dict:
    with _lock_for(slug):
        folder = project_folder(workspace, slug)
        state = _load(folder / "project.json")
        files = _history_files(folder)
        cursor = int(state.get("history_cursor", len(files)))
        if cursor >= len(files):
            raise EngineerError("Nothing to redo.")
        target = _load(files[cursor])
        target.pop("_history_reason", None)
        target.pop("_history_seq", None)
        target["history_cursor"] = cursor + 1
        target["revision"] = int(state.get("revision", 0)) + 1
        target["updated_at"] = time.time()
        _atomic_json(folder / "project.json", target)
        return copy.deepcopy(target)


def save_version(workspace: Path, slug: str, label="manual") -> Path:
    with _lock_for(slug):
        folder = project_folder(workspace, slug)
        state = _load(folder / "project.json")
        safe = slugify(label)[:40]
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = folder / "versions" / f"{stamp}-{safe}.json"
        _atomic_json(path, state)
        return path


def export_scene_json(workspace: Path, slug: str) -> Path:
    with _lock_for(slug):
        folder = project_folder(workspace, slug)
        state = _load(folder / "project.json")
        path = folder / "exports" / "scene.json"
        _atomic_json(path, state)
        return path


def find_freecad() -> str | None:
    for name in ("FreeCADCmd", "FreeCADCmd.exe", "freecadcmd"):
        path = shutil.which(name)
        if path:
            return path
    program_files = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
    candidates = list(program_files.glob("FreeCAD*/bin/FreeCADCmd.exe")) + list(program_files.glob("FreeCAD*/FreeCADCmd.exe"))
    return str(sorted(candidates)[-1]) if candidates else None


def freecad_script(project: dict) -> str:
    data = json.dumps(project, ensure_ascii=False)
    return f'''import FreeCAD as App\nimport Part\nimport json, sys\nPROJECT=json.loads({data!r})\ndoc=App.newDocument(PROJECT["slug"])\nfor p in PROJECT["parts"]:\n    t=p["transform"]; d=p["dimensions"]\n    if p["kind"]=="box": shape=Part.makeBox(d["length"], d["width"], d["height"])\n    elif p["kind"]=="cylinder": shape=Part.makeCylinder(d["radius"], d["height"])\n    else: continue\n    obj=doc.addObject("PartDesign::Feature", p["id"]); obj.Label=p["name"]; obj.Shape=shape\n    obj.Placement.Base=App.Vector(t["x"],t["y"],t["z"]); obj.Placement.Rotation=App.Rotation(t["rx"],t["ry"],t["rz"])\ndoc.recompute()\ndoc.saveAs(sys.argv[-1])\n'''


def export_freecad(workspace: Path, slug: str) -> Path:
    exe = find_freecad()
    if not exe:
        raise EngineerError("FreeCADCmd was not found. Install FreeCAD or use export_scene first.")
    with _lock_for(slug):
        folder = project_folder(workspace, slug)
        project = _load(folder / "project.json")
        output = folder / "exports" / f"{slug}.FCStd"
        script = folder / "exports" / "build_freecad.py"
        script.write_text(freecad_script(project), encoding="utf-8")
        try:
            result = subprocess.run([exe, str(script), str(output)], capture_output=True, text=True, timeout=90)
        except (OSError, subprocess.SubprocessError):
            raise EngineerError("FreeCAD export could not be started or timed out.") from None
        if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
            raise EngineerError("FreeCAD did not produce a verified FCStd file.")
        return output

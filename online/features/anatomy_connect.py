from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from typing import Any

from core import confirm
from core.outcome import ask, done, failed, started, unverified
from memory.config_manager import get_plugin_setting

TOOL = {
    "name": "anatomy_connect",
    "description": (
        "Use the Anatomy technical-figure skill through Claude Code to build detailed interactive "
        "SVG/WebGL/3D explainers for technical ideas. Use this for isometric explainers, interactive "
        "technical figures, mechanism visualizations, standalone HTML/SVG outputs, and verification "
        "of Anatomy-generated pages. This is not the Spatial Engineer CAD tool and should not be used "
        "for manufacturing geometry."
    ),
    "brief": "Build and verify interactive technical explainers with the Anatomy Claude skill.",
    "tier": "extra",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["doctor", "install_skill", "generate", "status", "verify", "open", "list_projects"],
                "description": "Operation to perform."
            },
            "project": {
                "type": "STRING",
                "description": "Project folder name under the Mark/Anatomy output root."
            },
            "concept": {
                "type": "STRING",
                "description": "Technical idea or physical object the figure should explain."
            },
            "output_type": {
                "type": "STRING",
                "enum": ["html", "svg", "react"],
                "description": "Requested deliverable type."
            },
            "theme": {
                "type": "STRING",
                "enum": ["light", "dark"],
                "description": "Primary visual theme."
            },
            "size": {
                "type": "STRING",
                "enum": ["figure", "hero"],
                "description": "Figure is bounded and faster; Hero is denser and may take much longer."
            },
            "interactive": {
                "type": "BOOLEAN",
                "description": "Whether to include pointer/keyboard interaction where useful."
            },
            "file": {
                "type": "STRING",
                "description": "Relative generated HTML/SVG file to verify or open. Optional; auto-detected when omitted."
            }
        },
        "required": ["action"]
    }
}

_REPO = "https://github.com/wheresryan22/anatomy.git"
_DEFAULT_ROOT = Path.home() / "Documents" / "MarkAnatomy"
_SLUG_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def _workspace_root() -> Path:
    env = os.environ.get("MARK_ANATOMY_WORKSPACE", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    candidates = [
        ("workspace_skills", "workspace_folder"),
        ("workspace_skills", "workspace"),
        ("workspace_skills", "root"),
        ("workspace", "workspace_folder"),
        ("workspace", "root"),
    ]
    for namespace, key in candidates:
        try:
            value = str(get_plugin_setting(namespace, key, "") or "").strip()
        except Exception:
            value = ""
        if value:
            p = Path(value).expanduser()
            try:
                return p.resolve()
            except Exception:
                return p
    return _DEFAULT_ROOT.resolve()


def _root() -> Path:
    p = _workspace_root() / "anatomy_projects"
    p.mkdir(parents=True, exist_ok=True)
    return p.resolve()


def _slug(value: str) -> str:
    value = _SLUG_RE.sub("-", str(value or "").strip()).strip("-._")[:80]
    if not value:
        value = time.strftime("anatomy-%Y%m%d-%H%M%S")
    return value


def _project_dir(name: str, create: bool = False) -> Path:
    root = _root()
    target = (root / _slug(name)).resolve()
    if root != target and root not in target.parents:
        raise ValueError("project path escaped the Anatomy output root")
    if create:
        target.mkdir(parents=True, exist_ok=True)
    return target


def _skill_dir() -> Path:
    return (Path.home() / ".claude" / "skills" / "anatomy").resolve()


def _cmd(name: str) -> str | None:
    return shutil.which(name)


def _version(command: list[str], timeout: int = 10) -> str:
    try:
        p = subprocess.run(command, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
        text = (p.stdout or p.stderr or "").strip().splitlines()
        return text[0][:240] if text else f"exit={p.returncode}"
    except Exception as exc:
        return f"unavailable: {exc}"


def _chrome_path() -> str | None:
    candidates = [
        shutil.which("chrome"), shutil.which("chrome.exe"), shutil.which("msedge"), shutil.which("msedge.exe"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(str(Path(local) / "Google" / "Chrome" / "Application" / "chrome.exe"))
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return str(Path(candidate).resolve())
    return None


def _doctor() -> str:
    skill = _skill_dir()
    node = _cmd("node")
    npx = _cmd("npx")
    claude = _cmd("claude")
    chrome = _chrome_path()
    facts = {
        "node": bool(node),
        "node_version": _version([node, "--version"]) if node else "missing",
        "npx": bool(npx),
        "claude": bool(claude),
        "claude_version": _version([claude, "--version"]) if claude else "missing",
        "anatomy_skill": (skill / "SKILL.md").is_file(),
        "anatomy_path": str(skill),
        "chrome_or_edge": bool(chrome),
        "chrome_path": chrome or "missing",
        "output_root": str(_root()),
    }
    missing = [k for k, v in (("node", node), ("claude", claude), ("anatomy_skill", (skill / "SKILL.md") if (skill / "SKILL.md").is_file() else None), ("chrome", chrome)) if not v]
    if missing:
        return ask("anatomy_connect", "Some Anatomy requirements are missing. Review the reported requirements before generating a figure.", missing=",".join(missing), **facts)
    return done("anatomy_connect", operation="doctor", **facts)


def _install_skill_now() -> str:
    git = _cmd("git")
    if not git:
        return "Git is not available on PATH. Anatomy was not installed."
    target = _skill_dir()
    try:
        if (target / ".git").is_dir():
            p = subprocess.run([git, "-C", str(target), "pull", "--ff-only"], capture_output=True, text=True, timeout=180, encoding="utf-8", errors="replace")
            if p.returncode != 0:
                return f"Anatomy update failed: {(p.stderr or p.stdout).strip()[:500]}"
            return "Anatomy skill updated for Claude Code."
        if target.exists():
            return f"Anatomy target already exists but is not a Git clone: {target}. Nothing was changed."
        target.parent.mkdir(parents=True, exist_ok=True)
        p = subprocess.run([git, "clone", "--depth", "1", _REPO, str(target)], capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
        if p.returncode != 0:
            return f"Anatomy install failed: {(p.stderr or p.stdout).strip()[:500]}"
        return "Anatomy skill installed for Claude Code. Restart/reload Claude Code skills if an existing session does not see it."
    except Exception as exc:
        return f"Anatomy installation failed: {exc}"


def _install_skill() -> str:
    if not _cmd("git"):
        return failed("anatomy_connect", "Git is not available on PATH, so the Anatomy skill cannot be installed.")
    detail = f"Install or update the MIT-licensed Anatomy skill from {_REPO} into {_skill_dir()} for Claude Code."
    return confirm.request("anatomy-skill-install", "Install Anatomy skill", detail, _install_skill_now)


def _worker_path() -> Path:
    return Path(__file__).resolve().parent.parent / "tools" / "anatomy_worker.py"


def _job_file(project: Path) -> Path:
    return project / "anatomy-job.json"


def _read_job(project: Path) -> dict[str, Any]:
    path = _job_file(project)
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_request(project: Path, data: dict[str, Any]) -> Path:
    req = project / "anatomy-request.json"
    tmp = req.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(req)
    return req


def _generate(parameters: dict) -> str:
    concept = str(parameters.get("concept") or "").strip()
    if not concept:
        return failed("anatomy_connect", "A concept or technical idea is required for generation.")
    if not _cmd("claude"):
        return failed("anatomy_connect", "Claude Code is not available on PATH.")
    if not (_skill_dir() / "SKILL.md").is_file():
        return ask("anatomy_connect", "The Anatomy skill is not installed for Claude Code. Use install_skill first.")
    project = _project_dir(str(parameters.get("project") or concept[:48]), create=True)
    existing = _read_job(project)
    if existing.get("status") in {"queued", "running"}:
        return failed("anatomy_connect", "An Anatomy build is already running for this project.", project=project.name)
    request = {
        "schema_version": 1,
        "project": project.name,
        "concept": concept,
        "output_type": str(parameters.get("output_type") or "html").lower(),
        "theme": str(parameters.get("theme") or "light").lower(),
        "size": str(parameters.get("size") or "figure").lower(),
        "interactive": bool(parameters.get("interactive", True)),
        "created_at": time.time(),
        "project_dir": str(project),
        "skill_dir": str(_skill_dir()),
    }
    if request["output_type"] not in {"html", "svg", "react"}:
        request["output_type"] = "html"
    if request["theme"] not in {"light", "dark"}:
        request["theme"] = "light"
    if request["size"] not in {"figure", "hero"}:
        request["size"] = "figure"
    req = _write_request(project, request)
    worker = _worker_path()
    if not worker.is_file():
        return failed("anatomy_connect", "The Anatomy worker file is missing from Mark's tools folder.")
    log = project / "worker-launch.log"
    kwargs: dict[str, Any] = {"cwd": str(project), "stdin": subprocess.DEVNULL, "stdout": open(log, "a", encoding="utf-8"), "stderr": subprocess.STDOUT}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
    else:
        kwargs["start_new_session"] = True
    try:
        p = subprocess.Popen([sys.executable, str(worker), "--request", str(req)], **kwargs)
    except Exception as exc:
        try:
            kwargs["stdout"].close()
        except Exception:
            pass
        return failed("anatomy_connect", f"Could not start the Anatomy worker: {exc}")
    try:
        kwargs["stdout"].close()
    except Exception:
        pass
    return started("anatomy_connect", operation="generate", project=project.name, worker_pid=p.pid, status_file=str(_job_file(project)))


def _status(parameters: dict) -> str:
    name = str(parameters.get("project") or "").strip()
    if not name:
        return failed("anatomy_connect", "project is required for status.")
    project = _project_dir(name)
    if not project.is_dir():
        return failed("anatomy_connect", "No Anatomy project with that name exists.", project=_slug(name))
    job = _read_job(project)
    if not job:
        return done("anatomy_connect", operation="status", project=project.name, status="no_job_record")
    facts = {
        "operation": "status", "project": project.name, "status": job.get("status", "unknown"),
        "message": job.get("message", ""), "result": job.get("result", ""),
        "started_at": job.get("started_at"), "finished_at": job.get("finished_at"),
    }
    if job.get("status") == "failed":
        return failed("anatomy_connect", str(job.get("message") or "Anatomy generation failed."), **{k:v for k,v in facts.items() if k != "message"})
    return done("anatomy_connect", **facts)


def _find_output(project: Path, requested: str = "") -> Path | None:
    if requested:
        candidate = (project / requested).resolve()
        if project in candidate.parents and candidate.is_file() and candidate.suffix.lower() in {".html", ".svg"}:
            return candidate
    preferred = ["index.html", "figure.html", "page.html", "index.svg", "figure.svg"]
    for name in preferred:
        p = project / name
        if p.is_file():
            return p
    files = sorted([p for p in project.rglob("*") if p.is_file() and p.suffix.lower() in {".html", ".svg"} and "node_modules" not in p.parts], key=lambda p: (len(p.parts), p.name.lower()))
    return files[0] if files else None


def _verify(parameters: dict) -> str:
    project_name = str(parameters.get("project") or "").strip()
    if not project_name:
        return failed("anatomy_connect", "project is required for verification.")
    project = _project_dir(project_name)
    target = _find_output(project, str(parameters.get("file") or ""))
    if not target:
        return failed("anatomy_connect", "No generated HTML or SVG output was found.", project=project.name)
    capture = _skill_dir() / "scripts" / "capture.mjs"
    node = _cmd("node")
    if not capture.is_file() or not node:
        return failed("anatomy_connect", "Anatomy capture script or Node.js is unavailable.")
    out_dir = project / "verification"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / "capture.png"
    env = dict(os.environ)
    chrome = _chrome_path()
    if chrome:
        env["CHROME_PATH"] = chrome
    try:
        p = subprocess.run([node, str(capture), str(target), "--out", str(out), "--width", "1440", "--height", "1000", "--wait", "1500"], cwd=str(project), env=env, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return failed("anatomy_connect", "Anatomy screenshot verification timed out after 120 seconds.")
    if p.returncode != 0 or not out.is_file():
        return failed("anatomy_connect", "Anatomy screenshot verification failed.", detail=(p.stderr or p.stdout or "")[-1000:])
    return done("anatomy_connect", operation="verify", project=project.name, target=str(target.relative_to(project)), screenshot=str(out), console=(p.stdout or "").strip()[-800:])


def _open(parameters: dict) -> str:
    project_name = str(parameters.get("project") or "").strip()
    if not project_name:
        return failed("anatomy_connect", "project is required to open an output.")
    project = _project_dir(project_name)
    target = _find_output(project, str(parameters.get("file") or ""))
    if not target:
        return failed("anatomy_connect", "No generated HTML or SVG output was found.", project=project.name)
    try:
        ok = webbrowser.open(target.as_uri())
    except Exception as exc:
        return failed("anatomy_connect", f"Could not open the generated output: {exc}")
    if not ok:
        return unverified("anatomy_connect", "The browser launch request returned without a confirmation that a window opened.", project=project.name, file=str(target))
    return unverified("anatomy_connect", "The generated output was handed to the system browser, but this plugin cannot confirm the page became visible.", project=project.name, file=str(target))


def _list_projects() -> str:
    root = _root()
    projects = []
    for p in sorted(root.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if not p.is_dir():
            continue
        job = _read_job(p)
        output = _find_output(p)
        projects.append({"project": p.name, "status": job.get("status", "none"), "output": str(output.relative_to(p)) if output else ""})
        if len(projects) >= 20:
            break
    return done("anatomy_connect", operation="list_projects", projects=json.dumps(projects, ensure_ascii=False))


def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters if isinstance(parameters, dict) else {}
    action = str(params.get("action") or "doctor").strip().lower()
    try:
        if action == "doctor":
            return _doctor()
        if action == "install_skill":
            return _install_skill()
        if action == "generate":
            return _generate(params)
        if action == "status":
            return _status(params)
        if action == "verify":
            return _verify(params)
        if action == "open":
            return _open(params)
        if action == "list_projects":
            return _list_projects()
        return failed("anatomy_connect", f"Unknown action: {action}")
    except Exception as exc:
        return failed("anatomy_connect", f"{type(exc).__name__}: {exc}")


TOOL["handler"] = run

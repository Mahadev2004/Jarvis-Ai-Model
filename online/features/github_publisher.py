"""Publish a reviewed local workspace project to GitHub using git + gh.

This tool deliberately separates planning from mutation. prepare_publish is
read-only. publish requests Mark's human confirmation and revalidates the exact
project snapshot before any Git/GitHub mutation. It never force-pushes, deletes,
merges, accepts tokens, or runs arbitrary shell commands.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse

from core import confirm
from core.outcome import ask, done, failed, unverified
from features._workspace import WORKSPACE_SETTINGS, get_workspace_root, resolve_workspace_path

FEATURE_SETTINGS = WORKSPACE_SETTINGS
TOOL = {
    "name": "github_publisher",
    "description": (
        "Publish a LOCAL project from the configured Workspace folder to GitHub using this laptop's "
        "authenticated git and gh CLIs. Use doctor/status first if needed. inspect_project is read-only. "
        "prepare_publish creates an exact reviewed plan containing the project snapshot, target repository, "
        "visibility, branch and commit message; it also scans for credential-like files/content and blocks "
        "unsafe candidates. publish accepts only that plan_id, asks for actual human confirmation on Mark's "
        "HUD, rechecks the snapshot/account/remote, then may initialize Git, create a commit, create a new GitHub "
        "repository when needed, and push the current branch. Existing matching remotes can receive ordinary "
        "fast-forward pushes. Never force-push, overwrite an unrelated remote, delete repositories/branches, "
        "merge, accept credentials as tool arguments, or publish a project outside the configured workspace."
    ),
    "brief": "Review and publish a local workspace project to GitHub with human confirmation.",
    "tier": "extra",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "enum": ["doctor", "status", "inspect_project", "prepare_publish", "read_plan", "publish", "check_publish"]},
        "project": {"type": "STRING", "description": "Project directory relative to the configured Workspace folder."},
        "repo": {"type": "STRING", "description": "GitHub repository name or OWNER/REPO. If owner is omitted, the authenticated account is used."},
        "visibility": {"type": "STRING", "enum": ["private", "public"], "description": "Visibility for a NEW repository only. Default private."},
        "branch": {"type": "STRING", "description": "Branch to publish; default current branch for Git repos, otherwise main."},
        "commit_message": {"type": "STRING", "description": "Commit message, 1-200 characters."},
        "description": {"type": "STRING", "description": "Optional new GitHub repository description, at most 300 characters."},
        "plan_id": {"type": "STRING", "description": "Exact publish-plan-<hex>.json identifier returned by prepare_publish."},
    }, "required": ["action"]},
}

WINDOWS = os.name == "nt"
CLI_TIMEOUT = 30.0
PUSH_TIMEOUT = 180.0
MAX_FILES = 5000
MAX_TOTAL_BYTES = 250 * 1024 * 1024
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_TEXT_SCAN = 1024 * 1024
_PLAN = re.compile(r"publish-plan-[0-9a-f]{32}\.json\Z")
_REPO_PART = re.compile(r"[A-Za-z0-9_.-]{1,100}\Z")
_OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?\Z")
_BRANCH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]{0,199}\Z")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "env", "dist", "build", "target", ".idea", ".vs"}
BLOCK_NAMES = {
    ".env", ".env.local", ".env.production", ".env.development", "api_keys.json", "credentials.json",
    "secrets.json", "token.json", "tokens.json", "service_account.json", "id_rsa", "id_ed25519", "id_dsa"
}
BLOCK_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".keystore"}
SECRET_PATTERNS = [
    re.compile(rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(rb"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(rb"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(rb"AIza[0-9A-Za-z_-]{35}"),
    re.compile(rb"AKIA[0-9A-Z]{16}"),
    re.compile(rb"xox[baprs]-[A-Za-z0-9-]{20,}"),
    re.compile(rb"(?i)(api[_-]?key|access[_-]?token|secret[_-]?key|password)\s*[:=]\s*['\"]?[A-Za-z0-9_./+\-=]{16,}"),
]

class PublisherError(ValueError):
    pass


def _stamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _clean_text(value, name, maximum, default=None):
    if value is None and default is not None:
        return default
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise PublisherError(f"{name} must contain 1-{maximum} characters.")
    text = value.strip()
    if any(ord(c) < 32 and c not in "\t\n\r" for c in text):
        raise PublisherError(f"{name} contains unsupported control characters.")
    return text


def _branch(value):
    value = _clean_text(value, "branch", 200)
    if (not _BRANCH.fullmatch(value) or ".." in value or "//" in value or value.endswith(("/", "."))
            or value == "HEAD" or value.startswith("refs/") or any(p.startswith(".") or p.endswith(".lock") for p in value.split("/"))):
        raise PublisherError("Use a normal short branch name such as main or feature/login.")
    return value


def _repo_target(value, account):
    value = _clean_text(value, "repo", 141)
    parts = value.split("/")
    if len(parts) == 1:
        owner, name = account, parts[0]
    elif len(parts) == 2:
        owner, name = parts
    else:
        raise PublisherError("repo must be NAME or OWNER/REPO, not a URL.")
    if not _OWNER.fullmatch(owner) or not _REPO_PART.fullmatch(name) or name in {".", ".."} or name.lower().endswith(".git"):
        raise PublisherError("repo must be NAME or OWNER/REPO using normal GitHub name characters.")
    return f"{owner}/{name}"


def _resolve_external(name):
    exe_name = name + (".exe" if WINDOWS else "")
    root = Path(__file__).resolve().parents[1]
    try:
        workspace = get_workspace_root()
    except Exception:
        workspace = None
    cwd = Path.cwd().resolve()
    blocked = [root, cwd]
    if workspace:
        blocked.append(workspace)
    def is_blocked(path):
        return any(path == b or path.is_relative_to(b) for b in blocked if b != Path(b.anchor))
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry:
            continue
        folder = Path(entry)
        if not folder.is_absolute():
            continue
        try:
            folder = folder.resolve(strict=True)
            candidate = (folder / exe_name).resolve(strict=True)
            if not candidate.is_file() or is_blocked(candidate):
                continue
            if WINDOWS and candidate.suffix.lower() != ".exe":
                continue
            if not WINDOWS and not os.access(candidate, os.X_OK):
                continue
            return candidate
        except (OSError, RuntimeError, ValueError):
            continue
    return None


def _run(exe, args, cwd=None, timeout=CLI_TIMEOUT, check=True):
    env = os.environ.copy()
    env.update({"GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1", "GH_PAGER": "", "PAGER": "", "NO_COLOR": "1"})
    try:
        cp = subprocess.run([str(exe), *args], cwd=str(cwd) if cwd else None, env=env,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=timeout, shell=False)
    except (OSError, subprocess.TimeoutExpired):
        raise PublisherError(f"{Path(exe).name} could not complete the operation in time.") from None
    out = cp.stdout[:2*1024*1024].decode("utf-8", "replace").strip()
    if check and cp.returncode:
        # Avoid surfacing raw stderr because auth helpers and remotes may contain private details.
        raise PublisherError(f"{Path(exe).name} returned an error. Check local Git/GitHub authentication and repository state.")
    return cp.returncode, out


def _gh_account(gh):
    _, out = _run(gh, ["api", "user", "--jq", ".login"])
    if not out or not _OWNER.fullmatch(out):
        raise PublisherError("Could not determine the authenticated GitHub account. Run gh auth status in PowerShell.")
    return out


def _project_path(project):
    return resolve_workspace_path(_clean_text(project, "project", 500), directory=True)


def _iter_files(project):
    files = []
    blocked_names = []
    symlinks = []
    total = 0
    for root, dirs, names in os.walk(project, topdown=True, followlinks=False):
        rootp = Path(root)
        kept = []
        for d in dirs:
            p = rootp / d
            if d in SKIP_DIRS:
                continue
            if p.is_symlink() or getattr(p, "is_junction", lambda: False)():
                symlinks.append(p.relative_to(project).as_posix())
                continue
            kept.append(d)
        dirs[:] = kept
        for name in names:
            p = rootp / name
            rel = p.relative_to(project).as_posix()
            lower = name.casefold()
            if p.is_symlink():
                symlinks.append(rel)
                continue
            if lower in BLOCK_NAMES or p.suffix.casefold() in BLOCK_SUFFIXES or lower.startswith(".env."):
                blocked_names.append(rel)
                continue
            try:
                size = p.stat().st_size
            except OSError:
                raise PublisherError(f"Could not inspect project file: {rel}") from None
            if size > MAX_FILE_BYTES:
                raise PublisherError(f"File exceeds the {MAX_FILE_BYTES//(1024*1024)} MiB per-file publishing limit: {rel}")
            total += size
            if total > MAX_TOTAL_BYTES:
                raise PublisherError("Project exceeds the 250 MiB v1 publishing limit; publish a smaller project or use Git LFS manually.")
            files.append((rel, p, size))
            if len(files) > MAX_FILES:
                raise PublisherError(f"Project exceeds the {MAX_FILES}-file v1 publishing limit.")
    if symlinks:
        raise PublisherError("Symlinks/junctions are excluded from automatic publishing: " + ", ".join(symlinks[:5]))
    return files, blocked_names, total


def _scan_secrets(files):
    hits = []
    for rel, p, size in files:
        if size == 0 or size > MAX_TEXT_SCAN:
            continue
        try:
            data = p.read_bytes()
        except OSError:
            raise PublisherError(f"Could not read project file during secret scan: {rel}") from None
        if b"\x00" in data[:4096]:
            continue
        for pattern in SECRET_PATTERNS:
            if pattern.search(data):
                hits.append(rel)
                break
    return hits


def _manifest(project):
    files, excluded, total = _iter_files(project)
    hits = _scan_secrets(files)
    if hits:
        raise PublisherError("Credential-like content was detected; move it outside the project or add a safe placeholder before publishing: " + ", ".join(hits[:8]))
    entries = []
    for rel, p, size in files:
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        entries.append({"path": rel, "size": size, "sha256": digest})
    payload = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()
    return entries, excluded, total, hashlib.sha256(payload).hexdigest()


def _plans_dir():
    root = get_workspace_root() / "jarvis_outputs" / "github_publish"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    tmp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    with open(tmp, "xb") as f:
        f.write(encoded); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


def _load_plan(plan_id):
    if not isinstance(plan_id, str) or not _PLAN.fullmatch(plan_id):
        raise PublisherError("Use the exact plan_id returned by prepare_publish.")
    path = _plans_dir() / plan_id
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise PublisherError("The publish plan could not be read.") from None
    return data, path, hashlib.sha256(path.read_bytes()).hexdigest()


def _git_info(git, project):
    is_repo = (project / ".git").exists()
    if not is_repo:
        return {"is_git_repo": False, "branch": None, "head": None, "origin": None, "dirty": None}
    _, branch = _run(git, ["branch", "--show-current"], cwd=project)
    rc, head = _run(git, ["rev-parse", "HEAD"], cwd=project, check=False)
    rc2, origin = _run(git, ["remote", "get-url", "origin"], cwd=project, check=False)
    _, status = _run(git, ["status", "--porcelain=v1"], cwd=project)
    return {"is_git_repo": True, "branch": branch or None, "head": head if rc == 0 else None,
            "origin": origin if rc2 == 0 else None, "dirty": bool(status)}


def _origin_repo(url):
    if not url:
        return None
    value = url.strip()
    m = re.fullmatch(r"git@github\.com:([^/]+)/(.+?)(?:\.git)?", value)
    if m:
        return f"{m.group(1)}/{m.group(2).removesuffix('.git')}"
    try:
        u = urlparse(value)
    except ValueError:
        return None
    if u.hostname and u.hostname.lower() == "github.com":
        path = u.path.strip("/").removesuffix(".git")
        parts = path.split("/")
        if len(parts) == 2:
            return "/".join(parts)
    return None


def _repo_exists(gh, repo):
    rc, out = _run(gh, ["repo", "view", repo, "--json", "nameWithOwner,visibility", "--jq", ".nameWithOwner+\"|\"+.visibility"], check=False)
    return rc == 0, out


def _inspect(project_arg):
    project = _project_path(project_arg)
    git, gh = _resolve_external("git"), _resolve_external("gh")
    files, excluded, total = _iter_files(project)
    hits = _scan_secrets(files)
    info = _git_info(git, project) if git else {"is_git_repo": (project/".git").exists()}
    return done("github_publisher", operation="inspect_project", project=project.relative_to(get_workspace_root()).as_posix(),
                files=len(files), bytes=total, excluded_sensitive_names=len(excluded), credential_like_hits=len(hits),
                git_available=bool(git), gh_available=bool(gh), is_git_repo=info.get("is_git_repo"),
                current_branch=info.get("branch"), has_origin=bool(info.get("origin")))


def _prepare(params):
    git, gh = _resolve_external("git"), _resolve_external("gh")
    if not git or not gh:
        raise PublisherError("Both external git and gh executables are required. Install them and run gh auth login in PowerShell.")
    account = _gh_account(gh)
    project = _project_path(params.get("project"))
    repo = _repo_target(params.get("repo"), account)
    visibility = params.get("visibility", "private")
    if visibility not in {"private", "public"}:
        raise PublisherError("visibility must be private or public.")
    commit_message = _clean_text(params.get("commit_message"), "commit_message", 200)
    description = "" if params.get("description") is None else _clean_text(params.get("description"), "description", 300)
    info = _git_info(git, project)
    branch = params.get("branch") or info.get("branch") or "main"
    branch = _branch(branch)
    if info.get("branch") and branch != info["branch"]:
        raise PublisherError("For an existing Git repository, v1 publishes only the currently checked-out branch.")
    origin_repo = _origin_repo(info.get("origin"))
    if info.get("origin") and not origin_repo:
        raise PublisherError("Existing origin is not a normal GitHub.com repository; automatic publishing will not replace it.")
    if origin_repo and origin_repo.casefold() != repo.casefold():
        raise PublisherError(f"Project origin already points to {origin_repo}; automatic publishing will not replace it with {repo}.")
    exists, repo_meta = _repo_exists(gh, repo)
    if exists and not origin_repo:
        raise PublisherError("The target GitHub repository already exists but this project is not linked to it. Link/review it manually before automatic publishing.")
    entries, excluded, total, manifest_hash = _manifest(project)
    plan_id = "publish-plan-" + uuid.uuid4().hex + ".json"
    preview_id = plan_id.replace(".json", ".md")
    rel_project = project.relative_to(get_workspace_root()).as_posix()
    plan = {
        "schema_version": 1, "created_utc": _stamp(), "project": rel_project, "repo": repo,
        "account": account, "visibility": visibility, "branch": branch, "commit_message": commit_message,
        "description": description, "manifest_sha256": manifest_hash, "file_count": len(entries), "total_bytes": total,
        "excluded_sensitive_names": excluded[:100], "git_before": info, "remote_exists": exists,
        "preview": f"jarvis_outputs/github_publish/{preview_id}", "attempted": False, "receipt": None,
    }
    path = _plans_dir() / plan_id
    preview = _plans_dir() / preview_id
    text = ["# Mark GitHub publication review", "", f"- Project: `{rel_project}`", f"- GitHub: `{repo}`",
            f"- Visibility: `{visibility}`", f"- Branch: `{branch}`", f"- Files: `{len(entries)}`", f"- Bytes: `{total}`",
            f"- Commit: `{commit_message}`", f"- Remote already linked: `{bool(origin_repo)}`", f"- GitHub repo already exists: `{exists}`", ""]
    if excluded:
        text += ["## Sensitive-name files excluded from publication scan", ""] + [f"- `{x}`" for x in excluded[:100]] + [""]
    text += ["## Safety", "", "No force-push, deletion, merge or arbitrary shell command is permitted.",
             "The project snapshot is re-hashed after approval; changed files invalidate this plan."]
    preview.write_text("\n".join(text), encoding="utf-8")
    plan["preview_sha256"] = hashlib.sha256(preview.read_bytes()).hexdigest()
    _atomic_json(path, plan)
    return done("github_publisher", operation="prepare_publish", plan_id=plan_id, preview=plan["preview"], repo=repo,
                project=rel_project, branch=branch, files=len(entries), bytes=total, remote_exists=exists,
                next_step="Review the preview, then call publish with this exact plan_id to request HUD approval.")


def _ensure_local_excludes(project):
    info = project / ".git" / "info"
    info.mkdir(parents=True, exist_ok=True)
    path = info / "exclude"
    existing = path.read_text(encoding="utf-8", errors="ignore") if path.exists() else ""
    marker = "# Mark GitHub Publisher local safety excludes"
    if marker in existing:
        return
    lines = ["", marker, ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "api_keys.json", "credentials.json",
             "token.json", "tokens.json", "service_account.json", "node_modules/", "__pycache__/", ".venv/", "venv/", "env/", "dist/", "build/", "target/"]
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def _publish_approved(plan_id, expected_hash):
    attempted_push = False
    try:
        plan, path, current_hash = _load_plan(plan_id)
        if current_hash != expected_hash:
            raise PublisherError("Publish plan changed after approval.")
        if plan.get("attempted"):
            return unverified("github_publisher", "This plan already has a recorded publication attempt; use check_publish instead of retrying.", plan_id=plan_id)
        git, gh = _resolve_external("git"), _resolve_external("gh")
        if not git or not gh:
            raise PublisherError("git or gh is no longer available.")
        if _gh_account(gh) != plan["account"]:
            raise PublisherError("The active GitHub account changed after preparation.")
        project = _project_path(plan["project"])
        _, _, _, manifest_hash = _manifest(project)
        if manifest_hash != plan["manifest_sha256"]:
            raise PublisherError("Project files changed after the reviewed plan was prepared. Prepare a new plan.")
        info = _git_info(git, project)
        origin_repo = _origin_repo(info.get("origin"))
        if info.get("origin") and (not origin_repo or origin_repo.casefold() != plan["repo"].casefold()):
            raise PublisherError("Project origin changed after preparation.")
        exists, _ = _repo_exists(gh, plan["repo"])
        if exists and not origin_repo:
            raise PublisherError("Target repository now exists but this local project is not linked to it; nothing was pushed.")
        if not info.get("is_git_repo"):
            _run(git, ["init", "-b", plan["branch"]], cwd=project)
        _ensure_local_excludes(project)
        _run(git, ["add", "-A"], cwd=project, timeout=60)
        _, staged = _run(git, ["diff", "--cached", "--name-only"], cwd=project)
        if staged:
            _run(git, ["commit", "-m", plan["commit_message"]], cwd=project, timeout=60)
        rc, head = _run(git, ["rev-parse", "HEAD"], cwd=project, check=False)
        if rc != 0 or not re.fullmatch(r"[0-9a-f]{40,64}", head):
            raise PublisherError("No local commit is available to publish. Configure Git user.name/user.email and prepare a new plan.")
        if not origin_repo:
            args = ["repo", "create", plan["repo"], f"--{plan['visibility']}", "--source", str(project), "--remote", "origin"]
            if plan.get("description"):
                args += ["--description", plan["description"]]
            _run(gh, args, timeout=60)
        plan["attempted"] = True
        plan["attempt_utc"] = _stamp()
        _atomic_json(path, plan)
        attempted_push = True
        _run(git, ["push", "--set-upstream", "origin", plan["branch"]], cwd=project, timeout=PUSH_TIMEOUT)
        rc, remote_head = _run(git, ["ls-remote", "--heads", "origin", f"refs/heads/{plan['branch']}"], cwd=project, check=False)
        observed = remote_head.split()[0] if rc == 0 and remote_head else ""
        if observed != head:
            plan["receipt"] = {"state": "unverified", "local_head": head, "observed_remote_head": observed or None, "checked_utc": _stamp()}
            _atomic_json(path, plan)
            return unverified("github_publisher", "Push returned but the exact remote branch commit could not be verified. Inspect GitHub before retrying.", plan_id=plan_id, repo=plan["repo"], branch=plan["branch"])
        plan["receipt"] = {"state": "verified", "commit": head, "checked_utc": _stamp(), "url": "https://github.com/" + plan["repo"]}
        _atomic_json(path, plan)
        return done("github_publisher", operation="publish", plan_id=plan_id, repo=plan["repo"], branch=plan["branch"], commit=head, verified=True, url=plan["receipt"]["url"])
    except Exception:
        if attempted_push:
            return unverified("github_publisher", "A publication attempt started but its final GitHub state was not verified. Use check_publish or inspect GitHub; do not retry blindly.", plan_id=plan_id)
        return failed("github_publisher", "Publication preflight failed or the reviewed project changed. Nothing was intentionally pushed; prepare a fresh plan after checking the project/account/remote.")


def _request_publish(plan_id):
    plan, _, fingerprint = _load_plan(plan_id)
    if plan.get("attempted"):
        return unverified("github_publisher", "This plan already has a publication attempt. Use check_publish; no duplicate push was requested.", plan_id=plan_id)
    if confirm.pending_title():
        return ask("github_publisher", "Confirm or cancel the existing HUD request before publishing this project.")
    detail = f"Review first: {plan['preview']}\nPublish {plan['project']} -> {plan['repo']} [{plan['branch']}]"
    if len(detail) > 300:
        detail = detail[:297] + "..."
    return confirm.request("github-publish-" + plan_id[13:25], "Publish reviewed project to GitHub", detail,
                           lambda: _publish_approved(plan_id, fingerprint))


def _check(plan_id):
    plan, _, _ = _load_plan(plan_id)
    if not plan.get("attempted"):
        return done("github_publisher", operation="check_publish", plan_id=plan_id, state="not_attempted")
    git = _resolve_external("git")
    project = _project_path(plan["project"])
    if not git:
        return unverified("github_publisher", "git is unavailable, so the remote commit could not be checked.", plan_id=plan_id)
    rc, local = _run(git, ["rev-parse", "HEAD"], cwd=project, check=False)
    rc2, remote = _run(git, ["ls-remote", "--heads", "origin", f"refs/heads/{plan['branch']}"], cwd=project, check=False)
    observed = remote.split()[0] if rc2 == 0 and remote else ""
    if rc == 0 and local and observed == local:
        return done("github_publisher", operation="check_publish", plan_id=plan_id, state="verified", repo=plan["repo"], branch=plan["branch"], commit=local, url="https://github.com/" + plan["repo"])
    return unverified("github_publisher", "The current local HEAD and remote branch were not observed as the same commit.", plan_id=plan_id, repo=plan["repo"], branch=plan["branch"])


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            raise PublisherError("Provide github_publisher parameters as an object.")
        action = parameters.get("action")
        allowed = {
            "doctor": {"action"}, "status": {"action"}, "inspect_project": {"action", "project"},
            "prepare_publish": {"action", "project", "repo", "visibility", "branch", "commit_message", "description"},
            "read_plan": {"action", "plan_id"}, "publish": {"action", "plan_id"}, "check_publish": {"action", "plan_id"},
        }
        if action not in allowed or set(parameters) - allowed[action]:
            raise PublisherError("Use a documented github_publisher action and only its declared fields.")
        if action == "doctor":
            git, gh = _resolve_external("git"), _resolve_external("gh")
            return done("github_publisher", operation="doctor", git_available=bool(git), gh_available=bool(gh), workspace=str(get_workspace_root()))
        if action == "status":
            gh = _resolve_external("gh")
            if not gh:
                raise PublisherError("GitHub CLI is not available on PATH.")
            return done("github_publisher", operation="status", account=_gh_account(gh))
        if action == "inspect_project":
            return _inspect(parameters.get("project"))
        if action == "prepare_publish":
            required = {"project", "repo", "commit_message"}
            if any(not parameters.get(k) for k in required):
                raise PublisherError("prepare_publish requires project, repo and commit_message.")
            return _prepare(parameters)
        if action == "read_plan":
            plan, _, _ = _load_plan(parameters.get("plan_id"))
            return done("github_publisher", operation="read_plan", plan_id=parameters.get("plan_id"), project=plan["project"], repo=plan["repo"], branch=plan["branch"], visibility=plan["visibility"], files=plan["file_count"], bytes=plan["total_bytes"], preview=plan["preview"], attempted=plan.get("attempted", False), receipt_state=(plan.get("receipt") or {}).get("state"))
        if action == "publish":
            return _request_publish(parameters.get("plan_id"))
        if action == "check_publish":
            return _check(parameters.get("plan_id"))
        raise PublisherError("Unknown action.")
    except PublisherError as exc:
        return failed("github_publisher", str(exc))
    except Exception:
        return failed("github_publisher", "The publisher could not complete the request; inspect the local project and Git/GitHub setup before retrying.")


TOOL["handler"] = run

"""Read repository state with a fixed, bounded set of local Git commands.

Supports ordinary, non-bare checkouts beneath the workspace configured in the
Plugin Manager. It never fetches, executes project code, changes Git state, or
accepts arbitrary command-line arguments. Git itself must be installed.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import threading

from core import outcome
from features._workspace import WORKSPACE_SETTINGS, get_workspace_root, resolve_workspace_path

FEATURE_SETTINGS = WORKSPACE_SETTINGS
TOOL = {
    "name": "repo_inspector",
    "description": (
        "Inspect a local Git repository inside the configured workspace: overview, "
        "working-tree status, recent commits, or a diff summary. Use a repository "
        "path relative to that workspace. Reads only; no code execution or network."
    ),
    "tier": "extra",
    "brief": "Read local Git status, recent commits, and diff statistics.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "enum": ["overview", "status", "log", "diff"]},
            "repository": {"type": "STRING", "description": "Relative repository path; '.' for the workspace itself."},
            "count": {"type": "INTEGER", "description": "Recent commit count, from 1 to 20; default 5."},
            "staged": {"type": "BOOLEAN", "description": "For diff only: inspect staged changes; default false."},
        },
        "required": ["action", "repository"],
    },
}

_TIMEOUT = 8.0
_MAX_OUTPUT = 20_000
_MAX_CONFIG = 64_000
_ACTIONS = {"overview", "status", "log", "diff"}


class _GitFailure(Exception):
    """Separate a readable failure description from untrusted Git diagnostics."""

    def __init__(self, message: str, detail: str = ""):
        super().__init__(message)
        self.detail = detail


def _inside(path: Path, root: Path) -> Path:
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(root):
        raise ValueError("Repository metadata points outside the configured workspace.")
    return resolved


def _repository_metadata(repo: Path, root: Path) -> Path:
    """Do not let Git discover a parent repository or follow indirect stores."""
    dotgit = repo / ".git"
    if not dotgit.is_dir():
        if dotgit.is_file():
            raise ValueError("Linked worktrees and indirect .git files are not supported; use a normal local clone.")
        raise ValueError("Select the root of a normal Git checkout containing a .git directory.")
    gitdir = _inside(dotgit, root)
    if (gitdir / "commondir").exists():
        raise ValueError("Shared Git directories are not supported; use a normal local clone.")
    for name in ("HEAD", "config", "config.worktree", "objects", "refs", "index", "packed-refs", "info"):
        entry = gitdir / name
        if entry.exists() or entry.is_symlink():
            _inside(entry, root)
    alternate = gitdir / "objects" / "info" / "alternates"
    if alternate.exists() or alternate.is_symlink():
        alternate = _inside(alternate, root)
        if alternate.stat().st_size:
            raise ValueError("Repositories with alternate object stores are not supported.")
    for name in ("config", "config.worktree"):
        config = gitdir / name
        if not config.exists():
            continue
        if not config.is_file() or config.stat().st_size > _MAX_CONFIG:
            raise ValueError("Repository configuration is not a supported small regular file.")
        with config.open("rb") as source:
            data = source.read(_MAX_CONFIG + 1)
        if len(data) > _MAX_CONFIG:
            raise ValueError("Repository configuration exceeds the size limit.")
        text = data.decode("utf-8", errors="replace")
        if re.search(r"(?im)^\s*\[\s*include(?:if)?\b", text):
            raise ValueError("Repository config includes are not supported by this scoped reader.")
        if re.search(r"(?im)^\s*(?:partialclone|promisor)\s*=", text):
            raise ValueError("Partial/promisor clones are not supported; use a complete local clone.")
        if re.search(r"(?im)^\s*worktree\s*=", text):
            raise ValueError("Repository worktree overrides are not supported; use a normal local clone.")
    return gitdir


def _environment() -> dict[str, str]:
    # Ignore inherited Git overrides, including injected config, alternate
    # object directories, an executable helper path, and another work tree.
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_ATTR_NOSYSTEM": "1",
        "GIT_LFS_SKIP_SMUDGE": "1",
        "LC_ALL": "C",
    })
    return env


def _git(executable: str, repo: Path, gitdir: Path, args: list[str]) -> str:
    command = [executable, "--no-pager", "--literal-pathspecs", "--no-optional-locks"]
    for setting in (
        "core.fsmonitor=false", f"core.hooksPath={os.devnull}",
        f"core.attributesFile={os.devnull}", "core.untrackedCache=false",
        "core.quotePath=true", "color.ui=false", "diff.external=",
        "diff.ignoreSubmodules=all", "submodule.recurse=false", "protocol.allow=never",
    ):
        command.extend(["-c", setting])
    command.extend([f"--git-dir={gitdir}", *args])
    process = subprocess.Popen(
        command, cwd=str(repo), env=_environment(), stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, shell=False,
    )
    data = bytearray()
    overflow = threading.Event()
    read_error = threading.Event()

    def drain() -> None:
        try:
            assert process.stdout is not None
            while True:
                chunk = process.stdout.read(4096)
                if not chunk:
                    break
                remaining = _MAX_OUTPUT - len(data)
                data.extend(chunk[:remaining])
                if len(chunk) > remaining:
                    overflow.set()
                    try:
                        process.kill()
                    except OSError:
                        pass
                    break
        except OSError:
            read_error.set()

    reader = threading.Thread(target=drain, name="repo-inspector-output", daemon=True)
    reader.start()
    timed_out = False
    try:
        process.wait(timeout=_TIMEOUT)
    except subprocess.TimeoutExpired:
        timed_out = True
        process.kill()
        process.wait()
    finally:
        reader.join(timeout=1.0)
        if process.stdout is not None and not reader.is_alive():
            process.stdout.close()
    if timed_out:
        raise _GitFailure("The local Git read timed out; no repository changes were made.")
    if overflow.is_set():
        raise _GitFailure("Git output exceeded the limit; select a smaller repository or fewer commits.")
    if read_error.is_set() or reader.is_alive():
        raise _GitFailure("The local Git output could not be read completely.")
    text = data.decode("utf-8", errors="replace").strip()
    if process.returncode:
        raise _GitFailure("Git could not complete this read. Review the diagnostic data.", text[:1500])
    return text


def run(parameters: dict, player=None, session_memory=None) -> str:
    """Read a selected repository; all repository-derived text stays untrusted."""
    try:
        if not isinstance(parameters, dict):
            raise ValueError("Parameters must be an object.")
        if set(parameters) - {"action", "repository", "count", "staged"}:
            raise ValueError("Only action, repository, count, and staged are supported.")
        action = parameters.get("action", "overview")
        if not isinstance(action, str) or action not in _ACTIONS:
            raise ValueError("Choose overview, status, log, or diff.")
        repository = parameters.get("repository")
        if repository is None or repository == "":
            return outcome.ask("repo_inspector", "Which repository path inside the configured workspace should I inspect?")
        if not isinstance(repository, str):
            raise ValueError("Repository must be a relative path string.")
        count = parameters.get("count", 5)
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 20:
            raise ValueError("Commit count must be an integer from 1 to 20.")
        staged = parameters.get("staged", False)
        if not isinstance(staged, bool):
            raise ValueError("Staged must be true or false.")
        root = get_workspace_root()
        repo = resolve_workspace_path(repository, directory=True)
        gitdir = _repository_metadata(repo, root)
        executable = shutil.which("git")
        if not executable:
            return outcome.failed("repo_inspector", "Git is not installed or is not on PATH.")

        def read(*args: str) -> str:
            return _git(executable, repo, gitdir, list(args))

        if read("rev-parse", "--is-bare-repository") != "false":
            raise ValueError("Bare repositories are not supported; select a working checkout.")
        toplevel = Path(read("rev-parse", "--show-toplevel")).resolve(strict=True)
        if toplevel != repo or not toplevel.is_relative_to(root):
            raise ValueError("The selected path is not this repository's workspace root.")
        if action in {"overview", "status"}:
            result = read("status", "--porcelain=v1", "--branch", "--untracked-files=normal", "--ignore-submodules=all")
            result = "Status (XY = index/worktree; ?? = untracked):\n" + (result or "Clean working tree.")
            if action == "overview":
                branches = read("for-each-ref", "--count=20", "--format=%(refname:short)", "refs/heads/")
                result += "\n\nLocal branches (up to 20):\n" + (branches or "No commits/branches yet.")
        elif action == "log":
            refs = read("for-each-ref", "--count=1", "--format=%(objectname)", "refs/heads/")
            with (gitdir / "HEAD").open("rb") as source:
                head = source.read(512).decode("utf-8", errors="replace").strip()
            if not refs and head.startswith("ref:"):
                result = "No local commits yet (unborn branch)."
            else:
                result = read("log", f"--max-count={count}", "--format=%h %cs %s", "--no-decorate", "--no-show-signature", "--date-order", "HEAD", "--")
        else:
            args = ["diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules=all", "--stat=100,70,30"]
            if staged:
                args.append("--cached")
            result = read(*args, "--") or "No changes in the selected diff."
            result += "\nDiff statistics exclude untracked files."
        payload = f"Repository: {repo.relative_to(root).as_posix()}\n{result}"
        return outcome.done("repo_inspector", operation=action, read_only=True) + "\n" + outcome.untrusted("repository", payload)
    except _GitFailure as exc:
        answer = outcome.failed("repo_inspector", str(exc))
        return answer + ("\n" + outcome.untrusted("git_diagnostic", exc.detail) if exc.detail else "")
    except (ValueError, OSError, RuntimeError) as exc:
        # Paths and diagnostics can contain repository-controlled text. Keep
        # even validation messages inside the same data boundary.
        return outcome.failed("repo_inspector", "Repository inspection was not completed.") + "\n" + outcome.untrusted("repository_error", str(exc)[:1500])


TOOL["handler"] = run

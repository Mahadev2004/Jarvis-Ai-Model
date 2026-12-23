"""GitHub reads and reviewed draft-PR publication through the official gh CLI.

No token arguments, token-store reads, generic commands, local Git operations,
pushes, merges or deletions. Publication is reachable only through core.confirm.
CLI/API references and operating limits are documented in docs/GITHUB_CONNECT.md.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timezone
from urllib.parse import quote, urlencode

from core import confirm
from core.outcome import ask, done, failed, untrusted, unverified
from features._lab_common import output_directory, relative_output, save_artifact
from features._workspace import WORKSPACE_SETTINGS, get_workspace_root, integer_arg, read_utf8_file, resolve_workspace_path


FEATURE_SETTINGS = WORKSPACE_SETTINGS
TOOL = {
    "name": "github_connect",
    "description": (
        "Use the official GitHub CLI on THIS computer for GitHub.com account status, "
        "repository metadata, issue/PR list and view, and reviewed draft pull requests. "
        "doctor is offline; status checks the active authenticated account. prepare_pr "
        "saves a complete local preview for existing base/head branches in one repository. "
        "publish_pr requires that saved draft_id and actual human confirmation on Mark's HUD; "
        "it rechecks account, preview and branch commits before one draft-PR creation attempt. "
        "check_publication only reads GitHub to reconcile an uncertain attempt. Never push, "
        "merge, delete, post comments, accept tokens, or run arbitrary commands. Laptop "
        "authentication must be set up there with gh auth login. Use repo_inspector for local Git."
    ),
    "brief": "Read GitHub issues/PRs and prepare a draft PR for explicit HUD approval.",
    "tier": "extra",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "enum": ["doctor", "status", "repo_info", "list_issues", "view_issue", "list_prs", "view_pr", "prepare_pr", "read_draft", "publish_pr", "check_publication"]},
        "repo": {"type": "STRING", "description": "Explicit GitHub.com OWNER/REPO; no URL, hostname or local path."},
        "number": {"type": "INTEGER", "description": "Positive issue/PR number for view actions."},
        "state": {"type": "STRING", "enum": ["open", "closed", "merged", "all"], "description": "List filter; merged applies only to PRs. Default open."},
        "limit": {"type": "INTEGER", "description": "List results, 1–20; default 10. This is a bounded sample, not a full repository audit."},
        "base": {"type": "STRING", "description": "Existing target branch in repo; conservative ASCII Git branch syntax, at most 200 characters."},
        "head": {"type": "STRING", "description": "Existing source branch in the SAME repo; already pushed by the user. No fork/owner prefix."},
        "title": {"type": "STRING", "description": "Complete PR title, 1–200 characters."},
        "body": {"type": "STRING", "description": "Complete reviewed PR description, 1–20000 characters and at most 64 KiB UTF-8."},
        "draft_id": {"type": "STRING", "description": "Exact pr-draft-<hex>.json identifier returned by prepare_pr; not an arbitrary path."},
    }, "required": ["action"]},
}

API_VERSION = "2026-03-10"
WINDOWS = os.name == "nt"
CLI_TIMEOUT = 20.0
OPERATION_SECONDS = 55.0
MAX_CLI_BYTES = 2 * 1024 * 1024
MAX_STDERR_BYTES = 16 * 1024
MAX_DRAFT_BYTES = 128 * 1024
MAX_BODY_CHARS = 20_000
MAX_READ_BODY = 12_000
_DRAFT = re.compile(r"pr-draft-[0-9a-f]{32}\.json\Z")
_PREVIEW = re.compile(r"jarvis_outputs/github_drafts/pr-review-[0-9a-f]{32}\.md\Z")
_SHA = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?\Z")
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}\+00:00\Z")
_ISSUE_FIELDS = "number,title,state,url,author,updatedAt"
_PR_FIELDS = _ISSUE_FIELDS + ",isDraft,baseRefName,headRefName"
_PLAN_KEYS = {"schema_version", "created_utc", "repo", "account", "visibility", "base", "head", "base_sha", "head_sha", "title", "body", "compare", "intent", "preview_path", "preview_sha256"}


class GitHubError(ValueError):
    """Only fixed, credential-free diagnostics are exposed."""


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _string(value, name, maximum, *, multiline=False):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise GitHubError(f"{name} must contain 1–{maximum} characters.")
    controls = "\n\r\t" if multiline else ""
    if any((ord(c) < 32 and c not in controls) or 127 <= ord(c) <= 159
           or 0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise GitHubError(f"{name} contains unsupported control characters.")
    return value.strip()


def _repo(value) -> str:
    value = _string(value, "repo", 141)
    parts = value.split("/")
    if (len(parts) != 2 or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", parts[0])
            or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", parts[1])
            or parts[1] in {".", ".."} or parts[1].lower().endswith(".git")):
        raise GitHubError("repo must be an explicit GitHub.com OWNER/REPO without URL, hostname or .git suffix.")
    return value


def _branch(value) -> str:
    value = _string(value, "Branch", 200)
    if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]*", value)
            or ".." in value or "//" in value or value.endswith(("/", "."))
            or value == "HEAD" or value.startswith("refs/")
            or any(part.startswith(".") or part.endswith(".lock") for part in value.split("/"))):
        raise GitHubError("Use a short ASCII branch name without traversal, owner prefixes or Git revision expressions.")
    return value


def _body(value) -> str:
    value = _string(value, "PR body", MAX_BODY_CHARS, multiline=True)
    if len(value.encode("utf-8")) > 64 * 1024:
        raise GitHubError("The PR body exceeds 64 KiB UTF-8.")
    return value


def _object(value, keys, label):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise GitHubError(f"Invalid {label} schema.")
    return value


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise GitHubError("Duplicate JSON fields are not supported.")
        result[key] = value
    return result


def _json(text):
    try:
        return json.loads(text, object_pairs_hook=_pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, TypeError, RecursionError):
        raise GitHubError("Received malformed or unsupported JSON; no result was inferred.") from None


def _encode(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _environment():
    # Authentication remains entirely gh's responsibility. Never inspect, copy
    # into arguments, log or persist the values of its credential variables.
    remove = {"GH_DEBUG", "DEBUG", "GH_FORCE_TTY", "GH_REPO", "GH_HOST", "GH_PATH", "GH_PAGER", "PAGER"}
    env = {key: value for key, value in os.environ.items()
           if key.upper() not in remove and not key.upper().startswith("GIT_")}
    env.update({"GH_HOST": "github.com", "GH_PROMPT_DISABLED": "1", "GH_PAGER": "", "PAGER": "",
                "GH_NO_UPDATE_NOTIFIER": "1", "GH_NO_EXTENSION_UPDATE_NOTIFIER": "1",
                "GH_TELEMETRY": "0", "DO_NOT_TRACK": "1", "NO_COLOR": "1", "CLICOLOR": "0",
                "CLICOLOR_FORCE": "0", "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_SYSTEM": os.devnull, "GIT_CONFIG_GLOBAL": os.devnull, "LC_ALL": "C"})
    return env


def _resolve_gh() -> Path | None:
    """Select an external CLI without Windows' implicit cwd/batch lookup.

    Official Windows installations provide gh.exe. A .cmd/.bat wrapper can
    invoke a shell despite Popen(shell=False), so wrappers are never selected.
    Relative/empty PATH entries and executables inside mutable task folders are
    excluded. The installed CLI and the user's absolute PATH remain trusted.
    """
    excluded = [Path(__file__).resolve().parents[1]]
    cwd = Path.cwd().resolve()
    if cwd != Path(cwd.anchor):
        excluded.append(cwd)
    try:
        excluded.append(get_workspace_root())
    except (ValueError, OSError, RuntimeError):
        pass  # Offline doctor and reads do not require a configured workspace.

    def blocked(path):
        return any(path == root or path.is_relative_to(root) for root in excluded)

    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry:
            continue
        folder = Path(entry)
        if not folder.is_absolute() or blocked(folder):
            continue
        try:
            folder = folder.resolve(strict=True)
            if not folder.is_dir() or blocked(folder):
                continue
            candidate = folder / ("gh.exe" if WINDOWS else "gh")
            executable = candidate.resolve(strict=True)
            if (blocked(executable) or not executable.is_file()
                    or executable.suffix.lower() in {".bat", ".cmd", ".ps1", ".py", ".sh"}
                    or (WINDOWS and executable.suffix.lower() != ".exe")
                    or (not WINDOWS and not os.access(executable, os.X_OK))):
                continue
            return executable
        except (OSError, ValueError, RuntimeError):
            continue
    return None


def _gh(args: list[str], *, body: bytes | None = None, deadline=None) -> str:
    executable = _resolve_gh()
    if not executable:
        raise GitHubError("An external GitHub CLI was not found on this computer's absolute PATH. Install gh outside Mark/workspace folders (native gh.exe on Windows), then run gh auth login --hostname github.com in the laptop terminal.")
    timeout = CLI_TIMEOUT if deadline is None else min(CLI_TIMEOUT, deadline - time.monotonic())
    if timeout <= 0:
        raise GitHubError("The GitHub operation reached its time limit.")
    with tempfile.TemporaryDirectory(prefix="mark-github-") as cwd, tempfile.TemporaryFile() as request:
        if body is not None:
            request.write(body)
            request.seek(0)
        env = _environment()
        env["GIT_CEILING_DIRECTORIES"] = cwd
        try:
            process = subprocess.Popen([str(executable), *args], cwd=cwd, env=env,
                                       stdin=request if body is not None else subprocess.DEVNULL,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False)
        except OSError:
            raise GitHubError("GitHub CLI could not start on this computer.") from None
        output, errors = bytearray(), bytearray()
        overflow, broken = threading.Event(), threading.Event()

        def drain(stream, target, maximum):
            try:
                while True:
                    chunk = stream.read(4096)
                    if not chunk:
                        break
                    remaining = maximum - len(target)
                    target.extend(chunk[:remaining])
                    if len(chunk) > remaining:
                        overflow.set()
                        try:
                            process.kill()
                        except OSError:
                            pass
                        break
            except (OSError, ValueError):
                broken.set()

        readers = [threading.Thread(target=drain, args=(process.stdout, output, MAX_CLI_BYTES), daemon=True),
                   threading.Thread(target=drain, args=(process.stderr, errors, MAX_STDERR_BYTES), daemon=True)]
        for reader in readers:
            reader.start()
        timed_out = False
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            process.kill()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass
        finally:
            for reader in readers:
                reader.join(timeout=1)
            for reader, stream in zip(readers, (process.stdout, process.stderr)):
                if not reader.is_alive():
                    stream.close()
        if timed_out:
            raise GitHubError("GitHub CLI timed out. A publication attempt, if started, has an unknown outcome; use check_publication instead of retrying.")
        if overflow.is_set() or broken.is_set() or any(reader.is_alive() for reader in readers):
            raise GitHubError("GitHub CLI output exceeded its limit or could not be read completely.")
        if process.returncode:
            if process.returncode == 4:
                raise GitHubError("GitHub CLI requires authentication on this computer. Run gh auth login --hostname github.com in the laptop terminal.")
            # Never return raw stderr: CLI diagnostics or debug output may carry
            # credentials, private URLs or the submitted PR body.
            raise GitHubError("GitHub CLI could not complete the request. Check network access, gh auth status --hostname github.com, repository permissions and branch names on this computer.")
        try:
            return output.decode("utf-8")
        except UnicodeError:
            raise GitHubError("GitHub CLI returned unsupported non-UTF-8 output.") from None


def _api(endpoint: str, *, payload=None, deadline=None, jq=None):
    args = ["api", "--hostname", "github.com", "--method", "POST" if payload is not None else "GET",
            "--header", "Accept: application/vnd.github+json", "--header", "X-GitHub-Api-Version: " + API_VERSION,
            endpoint]
    if jq is not None:
        args.extend(["--jq", jq])
    if payload is not None:
        args.extend(["--input", "-"])
    return _json(_gh(args, body=_encode(payload) if payload is not None else None, deadline=deadline))


def _account(*, deadline=None) -> dict:
    value = _api("user", deadline=deadline, jq="{login,id}")
    if (not isinstance(value, dict) or type(value.get("id")) is not int or value["id"] < 1
            or not isinstance(value.get("login"), str) or not re.fullmatch(r"[A-Za-z0-9-]{1,39}", value["login"])):
        raise GitHubError("GitHub did not return a usable authenticated user identity.")
    return {"id": value["id"], "login": value["login"]}


def _repo_info(repo, *, deadline=None):
    fields = "nameWithOwner,url,description,visibility,isArchived,isFork,defaultBranchRef,viewerPermission"
    value = _json(_gh(["repo", "view", "github.com/" + repo, "--json", fields], deadline=deadline))
    if (not isinstance(value, dict) or not isinstance(value.get("nameWithOwner"), str)
            or value["nameWithOwner"].casefold() != repo.casefold()
            or not isinstance(value.get("url"), str)
            or value["url"].casefold() != ("https://github.com/" + repo).casefold()
            or value.get("visibility") not in {"PUBLIC", "PRIVATE", "INTERNAL"}
            or type(value.get("isArchived")) is not bool or type(value.get("isFork")) is not bool):
        raise GitHubError("Repository metadata did not match the requested GitHub repository; use its current canonical OWNER/REPO.")
    description = value.get("description") or ""
    if not isinstance(description, str):
        raise GitHubError("GitHub returned malformed repository metadata.")
    branch = value.get("defaultBranchRef")
    return {"repo": value["nameWithOwner"], "url": value["url"], "description": description[:1000],
            "description_truncated": len(description) > 1000, "visibility": value["visibility"],
            "archived": value["isArchived"], "fork": value["isFork"],
            "default_branch": branch.get("name") if isinstance(branch, dict) else None,
            "viewer_permission_as_reported": value.get("viewerPermission")}


def _reference(repo, branch, *, deadline=None):
    result = _api(f"repos/{repo}/git/ref/heads/" + quote(branch, safe=""), deadline=deadline)
    obj = result.get("object", {}) if isinstance(result, dict) else {}
    if (not isinstance(result, dict) or result.get("ref") != "refs/heads/" + branch
            or not isinstance(obj, dict) or obj.get("type") != "commit"
            or not isinstance(obj.get("sha"), str) or not _SHA.fullmatch(obj["sha"])):
        raise GitHubError("The exact remote branch was not returned as a commit reference.")
    return obj["sha"]


def _pr_url(repo, number):
    return f"https://github.com/{repo}/pull/{number}"


def _remote_item(value, repo, kind, *, full=False):
    if not isinstance(value, dict) or type(value.get("number")) is not int or value["number"] < 1:
        raise GitHubError("GitHub returned an invalid issue/PR identifier.")
    path = "pull" if kind == "pr" else "issues"
    expected = f"https://github.com/{repo}/{path}/{value['number']}"
    if not isinstance(value.get("url"), str) or value["url"].casefold() != expected.casefold():
        raise GitHubError("GitHub returned an issue/PR URL outside the requested repository.")
    if value.get("state") not in {"OPEN", "CLOSED", "MERGED"}:
        raise GitHubError("GitHub returned an invalid issue/PR state.")
    title = value.get("title")
    if not isinstance(title, str):
        raise GitHubError("GitHub returned an invalid issue/PR title.")
    author = value.get("author")
    result = {"number": value["number"], "title": title[:300], "title_truncated": len(title) > 300,
              "state": value["state"], "url": value["url"],
              "author": str(author.get("login", ""))[:100] if isinstance(author, dict) else None,
              "updated_at": str(value.get("updatedAt", ""))[:50]}
    if kind == "pr":
        if type(value.get("isDraft")) is not bool:
            raise GitHubError("GitHub returned an invalid PR draft flag.")
        result.update(is_draft=value["isDraft"], base=str(value.get("baseRefName", ""))[:200],
                      head=str(value.get("headRefName", ""))[:200])
    if full:
        body = value.get("body") or ""
        if not isinstance(body, str):
            raise GitHubError("GitHub returned an invalid issue/PR body.")
        result.update(body=body[:MAX_READ_BODY], body_truncated=len(body) > MAX_READ_BODY,
                      scope="Requested issue/PR description and selected metadata only; comments, reviews, checks and diffs were not read.")
        if kind == "pr":
            sha = value.get("headRefOid")
            if not isinstance(sha, str) or not _SHA.fullmatch(sha):
                raise GitHubError("GitHub returned an invalid PR head commit identifier.")
            result["head_sha"] = sha
    return result


def _read_remote(parameters, action):
    repo = _repo(parameters.get("repo"))
    if action == "repo_info":
        return _repo_info(repo)
    kind = "issue" if action in {"list_issues", "view_issue"} else "pr"
    listing = action.startswith("list_")
    fields = _ISSUE_FIELDS if kind == "issue" else _PR_FIELDS
    args = [kind, "list" if listing else "view"]
    if listing:
        limit = integer_arg(parameters.get("limit"), "limit", 10, 1, 20)
        state = parameters.get("state", "open")
        if not isinstance(state, str) or state not in ({"open", "closed", "all"} if kind == "issue" else {"open", "closed", "merged", "all"}):
            raise GitHubError("Choose a supported issue/PR state; merged is only valid for PRs.")
        args.extend(["--limit", str(limit), "--state", state])
    else:
        number = integer_arg(parameters.get("number"), "number", 0, 1, 1_000_000_000)
        if number == 0:
            raise GitHubError("Provide a positive issue/PR number.")
        args.append(str(number))
        fields += ",body" + (",headRefOid" if kind == "pr" else "")
    args.extend(["--repo", "github.com/" + repo, "--json", fields])
    value = _json(_gh(args))
    if listing:
        if not isinstance(value, list) or len(value) > limit:
            raise GitHubError("GitHub returned an inconsistent bounded list.")
        items = [_remote_item(item, repo, kind) for item in value]
        return {"repo": repo, "state_filter": state, "items": items, "returned_count": len(items),
                "requested_limit": limit, "complete_repository_audit": False,
                "more_results_possible": len(items) == limit}
    item = _remote_item(value, repo, kind, full=True)
    if item["number"] != number:
        raise GitHubError("GitHub returned a different issue/PR number.")
    return {"repo": repo, "item": item}


def _intent(plan):
    return _hash(_encode({key: plan[key] for key in (
        "repo", "account", "visibility", "base", "head", "base_sha", "head_sha", "title", "body"
    )}))


def _preview(plan):
    # A fence longer than any supplied run preserves the entire body as literal
    # text in the review artifact rather than rendering embedded HTML or links.
    fence = "`" * max(4, 1 + max((len(match[0]) for match in re.finditer(r"`+", plan["title"] + plan["body"])), default=0))
    return (
        "# GitHub draft pull request preview\n\n"
        f"Repository: {plan['repo']} ({plan['visibility']})\n\n"
        f"Account on this computer: {plan['account']['login']} (ID {plan['account']['id']})\n\n"
        f"Base: {plan['base']} at {plan['base_sha']}\n\n"
        f"Head: {plan['head']} at {plan['head_sha']}\n\n"
        f"Observed commits ahead: {plan['compare']['ahead_by']}; behind: {plan['compare']['behind_by']}\n\n"
        f"Review the changes at: {plan['compare']['url']}\n\n"
        f"Prepared (UTC): {plan['created_utc']}\n\n"
        f"Intent SHA-256: {plan['intent']}\n\n"
        "Publication creates a DRAFT PR on GitHub and may notify repository participants. "
        "The full title and body below will be sent. No files are pushed and no merge is performed. "
        "GitHub PRs track moving branches; this preview records the commits observed at preparation. "
        "Publication rechecks them before and after creation.\n\n"
        "## Exact title\n\n" + fence + "text\n" + plan["title"] + "\n" + fence + "\n\n"
        "## Exact body\n\n" + fence + "text\n" + plan["body"] + "\n" + fence + "\n"
    )


def _prepare(parameters):
    repo, base, head = _repo(parameters.get("repo")), _branch(parameters.get("base")), _branch(parameters.get("head"))
    if base == head:
        raise GitHubError("Base and head must be different existing branches in the same repository.")
    title, body = _string(parameters.get("title"), "PR title", 200), _body(parameters.get("body"))
    get_workspace_root()
    deadline = time.monotonic() + OPERATION_SECONDS
    account = _account(deadline=deadline)
    info = _repo_info(repo, deadline=deadline)
    if info["archived"]:
        raise GitHubError("The target repository is archived; no publication draft was prepared.")
    repo = info["repo"]
    base_sha = _reference(repo, base, deadline=deadline)
    head_sha = _reference(repo, head, deadline=deadline)
    comparison = _api(f"repos/{repo}/compare/{base_sha}...{head_sha}?per_page=1", deadline=deadline,
                      jq="{status,ahead_by,behind_by,total_commits}")
    if (not isinstance(comparison, dict) or comparison.get("status") not in {"ahead", "diverged"}
            or any(type(comparison.get(key)) is not int or comparison[key] < 0 for key in ("ahead_by", "behind_by", "total_commits"))
            or comparison["ahead_by"] < 1):
        raise GitHubError("GitHub did not report commits ahead of the base; no empty or ambiguous PR draft was prepared.")
    plan = {"schema_version": 1, "created_utc": _stamp(), "repo": repo, "account": account,
            "visibility": info["visibility"], "base": base, "head": head, "base_sha": base_sha,
            "head_sha": head_sha, "title": title, "body": body,
            "compare": {"status": comparison["status"], "ahead_by": comparison["ahead_by"],
                        "behind_by": comparison["behind_by"],
                        "url": f"https://github.com/{repo}/compare/{base_sha}...{head_sha}"}}
    plan["intent"] = _intent(plan)
    preview = _preview(plan)
    if len(preview.encode("utf-8")) > MAX_DRAFT_BYTES:
        raise GitHubError("The full preview exceeds 128 KiB; shorten the PR body.")
    preview_path = save_artifact("github_drafts", "pr-review", ".md", preview)
    plan.update(preview_path=relative_output(preview_path), preview_sha256=_hash(preview.encode("utf-8")))
    encoded = _encode(plan)
    if len(encoded) > MAX_DRAFT_BYTES:
        raise GitHubError("The complete PR draft exceeds 128 KiB.")
    path = save_artifact("github_drafts", "pr-draft", ".json", encoded)
    checked, _, _ = _load_draft(path.name)
    if checked != plan:
        raise GitHubError("The draft could not be verified after writing.")
    return {"draft_id": path.name, "draft_path": relative_output(path), "preview_path": plan["preview_path"],
            "intent": plan["intent"], "repo": repo, "account": account, "base": base, "head": head,
            "base_sha": base_sha, "head_sha": head_sha, "published": False,
            "next_step": "Read the complete preview; publish_pr requests human approval on Mark's HUD."}


def _load_draft(draft_id):
    if not isinstance(draft_id, str) or not _DRAFT.fullmatch(draft_id):
        raise GitHubError("Use the exact draft_id returned by prepare_pr, not a path.")
    path = resolve_workspace_path("jarvis_outputs/github_drafts/" + draft_id, suffixes={".json"})
    raw = read_utf8_file(path, MAX_DRAFT_BYTES)
    plan = _json(raw)
    _object(plan, _PLAN_KEYS, "saved GitHub draft")
    if type(plan["schema_version"]) is not int or plan["schema_version"] != 1:
        raise GitHubError("Unsupported GitHub draft version.")
    for key, validator in (("repo", _repo), ("base", _branch), ("head", _branch),
                           ("title", lambda value: _string(value, "PR title", 200)), ("body", _body)):
        if validator(plan[key]) != plan[key]:
            raise GitHubError("The saved draft has noncanonical fields.")
    _object(plan["account"], {"id", "login"}, "draft account")
    if (type(plan["account"]["id"]) is not int or plan["account"]["id"] < 1
            or not isinstance(plan["account"]["login"], str) or not re.fullmatch(r"[A-Za-z0-9-]{1,39}", plan["account"]["login"])
            or plan["visibility"] not in {"PUBLIC", "PRIVATE", "INTERNAL"} or plan["base"] == plan["head"]):
        raise GitHubError("Invalid saved account, repository visibility or branch selection.")
    for key in ("base_sha", "head_sha"):
        if not isinstance(plan[key], str) or not _SHA.fullmatch(plan[key]):
            raise GitHubError("The saved draft has an invalid commit identifier.")
    if not isinstance(plan["created_utc"], str) or not _UTC.fullmatch(plan["created_utc"]):
        raise GitHubError("The saved draft has an invalid timestamp.")
    datetime.fromisoformat(plan["created_utc"])
    _object(plan["compare"], {"status", "ahead_by", "behind_by", "url"}, "comparison")
    comparison = plan["compare"]
    expected_url = f"https://github.com/{plan['repo']}/compare/{plan['base_sha']}...{plan['head_sha']}"
    if (comparison["status"] not in {"ahead", "diverged"} or comparison["url"] != expected_url
            or type(comparison["ahead_by"]) is not int or comparison["ahead_by"] < 1
            or type(comparison["behind_by"]) is not int or comparison["behind_by"] < 0):
        raise GitHubError("The saved comparison is invalid.")
    if plan["intent"] != _intent(plan):
        raise GitHubError("The saved draft content changed; prepare a fresh reviewable draft.")
    if (not isinstance(plan["preview_path"], str) or not _PREVIEW.fullmatch(plan["preview_path"])
            or not isinstance(plan["preview_sha256"], str) or not _HASH.fullmatch(plan["preview_sha256"])):
        raise GitHubError("The saved preview reference is invalid.")
    preview_path = resolve_workspace_path(plan["preview_path"], suffixes={".md"})
    preview = read_utf8_file(preview_path, MAX_DRAFT_BYTES)
    if _hash(preview.encode("utf-8")) != plan["preview_sha256"] or preview != _preview(plan):
        raise GitHubError("The complete preview changed or does not match the draft; prepare a fresh draft.")
    return plan, path, _hash(raw.encode("utf-8"))


def _state_path(plan, suffix):
    path = output_directory("github_publications") / (plan["intent"] + suffix + ".json")
    if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
        raise GitHubError("A publication journal cannot be a symlink or junction.")
    return path


def _read_state(plan, suffix):
    path = _state_path(plan, suffix)
    if not path.exists():
        return None
    data = _json(read_utf8_file(path, 8192))
    common = {"schema_version", "intent", "repo", "created_utc"}
    _object(data, common | ({"draft_id"} if suffix == "-attempt" else {"number", "url"}), "publication journal")
    if (type(data["schema_version"]) is not int or data["schema_version"] != 1
            or data["intent"] != plan["intent"] or data["repo"] != plan["repo"]
            or not isinstance(data["created_utc"], str) or not _UTC.fullmatch(data["created_utc"])):
        raise GitHubError("The publication journal does not match this draft.")
    datetime.fromisoformat(data["created_utc"])
    if suffix == "-attempt":
        if not isinstance(data["draft_id"], str) or not _DRAFT.fullmatch(data["draft_id"]):
            raise GitHubError("The publication journal has an invalid draft identifier.")
    elif type(data["number"]) is not int or data["number"] < 1 or data["url"] != _pr_url(plan["repo"], data["number"]):
        raise GitHubError("The publication receipt has an invalid PR identity.")
    return data


def _write_state(plan, suffix, **fields):
    path = _state_path(plan, suffix)
    data = {"schema_version": 1, "intent": plan["intent"], "repo": plan["repo"], "created_utc": _stamp(), **fields}
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(path, flags, 0o600)
    except FileExistsError:
        _read_state(plan, suffix)
        return False
    payload = _encode(data)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    if _read_state(plan, suffix) != data:
        raise GitHubError("The publication journal could not be verified.")
    return True


def _matching_pr(value, plan):
    if not isinstance(value, dict) or type(value.get("number")) is not int or value["number"] < 1:
        return False
    base, head, author = value.get("base"), value.get("head"), value.get("user")
    return (
        value.get("html_url") == _pr_url(plan["repo"], value["number"])
        and value.get("draft") is True and value.get("state") == "open"
        and value.get("title") == plan["title"] and value.get("body") == plan["body"]
        and isinstance(author, dict) and type(author.get("id")) is int and author["id"] == plan["account"]["id"]
        and all(isinstance(side, dict) and isinstance(side.get("repo"), dict)
                and str(side["repo"].get("full_name", "")).casefold() == plan["repo"].casefold()
                and side.get("ref") == plan[label] and side.get("sha") == plan[label + "_sha"]
                for side, label in ((base, "base"), (head, "head")))
    )


def _existing(plan, *, deadline=None):
    query = urlencode({"state": "open", "head": plan["repo"].split("/")[0] + ":" + plan["head"],
                       "base": plan["base"], "per_page": 20})
    values = _api(f"repos/{plan['repo']}/pulls?{query}", deadline=deadline)
    if not isinstance(values, list) or len(values) > 20:
        raise GitHubError("GitHub returned an invalid PR lookup page.")
    return values


def _response(operation, payload, *, uncertain=None):
    prefix = unverified("github_connect", uncertain, operation=operation) if uncertain else done("github_connect", operation=operation)
    return prefix + "\n" + untrusted("github_data", json.dumps(payload, ensure_ascii=False, allow_nan=False))


def _check_publication(draft_id):
    plan, _, _ = _load_draft(draft_id)
    attempt = _read_state(plan, "-attempt")
    receipt = _read_state(plan, "-receipt")
    if receipt is not None and attempt is None:
        raise GitHubError("The publication receipt has no corresponding attempt journal; inspect the local records.")
    if attempt is None:
        return _response("check_publication", {"draft_id": draft_id, "publication_state": "not_attempted", "published": False})
    try:
        if receipt:
            candidates = [_api(f"repos/{plan['repo']}/pulls/{receipt['number']}")]
        else:
            candidates = _existing(plan)
    except (GitHubError, OSError):
        return _response("check_publication", {"draft_id": draft_id, "publication_state": "outcome_unknown",
                                               "automatic_retry_allowed": False},
                         uncertain="The current GitHub read failed, so the prior publication outcome remains unconfirmed. No new publication was attempted.")
    matches = [item for item in candidates if _matching_pr(item, plan)]
    if len(matches) == 1:
        item = matches[0]
        _write_state(plan, "-receipt", number=item["number"], url=item["html_url"])
        return _response("check_publication", {"draft_id": draft_id, "publication_state": "matching_draft_observed",
                                               "number": item["number"], "url": item["html_url"],
                                               "evidence": "Current GitHub response matches the saved account, content, branches and commits."})
    return _response("check_publication", {"draft_id": draft_id, "publication_state": "needs_manual_review",
                                           "automatic_retry_allowed": False,
                                           "url": receipt["url"] if receipt else "https://github.com/" + plan["repo"] + "/pulls",
                                           "scope": "Bounded current lookup; a PR may have changed, closed, become ready, or been created despite a timeout."},
                     uncertain="The prior creation outcome could not be reconciled to an unchanged open draft. Inspect GitHub; no new publication was attempted.")


def _publish_approved(draft_id, expected_root, expected_hash):
    attempt_started = False
    try:
        if get_workspace_root() != expected_root:
            raise GitHubError("The configured workspace changed while approval was pending; nothing was published.")
        plan, _, fingerprint = _load_draft(draft_id)
        if fingerprint != expected_hash:
            raise GitHubError("The draft changed after its approval preview; nothing was published.")
        if _read_state(plan, "-attempt") is not None:
            return _response("publish_pr", {"draft_id": draft_id, "publication_state": "already_attempted", "automatic_retry_allowed": False},
                             uncertain="A publication attempt is already recorded. Use check_publication; no duplicate request was sent.")
        deadline = time.monotonic() + OPERATION_SECONDS
        if _account(deadline=deadline) != plan["account"]:
            raise GitHubError("The active GitHub account changed; prepare a fresh preview for that account.")
        info = _repo_info(plan["repo"], deadline=deadline)
        if info["archived"] or info["visibility"] != plan["visibility"]:
            raise GitHubError("Repository visibility or archived state changed; prepare a fresh preview.")
        for name in ("base", "head"):
            if _reference(plan["repo"], plan[name], deadline=deadline) != plan[name + "_sha"]:
                raise GitHubError("A remote branch changed since preparation; prepare a fresh preview of the new commits.")
        if _existing(plan, deadline=deadline):
            return ask("github_connect", "An open PR already exists for these branches. Review it on GitHub before preparing another publication.")
        if not _write_state(plan, "-attempt", draft_id=draft_id):
            return _response("publish_pr", {"draft_id": draft_id, "publication_state": "already_attempted"},
                             uncertain="Another publication attempt was reserved. Use check_publication; no duplicate request was sent.")
        attempt_started = True
        payload = {"title": plan["title"], "body": plan["body"], "head": plan["head"], "base": plan["base"],
                   "draft": True, "maintainer_can_modify": False}
        result = _api(f"repos/{plan['repo']}/pulls", payload=payload, deadline=deadline)
        if not _matching_pr(result, plan):
            raise GitHubError("GitHub's creation response did not match the approved draft, account or commits. A PR may exist; inspect GitHub before any further action.")
        _write_state(plan, "-receipt", number=result["number"], url=result["html_url"])
        return _response("publish_pr", {"draft_id": draft_id, "publication_state": "created_draft",
                                        "number": result["number"], "url": result["html_url"], "is_draft": True,
                                        "head_sha_at_creation": plan["head_sha"], "pushed": False, "merged": False})
    except (ValueError, TypeError, OSError, RuntimeError):
        if attempt_started:
            return _response("publish_pr", {"draft_id": draft_id, "publication_state": "outcome_unknown", "automatic_retry_allowed": False},
                             uncertain="One creation attempt was recorded, but its matching result was not verified. Use check_publication or inspect GitHub; do not repeat publication blindly.")
        return failed("github_connect", "Publication preflight failed or the approved draft changed. Nothing was submitted; read the preview, check the active account/branches and prepare a fresh draft.")


def _request_publish(draft_id):
    plan, _, fingerprint = _load_draft(draft_id)
    if _read_state(plan, "-receipt") is not None and _read_state(plan, "-attempt") is None:
        raise GitHubError("The publication receipt has no corresponding attempt journal; inspect the local records.")
    if _read_state(plan, "-attempt") is not None:
        return _response("publish_pr", {"draft_id": draft_id, "publication_state": "already_attempted", "automatic_retry_allowed": False},
                         uncertain="This intent already has a publication attempt. Use check_publication; no new confirmation or request was issued.")
    if confirm.pending_title():
        return ask("github_connect", "Confirm or cancel the existing HUD request before publishing this draft PR.")
    workspace = get_workspace_root()
    # Upstream JarvisUI.show_confirm truncates detail at 300 characters and its
    # QLabel may interpret HTML. Point to the complete hash-bound preview first;
    # include only fixed text and validated names, never arbitrary PR prose.
    prefix = f"Review preview BEFORE Confirm:\n{plan['preview_path']}\nCreate GitHub DRAFT PR: {plan['repo']}\n"
    allowance = max(4, (300 - len(prefix) - len(" -> ")) // 2)
    def short_ref(value):
        return value if len(value) <= allowance else value[:allowance - 1] + "…"
    detail = prefix + short_ref(plan["head"]) + " -> " + short_ref(plan["base"])
    if len(detail) > 300:
        raise GitHubError("The confirmation summary cannot fit the HUD; no publication was requested.")
    return confirm.request("github-pr-" + plan["intent"][:20], "Publish reviewed GitHub draft PR", detail,
                           lambda: _publish_approved(draft_id, workspace, fingerprint))


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            raise GitHubError("Provide GitHub action parameters as an object.")
        action = parameters.get("action")
        allowed = {
            "doctor": {"action"}, "status": {"action"}, "repo_info": {"action", "repo"},
            "list_issues": {"action", "repo", "state", "limit"}, "list_prs": {"action", "repo", "state", "limit"},
            "view_issue": {"action", "repo", "number"}, "view_pr": {"action", "repo", "number"},
            "prepare_pr": {"action", "repo", "base", "head", "title", "body"},
            "read_draft": {"action", "draft_id"}, "publish_pr": {"action", "draft_id"},
            "check_publication": {"action", "draft_id"},
        }
        if not isinstance(action, str) or action not in allowed or set(parameters) - allowed[action]:
            raise GitHubError("Use a documented GitHub action and only its declared fields; tokens and arbitrary commands are not accepted.")
        if action == "doctor":
            available = _resolve_gh() is not None
            version = _gh(["--version"], deadline=time.monotonic() + 4).splitlines()[0][:150] if available else None
            return _response(action, {"cli_available_on_this_computer": available, "version": version,
                                      "authentication": "not_checked", "network_used": False,
                                      "setup_on_laptop": "Install GitHub CLI, then run gh auth login --hostname github.com in that laptop's terminal. Restart Mark if PATH changed.",
                                      "scope": "This computer only. Authentication here does not configure another laptop."})
        if action == "status":
            return _response(action, {"host": "github.com", "account": _account(), "authenticated_on_this_computer": True,
                                      "scope": "Account verified by GitHub /user; this does not establish access to every repository or configure another machine."})
        if action in {"repo_info", "list_issues", "view_issue", "list_prs", "view_pr"}:
            return _response(action, _read_remote(parameters, action))
        if action == "prepare_pr":
            return _response(action, _prepare(parameters))
        if action == "read_draft":
            plan, path, fingerprint = _load_draft(parameters.get("draft_id"))
            return _response(action, {"draft_id": path.name, "draft_sha256": fingerprint, **plan,
                                      "publication_attempt_recorded": _read_state(plan, "-attempt") is not None})
        if action == "publish_pr":
            return _request_publish(parameters.get("draft_id"))
        return _check_publication(parameters.get("draft_id"))
    except GitHubError as exc:
        return failed("github_connect", str(exc))
    except (ValueError, TypeError, OSError, RuntimeError, IndexError, KeyError):
        return failed("github_connect", "GitHub operation failed validation, filesystem access or CLI processing; no successful publication was established.")


TOOL["handler"] = run

r"""Read-only desktop-action inventory; never imports Mark actions or plugins.

Run with the interpreter that normally starts Mark, for example:
  .venv-mark\Scripts\python.exe tools\diagnose_desktop_actions.py --repo .

Exit 0 means the inventory completed, not that an app/account works. Exit 2
means the selected path is not an accessible directory. No configuration or
credential files are read. The only external command is winget.exe --version
on Windows, with a timeout; it does not install or update anything.
"""
from __future__ import annotations

import argparse
import ast
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import re
import shutil
import site
import subprocess
import sys


PACKAGES = ("pyautogui", "pyperclip", "pywinauto", "playwright")
MAX_SOURCE_BYTES = 1024 * 1024
WINGET_TIMEOUT_SECONDS = 10
_DRAFT_ACTIONS = {"status", "prepare", "draft", "open", "discard"}


def package_inventory() -> dict:
    """Read distribution metadata without importing GUI/automation libraries."""
    result = {}
    for name in PACKAGES:
        try:
            result[name] = {"status": "metadata_found", "version": metadata.version(name)}
        except metadata.PackageNotFoundError:
            result[name] = {"status": "not_installed", "version": None}
        except (OSError, ValueError, UnicodeError):
            # An unreadable distribution is different from an absent package.
            result[name] = {"status": "metadata_unreadable", "version": None}
    return result


def _same_path(left: str | Path, right: str | Path) -> bool:
    return os.path.normcase(os.path.realpath(left)) == os.path.normcase(os.path.realpath(right))


def interpreter_inventory(repo: Path) -> dict:
    expected = repo / ".venv-mark" / "Scripts" / "python.exe"
    return {
        "executable": sys.executable,
        "version": platform.python_version(),
        "prefix": sys.prefix,
        "in_virtual_environment": not _same_path(sys.prefix, sys.base_prefix),
        "expected_mark_interpreter": str(expected),
        "expected_mark_interpreter_present": expected.is_file(),
        "matches_expected_mark_interpreter": _same_path(sys.executable, expected),
        "user_site_enabled": site.ENABLE_USER_SITE,
    }


def _parse_source(path: Path) -> tuple[dict, ast.Module | None]:
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_SOURCE_BYTES + 1)
    except FileNotFoundError:
        return {"present": False, "source_status": "missing"}, None
    except OSError:
        return {"present": path.is_file(), "source_status": "unreadable"}, None
    if len(data) > MAX_SOURCE_BYTES:
        return {"present": True, "source_status": "too_large_to_inspect"}, None
    try:
        # Parse bytes so Python's source encoding declaration is respected.
        tree = ast.parse(data, filename=path.name)
    except (SyntaxError, ValueError, UnicodeError, RecursionError):
        # Do not echo source snippets: a local file may contain credentials.
        return {"present": True, "source_status": "could_not_parse"}, None
    return {"present": True, "source_status": "parsed_without_import"}, tree


def _imports_whatsapp_helper(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name == "plugins._whatsapp_core" for alias in node.names):
                return True
        elif isinstance(node, ast.ImportFrom):
            if node.module == "plugins._whatsapp_core":
                return True
            if node.module == "plugins" and any(alias.name == "_whatsapp_core" for alias in node.names):
                return True
    return False


def _desktop_fallback_detected(tree: ast.Module) -> bool:
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "_send_whatsapp":
            return any(
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Name)
                and child.func.id == "_desktop_send"
                for child in ast.walk(node)
            )
    return False


def _plugin_actions(tree: ast.Module) -> list[str] | None:
    """Read a literal PLUGIN schema; dynamic schemas remain unknown."""
    value = None
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        if any(isinstance(target, ast.Name) and target.id == "PLUGIN" for target in targets):
            value = node.value
    try:
        plugin = ast.literal_eval(value) if value is not None else None
        if not isinstance(plugin, dict):
            return None
        actions = plugin["parameters"]["properties"]["action"]["enum"]
        if not isinstance(actions, list) or len(actions) > 32:
            return None
        if not all(isinstance(action, str) and re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,63}", action) for action in actions):
            return None
        return actions
    except (ValueError, TypeError, KeyError, RecursionError):
        return None


def _declared_can_send(tree: ast.Module) -> bool | None:
    values = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value == "can_send":
                    values.append(value.value if isinstance(value, ast.Constant) and type(value.value) is bool else None)
    # Mixed/dynamic declarations cannot be resolved by static inspection.
    if values and all(value is False for value in values):
        return False
    if values and all(value is True for value in values):
        return True
    return None


def messaging_inventory(repo: Path) -> dict:
    sender, sender_tree = _parse_source(repo / "actions" / "send_message.py")
    sender["whatsapp_core_import_detected"] = _imports_whatsapp_helper(sender_tree) if sender_tree else None
    sender["desktop_fallback_call_detected"] = _desktop_fallback_detected(sender_tree) if sender_tree else None
    helper_present = (repo / "plugins" / "_whatsapp_core.py").is_file()
    connector, connector_tree = _parse_source(repo / "plugins" / "whatsapp_connect.py")
    actions = _plugin_actions(connector_tree) if connector_tree else None
    can_send = _declared_can_send(connector_tree) if connector_tree else None
    draft_only = None
    if actions is not None and {"prepare", "open"}.issubset(actions) and set(actions).issubset(_DRAFT_ACTIONS) and can_send is False:
        draft_only = True
    elif can_send is True or (actions is not None and "send" in actions):
        draft_only = False
    connector.update({
        "declared_actions": actions,
        "declared_can_send": can_send,
        "source_indicates_draft_only": draft_only,
    })
    expects_helper = sender["whatsapp_core_import_detected"]
    return {
        "send_message_action": sender,
        "whatsapp_core_helper": {"present": helper_present},
        "whatsapp_connect_plugin": connector,
        "sender_references_missing_helper": (expects_helper and not helper_present) if expects_helper is not None else None,
        "interpretation": "Static source clues only; not a runtime or account verification. Null means unknown.",
    }


def winget_inventory() -> dict:
    result = {"status": "not_windows", "path": None, "version": None}
    if platform.system() != "Windows":
        return result
    executable = shutil.which("winget.exe")
    result["path"] = executable
    if not executable:
        result["status"] = "not_found_on_path"
        return result
    try:
        completed = subprocess.run(
            [executable, "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=WINGET_TIMEOUT_SECONDS,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired:
        result["status"] = "version_check_timed_out"
        return result
    except OSError:
        result["status"] = "could_not_execute"
        return result
    if completed.returncode != 0:
        result.update({"status": "version_check_failed", "exit_code": completed.returncode})
        return result
    version = completed.stdout.strip()
    # Expose only a version token, never arbitrary CLI output or stderr.
    if len(version) <= 80 and re.fullmatch(r"v?\d+(?:\.\d+){1,3}(?:[-+.][a-zA-Z0-9]+)*", version):
        result.update({"status": "version_available", "version": version})
    else:
        result["status"] = "version_output_unrecognized"
    return result


def build_report(repo: Path) -> dict:
    return {
        "schema_version": 1,
        "result": "inventory_only",
        "repo": str(repo),
        "main_py_present": (repo / "main.py").is_file(),
        "platform": platform.system(),
        "interpreter": interpreter_inventory(repo),
        "python_packages": package_inventory(),
        "messaging": messaging_inventory(repo),
        "winget": winget_inventory(),
        "not_checked": [
            "plugin_enabled_settings",
            "imports_or_runtime_dependency_health",
            "playwright_browser_binaries",
            "desktop_whatsapp_installation",
            "account_login_or_message_delivery",
        ],
        "scope": "Metadata and source inspection only, plus winget --version on Windows. No Mark imports, configuration/key reads, desktop application launches, messaging, installs or network requests by this script.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1], help="Mark repository; defaults to the parent of this tools folder.")
    args = parser.parse_args(argv)
    try:
        repo = args.repo.expanduser().resolve(strict=True)
        if not repo.is_dir():
            raise NotADirectoryError
    except (OSError, RuntimeError):
        print(json.dumps({"schema_version": 1, "result": "error", "error": "Selected repository is not an accessible directory."}, indent=2))
        return 2
    print(json.dumps(build_report(repo), indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

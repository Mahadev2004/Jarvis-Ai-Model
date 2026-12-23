"""Launch Mark from its own Windows virtual environment, or inspect readiness.

Installed location: <Mark repository>/tools/mark_launcher.py.
No arguments starts main.py. --check and --doctor never start Mark.
This file uses the Python standard library only.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from importlib import metadata
import os
from pathlib import Path
import platform
import site
import subprocess
import sys


ENVIRONMENT_NAME = ".venv-mark"
CORE_PACKAGES = ("google-genai", "PyQt6", "numpy", "sounddevice")
DOCTOR_TIMEOUT_SECONDS = 60


class LauncherError(RuntimeError):
    """An actionable launcher readiness error."""


@dataclass(frozen=True)
class LaunchPaths:
    repo: Path
    environment: Path
    python: Path
    main: Path


def paths_from_script(script: Path | None = None) -> LaunchPaths:
    """Resolve the installed repository without depending on the current folder."""
    script = Path(__file__) if script is None else Path(script)
    repo = script.resolve().parent.parent
    environment = repo / ENVIRONMENT_NAME
    return LaunchPaths(repo, environment, environment / "Scripts" / "python.exe", repo / "main.py")


def _same_path(first: Path | str, second: Path | str) -> bool:
    return os.path.normcase(str(Path(first).resolve())) == os.path.normcase(str(Path(second).resolve()))


def validate_environment(paths: LaunchPaths) -> None:
    """Validate the interpreter and files without importing the application."""
    if platform.system() != "Windows":
        raise LauncherError("This launcher is for Windows. No application was started.")
    if not paths.main.is_file():
        raise LauncherError(f"Mark's main.py was not found: {paths.main}")
    if not paths.python.is_file():
        raise LauncherError(f"Mark's Python environment is missing: {paths.python}")
    config = paths.environment / "pyvenv.cfg"
    if not config.is_file():
        raise LauncherError(f"The {ENVIRONMENT_NAME} folder has no pyvenv.cfg. Complete environment setup first.")
    if sys.prefix == sys.base_prefix or not _same_path(sys.prefix, paths.environment):
        raise LauncherError(f"Use {paths.python} to run this launcher. Global Python is not used as a fallback.")
    if not _same_path(sys.executable, paths.python):
        raise LauncherError(f"The interpreter does not match Mark's configured environment: {paths.python}")
    if site.ENABLE_USER_SITE is not False:
        raise LauncherError("Mark's environment includes user-installed packages. Recreate it as an isolated venv.")
    settings = {}
    for line in config.read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator:
            settings[key.strip().lower()] = value.strip().lower()
    if settings.get("include-system-site-packages") != "false":
        raise LauncherError("Mark's environment includes system packages. Use a venv without --system-site-packages.")


def dependency_inventory() -> list[tuple[str, str | None]]:
    """Read distribution metadata only; no GUI, audio or model module is imported."""
    result = []
    for name in CORE_PACKAGES:
        try:
            result.append((name, metadata.version(name)))
        except metadata.PackageNotFoundError:
            result.append((name, None))
    return result


def child_environment(paths: LaunchPaths) -> dict[str, str]:
    """Set environment selection for this process tree, not the Windows account."""
    environment = dict(os.environ)
    # A global PYTHONPATH/PYTHONHOME can reintroduce libraries from another app.
    # These removals apply only to the launched process, and are never persisted.
    for key in tuple(environment):
        if key.upper() in {"PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "PATH"}:
            environment.pop(key)
    old_path = os.environ.get("PATH", "")
    environment["VIRTUAL_ENV"] = str(paths.environment)
    environment["PATH"] = str(paths.python.parent) + (os.pathsep + old_path if old_path else "")
    return environment


def check(paths: LaunchPaths, *, doctor: bool = False) -> int:
    validate_environment(paths)
    print(f"Mark folder: {paths.repo}")
    print(f"Mark Python: {sys.executable}")
    print("Environment: isolated")
    missing = []
    for name, version in dependency_inventory():
        print(f"  {name}: {version if version is not None else 'MISSING'}")
        if version is None:
            missing.append(name)
    result = 1 if missing else 0
    if missing:
        print("Install Mark's requirements into .venv-mark before launching.", file=sys.stderr)
    if doctor:
        print("\nChecking installed Python dependency requirements...", flush=True)
        try:
            completed = subprocess.run(
                [sys.executable, "-m", "pip", "check"],
                cwd=paths.repo,
                env=child_environment(paths),
                timeout=DOCTOR_TIMEOUT_SECONDS,
                check=False,
            )
            if completed.returncode:
                result = 1
        except subprocess.TimeoutExpired:
            print("The dependency check exceeded 60 seconds and was stopped.", file=sys.stderr)
            result = 1
        except OSError as exc:
            raise LauncherError(f"Could not run the dependency check: {exc}") from exc
    print("\nReadiness check only: Mark, its microphone, and account connections were not started.")
    if result == 0:
        print("Launcher readiness check passed.")
    return result


def launch(paths: LaunchPaths) -> int:
    validate_environment(paths)
    missing = [name for name, version in dependency_inventory() if version is None]
    if missing:
        raise LauncherError("Missing Mark dependencies: " + ", ".join(missing) + ". Complete the environment setup first.")
    print(f"Mark folder: {paths.repo}", flush=True)
    print(f"Mark Python: {sys.executable}", flush=True)
    print("Starting Mark. Keep this console open; it can be minimized.\n", flush=True)
    try:
        process = subprocess.Popen(
            [sys.executable, str(paths.main)],
            cwd=paths.repo,
            env=child_environment(paths),
        )
    except OSError as exc:
        raise LauncherError(f"Could not start Mark: {exc}") from exc
    try:
        code = process.wait()
    except KeyboardInterrupt:
        # Mark shares this console and receives Ctrl+C too. Give it time to
        # finish, then stop only the child started by this launcher if needed.
        print("\nStopping Mark...", flush=True)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        return 130
    if code:
        print(f"\nMark exited with code {code}. Review the output above.", file=sys.stderr)
    # Windows exception exit statuses can be unsigned 32-bit values. Returning
    # the signed equivalent preserves that status through Python's process exit.
    return code - 0x100000000 if code > 0x7FFFFFFF else code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Inspect the selected environment and core dependency metadata")
    mode.add_argument("--doctor", action="store_true", help="Run --check plus a 60-second-bounded pip check")
    args = parser.parse_args(argv)
    try:
        paths = paths_from_script()
        if args.check or args.doctor:
            return check(paths, doctor=args.doctor)
        return launch(paths)
    except (LauncherError, OSError) as exc:
        print("Mark launcher: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

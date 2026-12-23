"""Independent, supervised review and recovery window for Mark source upgrades.

Run with Mark's .venv-mark Python and --repo. No command-line option approves,
applies, keeps, or restores a proposal. The window must remain open while Mark
is closed normally, then the owner approves the exact displayed candidate.

This is a local workflow, not an OS security sandbox. Candidate Python is not
executed until the owner applies it and starts Mark. Static checks do not prove
runtime behavior. A running child is never automatically declared healthy.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import importlib.util
import json
import ntpath
import os
from pathlib import Path
import queue
import re
import site
import stat
import subprocess
import sys
import threading
import time


VERSION = "1.0.0"
INVENTORY_TIMEOUT = 15
MAX_INVENTORY_BYTES = 2 * 1024 * 1024
MAX_INVENTORY_ROWS = 4000
PYTHON_NAMES = frozenset({"python.exe", "pythonw.exe", "py.exe", "pyw.exe"})
PENDING_STATES = frozenset({
    "prepared", "applying", "recovery_required", "rolling_back",
    "applied_pending_review",
})
TERMINAL_STATES = frozenset({"kept", "rolled_back"})

# Fixed PowerShell program, with no paths, code, or parameters interpolated from
# a proposal. Process command lines stay local and are never placed in reports.
PROCESS_QUERY = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$rows = @(Get-CimInstance -ClassName Win32_Process -ErrorAction Stop |
    Where-Object { $_.Name -match '^(pythonw?|pyw?)\.exe$' } |
    Select-Object ProcessId, ParentProcessId, Name, ExecutablePath, CommandLine)
ConvertTo-Json -InputObject $rows -Depth 3 -Compress
""".strip()


class ReviewError(RuntimeError):
    pass


def _linked(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & 0x400
    )


def _ordinary(path: Path, *, directory: bool = False) -> None:
    for ancestor in (*reversed(path.parents), path):
        if _linked(ancestor):
            raise ReviewError("The installed updater cannot use linked or junction paths.")
    info = path.stat()
    if directory:
        if not stat.S_ISDIR(info.st_mode):
            raise ReviewError("An expected updater directory is not a directory.")
    elif not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
        raise ReviewError("An updater file is not an ordinary, unshared file.")


def _winpath(value: str | Path) -> str:
    return ntpath.normcase(ntpath.normpath(str(value))).rstrip("\\")


def _within(value: str, root: str | Path) -> bool:
    clean = _winpath(value)
    base = _winpath(root)
    return clean == base or clean.startswith(base + "\\")


def windows_argv(command: str) -> list[str]:
    """Parse normal Windows CRT quoting without evaluating any shell syntax.

    Sufficient for Python executable/script/argument inspection; matching is
    exact on parsed arguments. This parser is not used to execute commands.
    """
    result: list[str] = []
    i = 0
    while i < len(command):
        while i < len(command) and command[i] in " \t":
            i += 1
        if i == len(command):
            break
        token: list[str] = []
        quoted = False
        while i < len(command):
            if command[i] in " \t" and not quoted:
                break
            if command[i] == "\\":
                start = i
                while i < len(command) and command[i] == "\\":
                    i += 1
                count = i - start
                if i < len(command) and command[i] == '"':
                    token.extend("\\" * (count // 2))
                    if count % 2:
                        token.append('"')
                        i += 1
                    else:
                        quoted = not quoted
                        i += 1
                else:
                    token.extend("\\" * count)
                continue
            if command[i] == '"':
                if quoted and i + 1 < len(command) and command[i + 1] == '"':
                    token.append('"')
                    i += 2
                else:
                    quoted = not quoted
                    i += 1
                continue
            token.append(command[i])
            i += 1
        if quoted:
            raise ReviewError("An incomplete Python process command line prevents a reliable stopped check.")
        result.append("".join(token))
    return result


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ReviewError("The Windows process inventory has duplicate fields.")
        result[key] = value
    return result


@dataclass(frozen=True)
class ProcessRow:
    pid: int
    parent: int
    name: str
    executable: str | None
    command: str | None


def parse_inventory(raw: bytes | str) -> list[ProcessRow]:
    if isinstance(raw, bytes):
        if len(raw) > MAX_INVENTORY_BYTES:
            raise ReviewError("The Windows process inventory is too large; no files were changed.")
        try:
            raw = raw.decode("utf-8-sig")
        except UnicodeError as exc:
            raise ReviewError("The Windows process inventory was not valid UTF-8.") from exc
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_INVENTORY_BYTES:
        raise ReviewError("The Windows process inventory is not supported.")
    try:
        rows = json.loads(raw, object_pairs_hook=_unique_pairs)
    except (ValueError, RecursionError) as exc:
        raise ReviewError("Windows did not return a complete process inventory.") from exc
    if not isinstance(rows, list) or len(rows) > MAX_INVENTORY_ROWS:
        raise ReviewError("Windows did not return a supported process inventory.")
    output = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "ProcessId", "ParentProcessId", "Name", "ExecutablePath", "CommandLine"
        }:
            raise ReviewError("A Windows process record is incomplete.")
        pid, parent = row["ProcessId"], row["ParentProcessId"]
        if (isinstance(pid, bool) or not isinstance(pid, int) or not 0 < pid < 2**32
                or isinstance(parent, bool) or not isinstance(parent, int)
                or not 0 <= parent < 2**32 or pid in seen):
            raise ReviewError("A Windows process identity is invalid or duplicated.")
        seen.add(pid)
        if not isinstance(row["Name"], str) or row["Name"].casefold() not in PYTHON_NAMES:
            raise ReviewError("The Windows process inventory contains an unexpected executable type.")
        for key in ("ExecutablePath", "CommandLine"):
            if row[key] is not None and (
                not isinstance(row[key], str) or len(row[key]) > 32768
            ):
                raise ReviewError("A Windows process field is invalid.")
        output.append(ProcessRow(pid, parent, row["Name"], row["ExecutablePath"], row["CommandLine"]))
    return output


def windows_process_inventory() -> list[ProcessRow]:
    if sys.platform != "win32":
        raise ReviewError("Applying and restoring through this review window requires Windows.")
    system_root = os.environ.get("SystemRoot", "C:\\Windows")
    powershell = Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    _ordinary(powershell)
    try:
        completed = subprocess.run(
            [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", PROCESS_QUERY],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=INVENTORY_TIMEOUT, shell=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise ReviewError("The Windows process check timed out. No update was attempted.") from exc
    except OSError as exc:
        raise ReviewError("Windows process inspection is unavailable. No update was attempted.") from exc
    if completed.returncode:
        # Do not disclose other process arguments or arbitrary PowerShell output.
        raise ReviewError("Windows process inspection failed. Close Mark and retry without administrator mode.")
    return parse_inventory(completed.stdout)


class ProcessGuard:
    """Conservative guard for supported Python/launcher launch patterns.

    This is a readiness check, not a way to defeat a hostile same-user process.
    Unknown Python command lines and relative main.py launches block mutation.
    No process is force-killed by this module.
    """

    def __init__(self, repo: Path, parent_pid: int | None = None, *, inventory=None, own_pid=None):
        self.repo = Path(repo)
        self.parent_pid = parent_pid
        self.inventory = inventory or windows_process_inventory
        self.own_pid = os.getpid() if own_pid is None else own_pid

    def _review_wrapper(self, row: ProcessRow) -> bool:
        if not row.command:
            return False
        args = windows_argv(row.command)
        review = self.repo / "tools" / "mark_upgrade_review.py"
        if not any(_winpath(item) == _winpath(review) for item in args[1:]):
            return False
        try:
            index = args.index("--repo")
            return _winpath(args[index + 1]) == _winpath(self.repo)
        except (ValueError, IndexError):
            return False

    def scan(self) -> dict:
        rows = self.inventory()
        by_id = {row.pid: row for row in rows}
        # Windows venv executables can be redirectors whose waiting wrapper has
        # the same arguments as this controller. Exempt only our own ancestors.
        exempt = {self.own_pid}
        row = by_id.get(self.own_pid)
        for _ in range(12):
            if row is None or row.parent in exempt:
                break
            row = by_id.get(row.parent)
            if row is None or not self._review_wrapper(row):
                break
            exempt.add(row.pid)
        matches, unknown = [], []
        for row in rows:
            if row.pid in exempt:
                continue
            if row.pid == self.parent_pid:
                matches.append(row.pid)
                continue
            if not row.command:
                unknown.append(row.pid)
                continue
            args = windows_argv(row.command)
            if not args:
                unknown.append(row.pid)
                continue
            if (row.executable and _within(row.executable, self.repo)) or any(
                ntpath.isabs(arg) and _within(arg, self.repo) for arg in args
            ):
                matches.append(row.pid)
                continue
            # A relative main.py cannot be attributed to another folder without
            # the process cwd. Refuse instead of declaring Mark stopped.
            if any(ntpath.basename(arg).casefold() in {"main.py", "mark_launcher.py"}
                   and not ntpath.isabs(arg) for arg in args[1:]):
                unknown.append(row.pid)
                continue
            # Inline code, stdin, interactive interpreters and module launches
            # have no attributable absolute script path. They can import Mark
            # from an unseen cwd, so cannot establish that it is stopped.
            script_args = [arg for arg in args[1:] if not arg.startswith("-")]
            inline_option = any(
                arg.startswith("-") and not arg.startswith("--")
                and ("c" in arg[1:] or "m" in arg[1:])
                for arg in args[1:]
            )
            if (len(args) == 1 or inline_option or "-" in args[1:] or not script_args):
                unknown.append(row.pid)
        return {"matching_pids": sorted(set(matches)), "unknown_pids": sorted(set(unknown))}

    def require_stopped(self) -> None:
        report = self.scan()
        if report["matching_pids"]:
            raise ReviewError(
                "Mark or another Python task from this Mark folder is still running "
                "(PID " + ", ".join(map(str, report["matching_pids"])) + "). "
                "Exit Mark normally, leave this review window open, then retry."
            )
        if report["unknown_pids"]:
            raise ReviewError(
                "Some Python processes could not be identified confidently "
                "(PID " + ", ".join(map(str, report["unknown_pids"])) + "). "
                "Close those tasks or use the documented full-path Mark launcher, then retry."
            )

    def require_running(self) -> None:
        report = self.scan()
        if not report["matching_pids"]:
            raise ReviewError("Start Mark and check the changed feature before choosing Keep this version.")


def load_runtime(repo: Path):
    source = repo / "tools" / "_mark_upgrade_runtime.py"
    _ordinary(source)
    name = "_mark_upgrade_runtime_review"
    spec = importlib.util.spec_from_file_location(name, source)
    if spec is None or spec.loader is None:
        raise ReviewError("The installed upgrade runtime could not be loaded.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        raw = source.read_bytes()
        if len(raw) > 1024 * 1024:
            raise ReviewError("The installed upgrade helper is unexpectedly large.")
        # Execute the fixed installed helper from its actual source bytes. This
        # neither reads stale bytecode nor writes a __pycache__ during --status.
        exec(compile(raw, str(source), "exec"), module.__dict__)
    except Exception:
        sys.modules.pop(name, None)
        raise
    return module


def verify_environment(repo: Path) -> Path:
    if sys.platform != "win32":
        raise ReviewError("The interactive updater is for Windows. --status remains read-only on other systems.")
    env = repo / ".venv-mark"
    python = env / "Scripts" / "python.exe"
    _ordinary(repo, directory=True)
    _ordinary(python)
    _ordinary(env / "pyvenv.cfg")
    _ordinary(repo / "main.py")
    if (sys.prefix == sys.base_prefix or _winpath(Path(sys.prefix).resolve()) != _winpath(env.resolve())
            or _winpath(Path(sys.executable).resolve()) not in {
                _winpath(python.resolve()), _winpath((python.parent / "pythonw.exe").resolve())
            }):
        raise ReviewError("Open this review window using " + str(python) + ".")
    if site.ENABLE_USER_SITE is not False:
        raise ReviewError("Use Mark's isolated virtual environment to open the updater.")
    values = {}
    for line in (env / "pyvenv.cfg").read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator:
            values[key.strip().lower()] = value.strip().lower()
    if values.get("include-system-site-packages") != "false":
        raise ReviewError("Mark's environment must not include global Python packages.")
    return python


def child_environment(repo: Path) -> dict[str, str]:
    clean = dict(os.environ)
    for key in tuple(clean):
        if key.upper() in {"PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "PATH"}:
            clean.pop(key, None)
    env = repo / ".venv-mark"
    clean["VIRTUAL_ENV"] = str(env)
    clean["PATH"] = str(env / "Scripts") + os.pathsep + os.environ.get("PATH", "")
    return clean


def launch_mark(repo: Path):
    python = verify_environment(repo)
    # The same fixed application entry point used by the user's normal setup.
    # A visible new console keeps Mark's real output available to the owner.
    return subprocess.Popen(
        [str(python), "-u", str(repo / "main.py")], cwd=str(repo),
        env=child_environment(repo), stdin=None, stdout=None, stderr=None,
        shell=False, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
    )


class ReviewLease:
    """One review window per repository; OS locks release after a crash."""

    def __init__(self, state_dir: Path):
        self.directory = state_dir
        self.stream = None

    def __enter__(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        _ordinary(self.directory, directory=True)
        path = self.directory / "review.lock"
        if path.exists() or _linked(path):
            _ordinary(path)
        fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
        self.stream = os.fdopen(fd, "r+b", buffering=0)
        try:
            if os.fstat(fd).st_nlink > 1:
                raise ReviewError("The review lock is linked to another file.")
            if os.fstat(fd).st_size == 0:
                self.stream.write(b"0")
            self.stream.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except Exception as exc:
            self.stream.close()
            self.stream = None
            if isinstance(exc, ReviewError):
                raise
            raise ReviewError("The upgrade review is already open for this Mark folder. Use that window.") from exc
        return self

    def __exit__(self, *_):
        if self.stream is not None:
            self.stream.close()
            self.stream = None


class ReviewController:
    """Testable non-GUI coordinator. No model-facing deployment method exists."""

    def __init__(self, store, guard, *, launcher=launch_mark):
        self.store = store
        self.guard = guard
        self.launcher = launcher
        self.child = None
        self.launched_id = None
        self.launched_at = None
        self._exit_handled = False

    def view(self, proposal_id: str) -> dict:
        proposal = self.store.get_proposal(proposal_id)
        return {
            "summary": self.store.summary(proposal_id),
            "validation": self.store.validate(proposal_id),
            "diff": self.store.diff(proposal_id),
            "model_note": proposal.get("model_note", ""),
        }

    def apply_reviewed(self, proposal_id: str, expected_digest: str) -> dict:
        self.guard.require_stopped()
        receipt = self.store.apply(proposal_id, expected_digest)
        try:
            self.child = self.launcher(self.store.repo)
            self.launched_id = proposal_id
            self.launched_at = time.monotonic()
            self._exit_handled = False
        except Exception as exc:
            # Failed launch means the source update remains recorded. Restore
            # only when no Mark process is present and file fingerprints match.
            try:
                self.guard.require_stopped()
                restored = self.store.rollback(proposal_id, expected_digest)
            except Exception:
                raise ReviewError(
                    "The upgrade was applied, but Mark could not be started. Recovery is still pending. "
                    "Close any Mark processes and use Restore previous files in this window."
                ) from exc
            return {"result": "launch_failed_restored", "receipt": restored,
                    "message": "Mark could not be launched. The previous source files were restored. Use your usual Mark shortcut."}
        return {"result": "awaiting_owner_check", "receipt": receipt,
                "message": "Mark has been launched. Check startup and the changed feature, then choose Keep this version. "
                           "A running process alone is not a health check."}

    def keep_reviewed(self, proposal_id: str, expected_digest: str) -> dict:
        if self.child is not None and self.launched_id == proposal_id:
            if self.child.poll() is not None:
                raise ReviewError("The launched Mark process has exited. Restore the previous files before continuing.")
        else:
            self.guard.require_running()
        receipt = self.store.confirm_working(proposal_id, expected_digest)
        return {"result": "kept_by_owner", "receipt": receipt,
                "message": "Version kept after your startup/feature check. No automated functional test is being claimed."}

    def restore_reviewed(self, proposal_id: str, expected_digest: str) -> dict:
        self.guard.require_stopped()
        receipt = self.store.rollback(proposal_id, expected_digest)
        self._exit_handled = True
        return {"result": "restored", "receipt": receipt,
                "message": "Previous source files restored. Start Mark with your usual shortcut."}

    def recover_stopped(self) -> dict:
        self.guard.require_stopped()
        receipt = self.store.recover()
        self._exit_handled = True
        return {"result": "recovered", "receipt": receipt,
                "message": "Recovery finished. Read the recorded state, then start Mark with your usual shortcut."}

    def child_exited_unconfirmed(self) -> bool:
        if self.child is None or self._exit_handled or self.child.poll() is None:
            return False
        current = self.store.current_transaction()
        return bool(current and current.get("id") == self.launched_id
                    and current.get("state") == "applied_pending_review")

    def recover_child_exit(self) -> dict:
        self._exit_handled = True
        current = self.store.current_transaction()
        if not current or current.get("id") != self.launched_id or current.get("state") != "applied_pending_review":
            return {"result": "no_pending_child_update", "message": "No unconfirmed child update remains."}
        self.guard.require_stopped()
        receipt = self.store.rollback(current["id"], current["digest"])
        return {"result": "child_exited_restored", "receipt": receipt,
                "message": "Mark exited before you kept this version. Previous source files were restored. "
                           "This does not identify the cause of the exit. Use your usual shortcut to restart."}


class UpgradeWindow:
    def __init__(self, root, controller: ReviewController, proposal_id: str | None):
        import tkinter as tk
        from tkinter import ttk, messagebox
        from tkinter.scrolledtext import ScrolledText

        self.tk, self.ttk, self.messagebox = tk, ttk, messagebox
        self.root, self.controller = root, controller
        self.events: queue.Queue = queue.Queue()
        self.busy = False
        self.selected_id = proposal_id
        self.review_digest = None
        self.ids: list[str] = []
        self.notice = ""
        self.latest_transaction = None
        root.title("Mark — Upgrade Review")
        root.geometry("1080x790")
        root.minsize(850, 630)
        root.configure(bg="#101820")
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("TFrame", background="#101820")
        style.configure("TLabel", background="#101820", foreground="#e5edf3")
        style.configure("TCheckbutton", background="#101820", foreground="#e5edf3")
        style.map("TCheckbutton", background=[("active", "#172531")])
        style.configure("TButton", padding=(10, 7))
        outer = ttk.Frame(root, padding=16)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Review a source upgrade", font=("Segoe UI", 19, "bold")).pack(anchor="w")
        ttk.Label(outer, text="Prepare in Mark → review here → close Mark normally → approve the exact version",
                  font=("Segoe UI", 10)).pack(anchor="w", pady=(4, 12))
        ttk.Label(outer, text=str(controller.store.repo), foreground="#9cb2c5").pack(anchor="w")

        chooser = ttk.Frame(outer)
        chooser.pack(fill="x", pady=(12, 8))
        ttk.Label(chooser, text="Proposal").pack(side="left", padx=(0, 8))
        self.choice = ttk.Combobox(chooser, state="readonly", width=78)
        self.choice.pack(side="left", fill="x", expand=True)
        self.choice.bind("<<ComboboxSelected>>", self.select)
        self.refresh_button = ttk.Button(chooser, text="Refresh", command=self.refresh)
        self.refresh_button.pack(side="left", padx=(8, 0))

        self.tabs = ttk.Notebook(outer)
        self.tabs.pack(fill="both", expand=True, pady=(4, 10))
        self.texts = {}
        for name in ("Review", "Changes", "Recovery"):
            frame = ttk.Frame(self.tabs)
            self.tabs.add(frame, text=name)
            text = ScrolledText(frame, wrap="word" if name != "Changes" else "none", font=("Consolas", 10),
                                bg="#0b1218", fg="#dce8f0", insertbackground="#ffffff", relief="flat")
            text.pack(fill="both", expand=True)
            text.configure(state="disabled")
            self.texts[name] = text

        self.reviewed = tk.BooleanVar(value=False)
        self.checked = tk.BooleanVar(value=False)
        ttk.Checkbutton(outer, variable=self.reviewed,
                        text="I reviewed this change. I understand that its pre-install checks are static only.").pack(anchor="w")
        ttk.Checkbutton(outer, variable=self.checked,
                        text="After restart, I checked that Mark starts and the changed feature works.").pack(anchor="w", pady=(5, 10))
        buttons = ttk.Frame(outer)
        buttons.pack(fill="x")
        self.apply_button = ttk.Button(buttons, text="Approve & Start Mark", command=self.apply)
        self.apply_button.pack(side="left")
        self.keep_button = ttk.Button(buttons, text="Keep this version", command=self.keep)
        self.keep_button.pack(side="left", padx=8)
        self.restore_button = ttk.Button(buttons, text="Restore previous files", command=self.restore)
        self.restore_button.pack(side="left")
        self.recover_button = ttk.Button(buttons, text="Recover interrupted update", command=self.recover)
        self.recover_button.pack(side="right")
        self.status = tk.StringVar(value="Loading proposals…")
        ttk.Label(outer, textvariable=self.status, wraplength=1020, foreground="#8ed6bf").pack(anchor="w", pady=(12, 0))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()
        root.after(150, self.drain)
        root.after(600, self.monitor)

    def set_text(self, name, content):
        widget = self.texts[name]
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.configure(state="disabled")

    def set_busy(self, value: bool):
        self.busy = value
        for button in (self.apply_button, self.keep_button, self.restore_button,
                       self.recover_button, self.refresh_button):
            button.configure(state="disabled" if value else "normal")
        self.choice.configure(state="disabled" if value else "readonly")

    def submit(self, function, callback=None, message="Working…"):
        if self.busy:
            return
        self.set_busy(True)
        self.status.set(message)
        def work():
            try:
                value = function()
            except Exception as exc:
                self.events.put((False, str(exc), callback))
            else:
                self.events.put((True, value, callback))
        # A file transaction is allowed to finish if a GUI callback fails.
        threading.Thread(target=work, name="mark-upgrade-review", daemon=False).start()

    def drain(self):
        try:
            ok, value, callback = self.events.get_nowait()
        except queue.Empty:
            pass
        else:
            self.set_busy(False)
            if ok:
                if callback:
                    callback(value)
                else:
                    self.notice = value.get("message", "Operation completed.")
                    self.status.set(self.notice)
                    self.refresh()
            else:
                self.status.set(value)
                self.messagebox.showerror("Mark upgrade", value, parent=self.root)
        self.root.after(150, self.drain)

    def refresh(self):
        if self.busy:
            return
        def read():
            return self.controller.store.list_proposals(limit=64), self.controller.store.current_transaction()
        self.submit(read, self.loaded, "Reading saved proposals…")

    def loaded(self, data):
        proposals, transaction = data
        self.latest_transaction = transaction
        self.ids = [item["id"] for item in proposals]
        self.choice["values"] = [
            f"{item['id'][:10]}  |  {item.get('status', item.get('state', 'prepared'))}  |  {item.get('goal', '')[:90]}"
            for item in proposals
        ]
        self.set_text("Recovery", (
            "This window uses saved originals and a persistent transaction journal.\n"
            "Close Mark before restoring files. Existing edits that do not match the journal are preserved; "
            "recovery will stop and explain the conflict.\n\n"
            "Restoring source files does not undo messages, account activity, configuration changes, "
            "or other effects of running code. Dependencies and data migrations are outside this version.\n\n"
            "If this window closes during an unfinished review, reopen it with the recovery command in README.md.\n\n"
            "Latest transaction:\n" + json.dumps(transaction, indent=2, ensure_ascii=False)
        ))
        if self.selected_id not in self.ids:
            self.selected_id = transaction.get("id") if transaction and transaction.get("id") in self.ids else (self.ids[0] if self.ids else None)
        if self.selected_id is not None:
            self.choice.current(self.ids.index(self.selected_id))
            self.select()
        else:
            self.review_digest = None
            self.set_text("Review", "No proposals yet. Ask Mark: 'Prepare the self-upgrade demo, then open its review.'\n\n"
                          "You can also use Recover interrupted update if a saved update needs recovery.")
            self.set_text("Changes", "No selected proposal.")
            self.status.set("No upgrade is selected.")

    def select(self, _event=None):
        if self.busy:
            return
        index = self.choice.current()
        if not 0 <= index < len(self.ids):
            return
        self.selected_id = self.ids[index]
        self.review_digest = None
        self.reviewed.set(False)
        self.checked.set(False)
        self.submit(lambda: self.controller.view(self.selected_id), self.show_view, "Checking the selected proposal…")

    def show_view(self, view):
        summary = view["summary"]
        self.review_digest = summary["digest"]
        text = (
            "PROPOSAL\n" + summary["id"] + "\n\n"
            "GOAL\n" + str(summary.get("goal", "")) + "\n\n"
            "DRAFT EXPLANATION (NOT VERIFIED)\n" + str(view.get("model_note", "")) + "\n\n"
            "EXACT VERSION FINGERPRINT\n" + summary["digest"] + "\n\n"
            "BEFORE YOU APPROVE\n"
            "Read the Changes tab. Candidate code has not been executed by this manager. "
            "Syntax and static interface checks cannot prove that generated Python is correct or safe.\n\n"
            "Close Mark normally and leave this window open. Approve & Start Mark applies only the "
            "displayed candidate, then starts the normal main.py in your existing environment. "
            "It does not install dependencies.\n\n"
            "After launch, check Mark and the feature yourself before selecting Keep this version. "
            "If the child process exits before you keep it, this window attempts to restore the "
            "previous source after confirming Mark has stopped. An unrelated startup/API failure "
            "is not proof that the patch caused it.\n\n"
            "SUMMARY\n" + json.dumps(summary, indent=2, ensure_ascii=False) + "\n\n"
            "STATIC CHECK REPORT\n" + json.dumps(view["validation"], indent=2, ensure_ascii=False)
        )
        self.set_text("Review", text)
        self.set_text("Changes", view["diff"])
        state = summary.get("status", "prepared")
        fresh = view["validation"].get("baseline_matches", False)
        current = self.latest_transaction or {}
        self.apply_button.configure(state="normal" if state == "prepared" and fresh else "disabled")
        self.keep_button.configure(state="normal" if state == "applied_pending_review" else "disabled")
        self.restore_button.configure(state="normal" if current.get("id") == summary["id"]
                                      and state not in {"prepared", "discarded", "rolled_back"} else "disabled")
        self.recover_button.configure(state="normal" if current and current.get("state") not in TERMINAL_STATES else "disabled")
        guidance = {
            "prepared": "Review the diff, close Mark normally, then approve this exact version." if fresh else "The live baseline changed. Prepare a fresh proposal before approval.",
            "applied_pending_review": "Check the restarted Mark and its changed feature, then Keep this version. Close Mark before restoring.",
            "kept": "This version was kept after your check. Source recovery remains available for the latest update.",
            "rolled_back": "This update was restored. Start Mark with your usual shortcut.",
            "discarded": "This proposal was discarded; it cannot be applied.",
        }.get(state, "This update is unfinished. Close Mark and use recovery.")
        self.status.set((self.notice + "\n" if self.notice else "") + guidance)

    def selected(self):
        if not self.selected_id or not self.review_digest:
            self.messagebox.showinfo("Mark upgrade", "Select and load a proposal first.", parent=self.root)
            return None
        return self.selected_id, self.review_digest

    def apply(self):
        selected = self.selected()
        if self.busy or not selected:
            return
        if not self.reviewed.get():
            self.messagebox.showinfo("Review required", "Read the diff and select the first checkbox before approving.", parent=self.root)
            return
        self.submit(lambda: self.controller.apply_reviewed(*selected), message="Checking Mark is stopped, then applying the reviewed version…")

    def keep(self):
        selected = self.selected()
        if self.busy or not selected:
            return
        if not self.checked.get():
            self.messagebox.showinfo("Check Mark first", "Check that Mark starts and the changed feature works, then select the second checkbox.", parent=self.root)
            return
        self.submit(lambda: self.controller.keep_reviewed(*selected), message="Recording your check of this exact version…")

    def restore(self):
        selected = self.selected()
        if self.busy or not selected:
            return
        if self.messagebox.askyesno("Restore previous source", "Close Mark first. Restore the source files saved before the selected update?", parent=self.root, default="no"):
            self.submit(lambda: self.controller.restore_reviewed(*selected), message="Checking stopped processes and restoring saved source…")

    def recover(self):
        if self.busy:
            return
        if self.messagebox.askyesno("Recover interrupted update", "Close Mark first. Recover the latest unfinished source update from its journal?", parent=self.root, default="no"):
            self.submit(self.controller.recover_stopped, message="Checking stopped processes and recovering the saved transaction…")

    def monitor(self):
        if not self.busy:
            try:
                exited = self.controller.child_exited_unconfirmed()
            except Exception as exc:
                exited = False
                self.status.set("Startup review needs attention: " + str(exc))
            if exited:
                self.submit(self.controller.recover_child_exit, message="Mark exited before confirmation; checking whether source recovery can proceed…")
        self.root.after(600, self.monitor)

    def close(self):
        if self.busy:
            self.messagebox.showinfo("Operation in progress", "Wait for the current update or recovery operation to finish.", parent=self.root)
            return
        try:
            transaction = self.controller.store.current_transaction()
        except Exception:
            transaction = {"state": "recovery_required"}
        if transaction and transaction.get("state") not in TERMINAL_STATES:
            if not self.messagebox.askokcancel(
                "An update still needs review",
                "An update is unfinished. Closing this window leaves its recovery record pending "
                "and stops startup monitoring. Reopen the review window to keep or restore it. Close anyway?",
                parent=self.root, default="cancel",
            ):
                return
        self.root.destroy()


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description="Review or recover Mark source upgrades. Approval is available only in the local window.")
    value.add_argument("--repo", type=Path, required=True)
    value.add_argument("--proposal", help="Exact saved proposal ID to review")
    value.add_argument("--parent-pid", type=int, help="Mark process which opened this window; must stop before applying")
    value.add_argument("--status", action="store_true", help="Print read-only saved proposal/transaction status; do not open a window")
    return value


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        if not args.repo.is_absolute():
            raise ReviewError("--repo must be the full Mark repository path.")
        _ordinary(args.repo, directory=True)
        repo = args.repo.resolve(strict=True)
        if args.parent_pid is not None and not 0 < args.parent_pid < 2**32:
            raise ReviewError("The parent process ID is invalid.")
        if args.proposal is not None and not re.fullmatch(r"[0-9a-f]{32}", args.proposal):
            raise ReviewError("Use the complete proposal ID returned by Mark.")
        runtime = load_runtime(repo)
        store = runtime.UpgradeStore(repo)
        if args.status:
            data = {"version": VERSION, "repo": str(repo), "state_directory": str(store.state_dir),
                    "proposals": store.list_proposals(limit=64), "transaction": store.current_transaction(),
                    "scope": "Saved status only. No processes, UI, network, candidate imports or file changes."}
            if args.proposal:
                data["selected"] = store.summary(args.proposal)
            print(json.dumps(data, indent=2, ensure_ascii=True))
            return 0
        verify_environment(repo)
        expected = repo / "tools" / "mark_upgrade_review.py"
        if Path(__file__).resolve() != expected.resolve():
            raise ReviewError("Open the installed tools/mark_upgrade_review.py from this Mark folder.")
        _ordinary(expected)
        try:
            import tkinter as tk
        except ImportError as exc:
            raise ReviewError("Tkinter is missing. Modify your official Python installation to include Tcl/Tk; do not pip install tkinter.") from exc
        store.initialize()
        with ReviewLease(store.state_dir):
            try:
                root = tk.Tk()
            except tk.TclError as exc:
                raise ReviewError("The review window could not open. Use the logged-in Windows desktop session.") from exc
            UpgradeWindow(root, ReviewController(store, ProcessGuard(repo, args.parent_pid)), args.proposal)
            root.mainloop()
        return 0
    except Exception as exc:
        print("Mark upgrade review: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

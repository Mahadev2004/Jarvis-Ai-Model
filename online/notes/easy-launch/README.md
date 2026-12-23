# Mark Easy Launch Pack — 1.0

Prepared **25 October 2026** for the Windows Mark/JARVIS installation discussed
in this conversation. Keep this pack for installation **after the current
environment and plugin packages are working**.

## What everyday use becomes

- Double-click **Start Jarvis** on the desktop.
- Or open **Mark JARVIS** from the Windows Start menu.
- Or, while already in the Mark folder, run `./jarvis.cmd` (PowerShell:
  `.\jarvis.cmd`).

The launcher selects the repository's **`.venv-mark`** environment and starts
`main.py` in the correct working folder. Manual environment activation is not
required. It never substitutes a different global Python interpreter.

The console stays visible while Mark runs. Minimize it during use; closing it
can terminate Mark. When a normal double-click launch fails, the launcher keeps
the error visible with a keypress prompt. Closing Mark normally ends the launcher.

This is a Windows launcher addon, not a new Mark plugin or a replacement
assistant. It uses Python's standard library and built-in Windows PowerShell.
It adds no model download, GPU framework, Windows service, automatic sign-in
startup, account connection, global PATH entry, or PowerShell profile change.
There is a small waiting Python parent process while Mark runs, which exits
with Mark; there is no always-running service.

## Prerequisites for the later installation

1. Windows and a working Python 3.11+ installation.
2. Your existing Mark source folder containing `main.py`.
3. A working, isolated `.venv-mark` folder inside that repository.
4. Mark and plugin dependencies installed in that environment.

For the current laptop, the repository is:

```text
%USERPROFILE%\Mark-LV
```

The launcher uses:

```text
%USERPROFILE%\Mark-LV\.venv-mark\Scripts\python.exe
```

Finish the earlier dependency/environment repair and the Workstation validator
compatibility fix first. This pack does not create a virtual environment,
install dependencies, or modify the Workstation validator. Optional local voice,
wake-word and model packages must be installed into `.venv-mark` when needed.

## Install later

Keep the ZIP at `C:\Sahil\Ai_models\mark-lvi-easy-launch-pack.zip` alongside the
other packages. Extract it to a separate folder. Open PowerShell in the extracted
directory that contains **`install_pack.py`**.

Close any running Mark instance before installing. The installer uses only the
standard library, so your normal `python` command can run it; it separately checks
the selected `.venv-mark` interpreter.

### Preview the changes

```powershell
python .\install_pack.py --repo "%USERPROFILE%\Mark-LV"
```

This is a read-only preflight: it inspects the environment, payload hashes and
existing shortcut properties. It does not start Mark or change its files.

### Install

```powershell
python .\install_pack.py --repo "%USERPROFILE%\Mark-LV" --apply
```

The same checks run before installation. Identical files and matching shortcuts
are left unchanged. If a destination differs, installation stops before copying
any launcher payload. Review the named differences. To deliberately replace them
with backups, use:

```powershell
python .\install_pack.py --repo "%USERPROFILE%\Mark-LV" --apply --replace
```

An existing **Start Jarvis** shortcut created with the earlier one-time command
can differ from this pack's shortcut. The preflight reports that difference; the
replacement option preserves its original bytes.

The installer creates these entries:

| Location | Item |
| --- | --- |
| Mark repository | `jarvis.cmd` |
| Mark repository's `tools` folder | `mark_launcher.py` |
| Your actual Windows Desktop | `Start Jarvis.lnk` |
| Your per-user Start-menu Programs folder | `Mark JARVIS.lnk` |

Windows resolves your Desktop and Start-menu locations, including a redirected
Desktop. If `config\jarvis.ico` exists in Mark, it is used for the shortcuts;
otherwise the environment's Python icon is used. No icon or Mark core source is
copied into this pack.

For changed entries, backups and an installation receipt are saved under:

```text
Mark-LV\plugin_pack_backups\easy-launch-<timestamp>-<id>\
```

No administrator elevation, execution-policy change, scheduled task or global
Python package change is requested. If Windows policy blocks shortcut creation,
the installer reports the error instead of attempting a policy bypass.

## Check the setup and launch

From PowerShell:

```powershell
Set-Location -LiteralPath "%USERPROFILE%\Mark-LV"
.\jarvis.cmd --check
```

This checks the selected paths, interpreter isolation, and installation metadata
for Google Gen AI, PyQt6, NumPy and sounddevice. It does not import those packages
or start the GUI, microphone, or account connections. A passed check is not a
complete hardware, DLL or live-model test.

For a dependency report:

```powershell
.\jarvis.cmd --doctor
```

This adds `python -m pip check` inside `.venv-mark`, with a 60-second timeout. It
reports conflicts; it does not automatically change package versions.

For a normal launch:

```powershell
.\jarvis.cmd
```

Or double-click **Start Jarvis** on the desktop. No terminal typing is required
for this daily route. The pack does not prevent multiple simultaneous launches;
start one Mark session at a time.

## Troubleshooting

| Message or symptom | Action |
| --- | --- |
| `.venv-mark` missing | Complete the environment-creation and dependency-installation steps first. |
| Environment includes system/user packages | Use an isolated `.venv-mark` without `--system-site-packages`. |
| A core dependency is `MISSING` | Install the repository requirements into `.venv-mark`, not global Python. |
| `--doctor` reports conflicts | Keep its output for review; do not blindly downgrade shared dependencies. |
| `main.py` or launcher file missing | Check the selected repository or rerun this pack's preflight. |
| Existing files or shortcuts differ | Review preflight and choose backed-up replacement only for the entries you intend to replace. |
| Mark reports a plugin, account, audio or model error | The launcher has reached the app. Inspect that app-specific error in the visible console. |
| Repo was moved | Recreate its virtual environment in the new location and reinstall the shortcuts for that repository. |
| Double-click starts two sessions | Close the extra instance; duplicate-session locking is not part of this pack. |

## Recovery or removal

The receipt records `new`, `replace` and `unchanged` entries, installed hashes,
and the exact backup path for each replaced entry. Keep Mark closed while
recovering files. The installer attempts file rollback after a failed apply and
saves `failed_install.json` when possible; any destination changed after it was
written is preserved for manual review. Installation is not a filesystem-wide
transaction.

To undo a successful installation, inspect its `receipt.json`. Remove only the
entries marked `new` whose current bytes still match their `installed_sha256`.
For entries marked `replace`, restore their corresponding `backup_file` only
after preserving later local edits. Leave `unchanged` entries alone: matching
pre-existing files are not assumed to belong to this installation. Use
`Get-FileHash -Algorithm SHA256 -LiteralPath "EXACT_PATH_FROM_RECEIPT"` to compare
a file before removing or restoring it. The receipt is information for a human;
this pack does not execute arbitrary paths read from a receipt.

Never remove the repository, `.venv-mark`, `tools` directory, existing plugins,
account configuration, or research outputs merely to remove this launcher.

## Validation and sources

See **VALIDATION.md** for the completed offline checks and the native Windows
checks still needed on the laptop. The source and regression tests are included.

- Python virtual environments and direct interpreter invocation:
  https://docs.python.org/3.11/library/venv.html
- Microsoft Windows Script Host shortcut creation and working directories:
  https://learn.microsoft.com/en-us/troubleshoot/windows-client/admin-development/create-desktop-shortcut-with-wsh
- Windows command processor behavior:
  https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/cmd
- Existing assistant repository: https://github.com/FatihMakes/Mark-LVI

These launcher utilities are prepared for your existing Mark installation.
Mark and its third-party software remain separate installations.

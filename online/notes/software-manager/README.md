# Mark Software Manager — 1.0

Prepared 25 October 2026 for the Windows Mark installation in this conversation.

## Purpose and current scope

This upgrade adds the native `software_manager` tool. It gives Mark a practical
route from a task to software candidates, live Windows package metadata, a
reviewable installation plan and a checked installation result.

The existing assistant model understands the user's task and explains choices.
The plugin supplies the facts and executes a narrow installation operation.
An installed plugin does not add a stronger model, a universal desktop agent,
or automatic competence inside every application.

| Stage | Implemented behavior |
| --- | --- |
| Understand the task | Tool instructions tell the existing model to use the user's context and ask only material workload/budget questions. |
| Suggest candidates | Static starting lists cover video, recording, audio, images, coding, 3D and documents. They are not an exhaustive or continuously researched ranking. |
| Check current options | WinGet `search` and `show` retrieve current catalog data. The model should use its existing web search and official vendor pages for current price, requirements and suitability. |
| Check resources | Local profile reports available/total physical RAM on Windows, logical CPU count and free system-drive space. GPU/VRAM is not probed; use the user's known hardware or Windows Task Manager. |
| Prepare | Save exact package ID, version, architecture, requested scope, source identity, complete metadata and a preview. No application is installed at this step. |
| Approve and install | One actual Mark HUD confirmation starts one fixed-argument WinGet attempt. Windows may separately request administrator consent or installer interaction. |
| Verify | A fresh WinGet JSON inventory must identify the selected package and exact version. A zero installer exit code alone is insufficient. |
| First launch / project setup | Separate work using the existing app/desktop tools and an application-specific check. This pack does not configure arbitrary application preferences, extensions, projects, accounts or licences. |

It supports the documented **WinGet community source**. Microsoft Store purchases,
unlisted vendor installers, cracked applications, driver/firmware updates, login,
licence activation and automatic reboots are not implemented. An application can
be available in WinGet yet still require its own paid licence or account.

## Included files

The installer copies exactly these files:

- `plugins/software_manager.py`
- `plugins/_software_runtime.py`
- `plugins/_software_catalog.py`
- `plugins/_workspace.py` — the unchanged shared workspace helper already used by the other packs
- `tools/diagnose_desktop_actions.py`

No Mark core file, existing action, WhatsApp plugin, account setting, environment
or requirement file is replaced. Matching shared files are left unchanged.
The runtime uses Python's standard library and existing Mark interfaces; there
are no new pip packages, model downloads, GPU frameworks or background services.
WinGet/App Installer must be available separately on Windows.

## Install

Save `mark-lvi-software-manager-pack.zip` in `C:\Sahil\Ai_models`. Close Mark.
Use PowerShell; manual virtual-environment activation is unnecessary:

```powershell
& {
    $ErrorActionPreference = "Stop"
    $MarkRepo = "%USERPROFILE%\Mark-LV"
    $MarkPython = Join-Path $MarkRepo ".venv-mark\Scripts\python.exe"
    $PackZip = "C:\Sahil\Ai_models\mark-lvi-software-manager-pack.zip"

    if (-not (Test-Path -LiteralPath $MarkPython -PathType Leaf)) {
        throw "Mark's .venv-mark interpreter was not found."
    }
    if (-not (Test-Path -LiteralPath $PackZip -PathType Leaf)) {
        throw "Save the Software Manager ZIP in C:\Sahil\Ai_models first."
    }

    $Stage = Join-Path "C:\Sahil\Ai_models" (
        "Mark-software-setup-" + (Get-Date -Format "yyyyMMdd-HHmmss")
    )
    Expand-Archive -LiteralPath $PackZip -DestinationPath $Stage
    $Pack = Join-Path $Stage "mark-lvi-software-manager-pack"

    & $MarkPython "$Pack\install_pack.py" --repo $MarkRepo --apply
    if ($LASTEXITCODE -ne 0) {
        throw "Installation stopped. Send the error above."
    }

    & $MarkPython "$Pack\validate_pack.py" --repo $MarkRepo
    if ($LASTEXITCODE -ne 0) {
        throw "Import/schema validation failed. Send the output above."
    }

    & $MarkPython "$MarkRepo\tools\diagnose_desktop_actions.py" --repo $MarkRepo
    if ($LASTEXITCODE -ne 0) {
        throw "Desktop diagnostic could not finish. Send the output above."
    }

    Write-Host "Software Manager installed; application installation remains untested." -ForegroundColor Green
}
```

For a read-only installer preview, omit `--apply`. If a destination differs,
the installer stops before changing it. Review the conflict before deliberately
using `--apply --replace`; replacements are backed up. Do not use `--replace`
to bypass a missing first-party core API.

Start Mark with its existing shortcut. Confirm `software_manager` is ON in
**PLUGINS**. In **PLUGIN SETTINGS → Workspace skills**, use your existing
workspace (`C:\Sahil\Workspace` in your latest screenshot), provided that folder
exists. Save. Reopen Mark after enabling the newly installed tool so the model
receives its declaration.

The tool is marked `tier=core`, but a tight local-model tool budget can still
exclude it. Its ON switch alone does not prove the active model received it.

## First test: no application installation

Ask Mark:

> Use software_manager doctor, then profile. Show whether WinGet is available and my current available RAM and disk space.

Doctor is offline and does not inspect accounts. Search/show are separate
network/catalog checks:

> I need a free editor for short 1080p videos with captions and simple effects. Use software_manager to compare Shotcut and Kdenlive for my i5-12450HX, 16 GB RAM and RTX 3050 6 GB. Check current package availability and official requirements. Recommend one and explain the tradeoff. Prepare no installation yet.

For this laptop, a short HD editing trial is a reasonable initial target.
Both vendors currently list 8 GB installed RAM for HD and 16 GB for 4K, and
recommend proxy/preview controls on constrained systems. The user's previously
reported 5.45 GB *available* memory is a workload snapshot, not the same measure
as a vendor's installed-RAM requirement. A 6 GB GPU does not guarantee smooth
timeline playback or remove CPU/RAM limits.

After selecting an application:

> Prepare the exact current Shotcut installation plan using software_manager. Show the package ID, version, publisher/source and licence information, then put the installation approval on screen.

The model should call `show`, use the returned version in `prepare_install`, and
then call `install` with the returned `job_id`. Review the preview and press
Mark's HUD **CONFIRM** for that exact selection. Some installers also show a
Windows UAC or their own setup window; Mark does not supply administrator consent.

Ask for `status` using that job ID after the request. Installation runs on the
confirmation worker; keep Mark running while it completes. Its completion
notification is best effort, while the saved receipt is authoritative.

After a verified installation, use Mark's existing `open_app` action to open
the named application. Check that the actual window opens. For a video editor,
import a short sample, set the intended resolution/frame rate, try proxy/preview
settings where needed and export a short clip. These application-specific steps
must be checked before calling the workstation ready. A new CLI/PATH entry may
require restarting Mark after installation.

## Exact tool examples

These are tool arguments, not PowerShell commands. Replace returned identifiers
and versions with actual results; no example authorizes an installation.

```json
{"action":"shortlist","task":"video_editing"}
```

```json
{"action":"search","query":"Shotcut"}
```

```json
{"action":"show","package_id":"Meltytech.Shotcut"}
```

```json
{"action":"prepare_install","package_id":"Meltytech.Shotcut","version":"EXACT_VERSION_FROM_SHOW","scope":"default"}
```

```json
{"action":"install","job_id":"EXACT_JOB_ID_FROM_PREPARE"}
```

```json
{"action":"status","job_id":"EXACT_JOB_ID_FROM_PREPARE"}
```

```json
{"action":"verify","job_id":"EXACT_JOB_ID_FROM_PREPARE"}
```

`default` allows WinGet to choose a supported installation scope; `user` and
`machine` are explicit alternatives. Scope is never silently changed after
review. Installed-package export does not establish scope, so receipts always
state that scope itself is unverified. Apps already registered are reported
without starting an installer, and existing versions are not upgraded.

## Failure and recovery

Receipts and previews are stored under:

```text
<Workspace>\jarvis_outputs\software_manager\
```

Installation coordination uses two small files in Mark's `config` directory:
`software_manager.lock` and `software_manager_guard.json`. These are separate
from API/account configuration. The lock serializes installation operations
across processes using this same Mark repository; it does not coordinate other
applications or separate copies of Mark.

| Situation | Correct next step |
| --- | --- |
| WinGet missing | Install/update Microsoft's App Installer from Microsoft Store, then restart Mark. Do not use pip for WinGet. |
| Source terms need review | In PowerShell run `winget search --query Shotcut --source winget`, review the displayed terms, and retry the read. Reads do not automatically accept new source terms. |
| Source identity mismatch | Inspect `winget source list` and `winget source export --name winget`; this pack does not reset your sources. |
| No exact version/applicable installer | Inspect current `show` output and prepare a supported version/scope. |
| Package metadata/preview changed | Prepare and review a new plan; the older approval does not apply. |
| Another confirmation waiting | Finish or cancel the existing HUD confirmation, then ask again. |
| Nonzero installer result, timeout or missing inventory match | Read the receipt/log and use `verify`. Do not automatically repeat installation. |
| Mark closed during install | Treat the attempt as uncertain. Windows installer children may still be running; do not assume Mark's exit cancelled them. |
| App listed but fails to open | Registration is established, but launch/setup needs app-specific diagnosis. |

The install observation limit is 30 minutes. On timeout the plugin stops the
WinGet process it started, but cannot claim that elevated/descendant installers
also stopped or that changes were rolled back. An unresolved guard blocks new
installation attempts. Read-only reconciliation can record whether the exact
package/version now appears, but does not prove that an installer has stopped.

If you have inspected Windows and established that the interrupted installer is
no longer running, ask Mark to use `release_unknown` for the blocked job. It
shows a separate, explicit HUD acknowledgment of that manual check. Releasing
the guard neither retries the old job nor uninstalls/rolls back anything. Each
saved plan still permits only one installation attempt.

Do not remove the guard merely because an installation takes time. There is no
automatic uninstall or general undo: removal would not reliably restore prior
dependencies, settings and file associations.

## WhatsApp: diagnose the actual sending route

The earlier pack's `whatsapp_connect` is a manual-send handoff: it prepares a
message and opens the official `wa.me` flow. Its status says `can_send: false`.
Mark's original `actions/send_message.py` is a separate native action.

In the repository reviewed here, the original sender expects
`plugins/_whatsapp_core.py`, which is absent. When that driver is unavailable,
the original action falls back to timed desktop keystrokes without reading back
the target conversation. The user's laptop may differ, so the supplied diagnostic
checks its actual files without sending anything:

```powershell
& "%USERPROFILE%\Mark-LV\.venv-mark\Scripts\python.exe" `
  "%USERPROFILE%\Mark-LV\tools\diagnose_desktop_actions.py" `
  --repo "%USERPROFILE%\Mark-LV"
```

It reports interpreter identity, dependency metadata, file presence/static
sender behavior and WinGet availability. It does not import desktop automation,
open WhatsApp, read chats/session files/configuration, install software or send
messages. It does not claim authentication or actual runtime health.

To choose the repair, retain one existing failure's `[JARVIS]` tool-call lines,
subsequent `[SendMessage]` lines through the final status, and whether the user
uses WhatsApp Desktop or Web. Redact contact details/message text. A
`status=started` response is not a completed send. This upgrade does not claim
to fix automatic WhatsApp sending; a real account/window test and the appropriate
driver remain separate work.

## Validation and practical limits

See the ZIP's `VALIDATION.md` for executed test results. Offline tests use native
Mark validation, the real Gemini schema class, temporary files and simulated
WinGet responses. The build host is Linux. Native Windows WinGet/UAC, real
software installation, GUI launch and the user's WhatsApp account have not been
tested here.

Search/show text is bounded and treated as untrusted data. There is no invented
WinGet JSON flag for these commands. Installation verification uses the real
documented JSON export format and retains only matching package entries.
WinGet may omit apps it cannot correlate to its catalog, so absent/mismatched
entries remain unverified. The verification is registration evidence, not a
binary-integrity scan, licence check or performance benchmark.

Plans last one hour; the existing HUD confirmation lasts about 90 seconds.
Metadata reads generally have 45-second process limits and inventory reads
90 seconds. Captured stdout/stderr each use at most 256 KiB; logs can approach
512 KiB plus headers. Plans/previews persist without an automatic retention
policy. Software installers and project/media files dominate disk consumption;
the plugin itself has no large model assets.

The new tool has no arbitrary shell, custom installer arguments, source-editing,
hash-check bypass or automatic reboot action. It uses normal account privileges.
Its file guards are not an OS sandbox against a hostile process with the same
Windows-user access; other existing Mark actions retain their own behavior.

## Sources

- WinGet overview and Windows UAC behavior: https://learn.microsoft.com/en-us/windows/package-manager/winget/
- Search: https://learn.microsoft.com/en-us/windows/package-manager/winget/search
- Package metadata: https://learn.microsoft.com/en-us/windows/package-manager/winget/show
- Installation options: https://learn.microsoft.com/en-us/windows/package-manager/winget/install
- Source identity/export: https://learn.microsoft.com/en-us/windows/package-manager/winget/source
- Installed-package JSON export and correlation limits: https://learn.microsoft.com/en-us/windows/package-manager/winget/export
- JSON schema: https://github.com/microsoft/winget-cli/blob/master/schemas/JSON/packages/packages.schema.2.0.json
- Return codes: https://github.com/microsoft/winget-cli/blob/master/doc/windows/package-manager/winget/returnCodes.md
- Source manifests: https://github.com/microsoft/winget-pkgs
- Shotcut requirements: https://shotcut.org/FAQ/
- Kdenlive requirements: https://docs.kdenlive.org/en/getting_started/installation.html
- WhatsApp click-to-chat behavior: https://faq.whatsapp.com/5913398998672934
- Mark base repository: https://github.com/FatihMakes/Mark-LVI

The upstream Mark licence is included unchanged in the ZIP. Review it before
redistribution, particularly commercial use. Third-party apps retain their own
licences; catalog availability does not make them free software.

# Mark Workstation Connect — v1.0

Prepared 2026-10-23 for the existing Mark assistant. This pack adds native Mark
plugins for the user's developer tools and communications, plus saved read
workflows and editable presentations inspired by the useful JARVIS-OS features.

The code is prepared and tested in the development workspace. It is not already
installed on the user's Windows laptop, and no real user account has been connected.

## Included tools

| Tool | Implemented capability |
| --- | --- |
| developer_connect | VS Code project/file/goto/diff; local Claude task preparation; interactive native Claude Code launch on Windows with no automatic prompt submission. |
| github_connect | Official GitHub CLI integration for account/repo/issues/PR reads; complete local PR preview; HUD-approved creation of a draft PR from existing remote branches. |
| mail_connect | Gmail OAuth read-only search/list/read; local email draft preparation, inspection, EML export and mail-client handoff. |
| whatsapp_connect | Official personal WhatsApp click-to-chat draft handoff to a supplied international number. Sending remains in WhatsApp. |
| workflow_jobs | Persistent single-worker queue for explicitly selected bounded research and code/document read steps; checkpoints, status, cancellation, explicit resume and export. |
| presentation_studio | Editable PPTX drafts with supplied bullets, tables, charts, speaker notes and citations; JSON plan rebuild and bounded structural inspection. |

The four existing tools `literature_research`, `coding_workbench`, `repo_inspector`
and `document_reader` are included so the read workflows have their dependencies.
The installer leaves identical files unchanged and does not remove other plugins.
It never edits `main.py`, `ui.py`, providers, account configuration or core modules.

This is a focused upgrade of Mark. It does not port the JARVIS-OS hosted multi-user
service, decorative HUD, macOS-only application adapters or entire presentation
redesign engine. Account integrations use their documented APIs/CLIs and are
adapted to Mark's native plugin contract.

## Install on Windows

Tested base: FatihMakes/Mark-LVI commit
`4d4035c1b40a3bc796ac63f2f1b6a99bc0dd334d`, Python 3.11 or newer.
The preflight checks the internal outcome, confirmation, discovery and settings
APIs, including the `core.outcome` module involved in the earlier startup issue.

1. Close JARVIS. Extract the ZIP to a folder separate from your repository.
2. Open PowerShell in the extracted `mark-lvi-workstation-connect-pack` folder.
3. Activate the same Python environment you use to start Mark.
4. Inspect the installation plan without changing the repository:

```powershell
python .\install_pack.py --repo "%USERPROFILE%\Mark-LV"
```

5. Apply the checked plan:

```powershell
python .\install_pack.py --repo "%USERPROFILE%\Mark-LV" --apply
```

If an existing destination file differs, the installer stops before copying any
payload. Review it before deliberately using `--apply --replace`; replaced files
are preserved under `Mark-LV/plugin_pack_backups/<timestamp-id>/`. Hashes are
checked before and during copying. A mid-installation failure leaves its plan
and backups for recovery; the whole installation is not a filesystem transaction.
The installer never downloads packages or logs into an account.

Optional packages, installed only for the capabilities you need:

```powershell
# Gmail OAuth and native credential storage
python -m pip install -r .\payload\requirements-communications.txt

# Editable PowerPoint creation
python -m pip install -r .\payload\requirements-presentations.txt

# PDF text reading
python -m pip install -r .\payload\requirements-documents.txt
```

VS Code/GitHub/Claude handoff, WhatsApp draft handoff and the workflow queue need
no extra Python packages beyond a compatible Mark installation. VS Code, native
Claude Code, GitHub CLI (`gh`) and Git are separate applications; the pack does
not install them automatically. Missing optional features fail with setup guidance
instead of rejecting every plugin at discovery.

6. Validate imports and local dependency inventory without starting the GUI,
   microphone, OAuth, keychain access or network requests:

```powershell
python .\validate_pack.py --repo "%USERPROFILE%\Mark-LV"
```

7. Restart JARVIS. Enable the desired tools in PLUGINS. Set **Workspace skills →
   Workspace folder** to an existing absolute project/documents folder. All local
   tool paths are relative to this folder. If using a small local model, its tool
   budget must include the new tools you want it to call.

If preflight reports missing `core/outcome.py` or another first-party module,
restore a compatible Mark revision; do not run `pip install core`. This pack does
not replace internal modules to conceal an incompatible checkout.

## Connect your applications

### VS Code

Use the official VS Code installation and ensure its `code` command is available.
Restart Mark after changing PATH. Ask:

> Check my developer connections, then open the my-app project in VS Code.

Detailed file/line/diff examples and Windows launcher handling are in
[DEVELOPER_CONNECT.md](DEVELOPER_CONNECT.md).

### Claude

This integration targets **Claude Code**, not the consumer Claude website or
desktop chat. Install the native CLI and complete its own account setup on your
laptop. Mark can prepare a task file, open it beside the project, and launch a
visible Windows Claude session using safe/plan mode. You submit the reviewed task
in Claude and retain its permission UI.

Mark does not observe the conversation, read Claude login tokens, auto-submit the
prompt or claim the coding job is finished. There is no headless editing worker
in this version. An interactive session uses the account/provider you configured
in Claude; it is not a new included model subscription.

### GitHub

Install the official GitHub CLI, then sign into the intended account on your laptop:

```powershell
gh auth login --hostname github.com --web
```

Ask Mark to check the GitHub connection and inspect a repository by `OWNER/REPO`.
It can read issues and PRs and prepare a complete local draft-PR preview. Publishing
that prepared draft uses Mark's actual HUD confirmation callback. The branches
must already exist remotely; this connector does not push code, fork, merge, delete
or post issue comments. Its one-attempt journal prevents blindly retrying a POST
after an ambiguous result. See [GITHUB_CONNECT.md](GITHUB_CONNECT.md).

### Gmail and other mail clients

The supported mailbox provider in this version is **Gmail**. Follow
[COMMUNICATIONS_CONNECT.md](COMMUNICATIONS_CONNECT.md) to enable the Gmail API,
create a Desktop OAuth client, choose the account, and store the read-only grant
in the native OS keyring. The account setup command is:

```powershell
python "%USERPROFILE%\Mark-LV\tools\connect_gmail.py" connect --client-json "%USERPROFILE%\Private\gmail-client.json"
```

The JSON path is an example: use your actual private downloaded client file
outside the repository and configured workspace. No password or token should be
pasted into Mark/chat. The setup guide explains Google's personal-project/test-user
requirements and possible grant expiry. The connector has no send/delete/archive
action and requests no write/send scope.

Local drafts can be exported as `.eml` or handed to a configured mail client.
This does not connect an Outlook/Microsoft 365 inbox and does not create a draft
on Gmail's server. Microsoft Graph mailbox access is a separate future adapter.

### Personal WhatsApp

Use your normal WhatsApp app or WhatsApp Web session. Supply the full international
number, including country code, when preparing a message. Mark stores the exact
draft briefly and opens the official `wa.me` handoff when asked. Review the recipient
and message, then send in WhatsApp yourself.

The connector does not read conversations, resolve contact names, verify that a
number belongs to a person, or confirm delivery. It does not use the Business Cloud
API. Mark's existing `send_message` WhatsApp automation remains a separate action;
this pack does not overwrite it. See [COMMUNICATIONS_CONNECT.md](COMMUNICATIONS_CONNECT.md).

## Background jobs and presentations

[WORKFLOW_JOBS.md](WORKFLOW_JOBS.md) contains runnable tool examples and recovery
rules. The queue handles fixed read operations, one job per workspace at a time.
Its checkpoints survive restart, but a queued collection needs a later plugin
invocation to wake the worker. Interrupted reads require explicit resume. Time
limits and cancellation are cooperative between calls, not a hard CPU/RAM limit.

[PRESENTATION_STUDIO.md](PRESENTATION_STUDIO.md) documents editable slide generation.
It verifies generated PPTX structure; inspect the layout in a viewer before
sharing. Supplied numerical values and citations are preserved, not fact-checked.

## Data and resource behavior

- No local LLM weights, GPU runtime or additional always-on service is installed.
- Connections become active only through requested actions. Mark still needs to
  be running for its own background queue; no sleep/wake or scheduled-task setup
  is added.
- Gmail tokens stay in a supported native keyring; the plugin does not create a
  plaintext token file. GitHub/Claude retain their own login stores.
- Code-inspection records, PR previews, deck plans, workflow outputs and exported
  email drafts live in the workspace. Temporary communications drafts expire and
  are lost at restart; exported files remain until removed.
- Gmail/repository/document content returned to Mark may enter its configured
  cloud-model conversation. This integration does not turn a cloud model into a
  local one. Mark's normal tool logging behavior also still applies.
- The shared workspace boundary limits these tools' paths. It does not sandbox
  all other Mark plugins, VS Code extensions or an interactive Claude session.

## Verification and recovery

Read `VALIDATION.txt` for the exact build results and environment. The included
tests run offline with temporary files and mocked remote/account/application
operations. They exercise native discovery and provider schemas, not the user's
actual desktop applications, mailbox or authenticated GitHub account.

To rerun them from the extracted pack, after installing into a compatible repo:

```powershell
python .\run_tests.py --repo "%USERPROFILE%\Mark-LV"
```

Use the same environment as Mark, with optional dependencies for the corresponding
tests. The test runner writes no user mailbox/account data and makes no real
external send/publication request.

To undo code installation, stop Mark, inspect its backup receipt, restore replaced
files and remove only the new payload paths in that receipt. Preserve subsequent
local edits before restoring. Do not delete workspace research, workflow or draft
outputs merely to uninstall plugin code. Gmail's separate setup tool can remove
its local credential; revoking the Google grant is done in your Google account.

The upstream Mark license is included unchanged (CC BY-NC 4.0). Preserve attribution
and check its terms before redistribution or commercial use. Third-party tools,
libraries and account services retain their own terms and licenses.

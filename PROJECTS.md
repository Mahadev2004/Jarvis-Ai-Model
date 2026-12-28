# JARVIS Projects • integration preview

Run Start-JARVIS.cmd on this branch. Press F9 in Vision, select Projects from controls, or say “Jarvis, open projects” during a listening Live session. The regular widget still works. Closing the main window hides Projects. Press F9 to return.

## Use it locally

Enter a project name, write a note or work item, then select Save note or Add task. The project is created with its first record. Filter within the project and mark tasks done, reopen them or cancel open local tasks. The list shows the latest 150 matches. JARVIS stores plaintext entries separately in %LOCALAPPDATA%/JarvisAbhay/projects.sqlite3 (home directory fallback). Keep secrets out of entries. Existing voice credentials, memories and configuration stay in place.

## Connect optional services

Run the relevant service separately on the same machine. Each variable below points at the indicated API root. Replace the example ports with your installation's values. Set just the variables you need in PowerShell before launching JARVIS.

```powershell
$env:JARVIS_DEMARLY_URL = "http://127.0.0.1:8000/api"
$env:JARVIS_FOUNDEROS_URL = "http://127.0.0.1:8801/api/v1/fos"
$env:JARVIS_OPENULTRON_URL = "http://127.0.0.1:8080"
.\Start-JARVIS.cmd
```

Only trust local services you control. Each URL variable also has optional sibling variables ending in _TOKEN for bearer authentication or _COOKIE for a service session, replacing _URL. Keep these out of source files. The client includes the FounderOS csrf_token cookie value as X-CSRF-Token on writes. Service authentication, workspace membership, access limits and billing still apply. This branch does not install servers or sign you in. No action reads the Gemini key for these calls.

- **Demarly** supports listing agents, open handoffs, items awaiting input and the knowledge graph. Select a task, choose Demarly handoff, enter the agent UUID from the agents list and review the brief. The server can start work upon acceptance.
- **FounderOS** supports brain statistics, nodes, coverage, recently learned material, search and text ingestion. Ingesting text can start server-side indexing.
- **OpenUltron** supports memory store and search, model and skill listings, speech status, usage, budget, digest history and managed agent tasks. Managed agents require Agent Manager, and memory must be enabled to store or recall notes.

Search services previews the query, then sends it to the configured services. The search covers the connected accounts, beyond the current local project. Results are displayed as untrusted plain text. Select relevant text and paste it into a new draft before sharing it with another service. Nothing automatically forwards results or executes instructions from them.

## Review and recovery

Review selected entry shows the destination and payload. Cancel is the default. Each record allows one confirmed submission. Submitted is a receipt, not completion. Use remote queues to monitor progress. If a crash leaves Sending, or a network error produces Check remote, verify in the receiving app first. The client never automatically resends. Local cancellation does not cancel already submitted work.

## Scope and tests

JARVIS uses local HTTP adapters and its own Qt interface. Each optional server runs independently. Verify permissions, cost and approval settings in those services. Service integration tests use local fixtures, not live providers. Camera tracking, voice verification and Android behavior also require physical-device checks.

Run `python -m unittest test_projects` for local HTTP fixture tests. The fixture exercises request shapes, credentials isolation, confirmation-related storage transitions and duplicate prevention. Live servers require separate verification.

## Actions in F9

- Select **Unfinished work** for locally stored pending tasks across projects. Reminders support one-time and daily intervals. Checks run every 15 seconds while Vision is running and unlocked, including widget mode. Missed reminders are coalesced after restart. Cancelling or completing the local task suppresses delivery.
- **Dispatch to two agents** accepts `demarly:UUID, ultron:ID` in the agent field. Review the brief once. Two independent child records preserve receipts. **Sync selected task** on the parent or child checks server status. Creating an OpenUltron managed task queues a record. The remote manager determines when it runs. Inspect uncertain sends manually. No external writes are replayed automatically.
- **Repository overview** reads Git status, recent commits, diff statistics and whitespace checks. **Python tests** runs unittest discovery in a trusted project after confirmation. Code in the selected project executes as the signed-in user. **GitHub checks** and **GitHub PRs** use a configured gh CLI. **Brief Claude** and **Brief ChatGPT** prepare the selected entry and visible output for review, copy to the system clipboard and open the site. Review before pasting. Nothing submits automatically. The existing coding workbench and GitHub publisher retain their separate review steps.
- **Pilot on** asks the local OpenUltron service to enable its Windows desktop control. **Pilot instruction** uses the draft editor with an explicit confirmation. It can change the active desktop. Review the reply or pending draft. Escape twice in OpenUltron is the emergency stop. **Pilot off** disables the mode. An HTTP timeout is not cancellation. The service may require a locally configured JARVIS_OPENULTRON_OWNER credential.
- For optional speaker filtering, first enroll in OpenUltron, configure its loopback address, then set `$env:JARVIS_VOICE_ID="1"` before starting Vision. This sends buffered microphone or dashboard PCM to the local verifier before Live. Unmatched, unscored or unavailable checks drop audio. This adds latency. The wake detector, typed commands and phone dictation sent as text are separate. Speaker matching is not authentication. Remove the variable and restart to return to normal.
- In Core on Windows, G toggles the dedicated camera mode. Pinch with one hand to rotate, or pinch with both hands and vary the distance to zoom. R resets and plus/minus zoom. The orb worker cannot send desktop shortcuts. Closing to the widget stops the dedicated orb camera. The desktop swipe camera in other modes is independent. The tracker adapts Sagar Tamang’s [Ultron hand tracker](https://github.com/SAGAR-TAMANG/ultron-by-sagar-builds), see [MIT notice](vision/SAGAR-ULTRON-LICENSE.txt). The Pilot, speaker and managed-agent connections target [Nitish’s OpenUltron](https://github.com/codeWithNitish01/OpenUltron).
- JARVIS Link 0.2 includes On phone commands, personal note storage and an authenticated Phone inbox. In Projects on Android choose a note, task or count. Entries never enter the desktop command queue. Reopen F9 to refresh. The Android Pilot button opens the separately installed OpenUltron app. No accessibility permissions are granted by JARVIS Link.

### Codex draft and repair

On a selected entry choose **Codex draft** or **Codex draft + repair**. Pick a trusted Python Git repository and review the commit and prompt. Requires a signed-in Codex CLI and Python on PATH. It clones the local committed snapshot into a temporary folder, removes the source remote, asks Codex for edits and runs unittest discovery. Uncommitted changes and source virtual environments are excluded. Repair can make one more provider call with the failing log and rerun tests. Empty test discovery never counts as a pass.

The result includes the base commit, test results, summary, applicability and a patch path under JarvisAbhay/reviews. Inspect everything before applying. No automatic commit or publication occurs. A separate checkout is not a security sandbox. Tests execute under your account. Do not run this on untrusted projects or ones containing private material unsuitable for the provider.

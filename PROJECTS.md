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

This first increment uses HTTP adapters and a local Qt interface. It leaves the optional services independently deployed. It does not import the other desktops, move phone permissions, replace the speech engine, or enable autonomous mouse control. Remaining work includes authenticated end-to-end runs, live status reconciliation, scheduled routines, agent policy and recovery, deeper coding workspaces, voice identification, Android Pilot and device testing.

Run `python -m unittest test_projects` for local HTTP fixture tests. The fixture exercises request shapes, credentials isolation, confirmation-related storage transitions and duplicate prevention. Live servers require separate verification.

# JARVIS Personal · F10

Launch the existing JARVIS Vision installation. Press **F10**, say “Jarvis, open personal”, or use **F9 → Personal**. X still puts the main window into its draggable widget. Closing the main window stops Pilot and hides the panels. The background event timer continues while JARVIS is running and unlocked.

## Automatic task selection

Say “draft a follow-up email”, “debug this Python function” followed by the code, “create a PDF about study planning”, “build a workflow for meeting notes” or “explain the structure of my project”. The original command is also accepted in F10 → Local tools. Vision uses the Live voice action, which can send speech to Gemini. Use Classic with Whisper for offline speech. Say “handle this” before a general task to explicitly use the local router. Other built-in commands retain their own handlers.

Known commands use their dedicated tools. Workflows are generated as inactive n8n templates. Named workflow execution and project agent sessions require approval. For general questions JARVIS uses local Ollama. For coding it prefers local Claude Code and falls back to Ollama if unavailable. It uses memory limits, capability metadata when available and hints in model names for code and math. Your saved model choice takes priority. Say “use automatic model selection” to clear the saved choice. Ask explicitly for a specific tool to override automatic routing. The local text route does not inspect an entire project or run generated code. Claude Desktop remains a manual prompt handoff.

## Reviewed JARVIS upgrades

1. Install GitHub CLI if missing. Say “check GitHub” and, if needed, “connect to GitHub” on Windows. Sign in through the terminal and browser with an account that can push to Mahadev2004/Jarvis-Ai-Model and create pull requests. On other systems use gh auth login. This is separate from the notification account. Never dictate a token.
2. Say “Jarvis, develop a new feature that adds a focus timer to the widget and lets me start it by voice” or “Jarvis, upgrade yourself to improve document search and add tests”. The same requests work in F10 → Local tools. Give a concrete example of how the feature should behave.
3. JARVIS reads the GitHub main inventory, asks local Claude Code or Ollama for successive plan pages, then orders the files by dependency. It runs phases of up to six files automatically until all planned files are generated and syntax checked. There is no total file-count or combined diff-size cap. F10 shows phase and file progress. Stop cancels at the next checkpoint. No command is needed between phases. See automatic recovery below.

   The planner can edit Python sources, add new modules beside existing ones and add root test_*.py files. Features require tests and integration into existing application code. The model sees focused excerpts and recent interface summaries. Project configuration, updater and review controls, workflows, dependency installation, non-Python files and deletions are excluded. Model context, per-file validation, available memory and GitHub service limits still apply. If a plan stalls, dependencies conflict or validation fails after retry, JARVIS stops without publishing a partial branch.
4. Inspect the entire diff in Details before approving publication. Check that new code is actually connected, introduces no unwanted actions and includes meaningful tests. Generated Python is syntax checked locally. Approval publishes one commit, creates a PR and starts Windows CI, which executes code including new tests. Review the CI results and try the feature before merging. Only the most recent approved proposal is tracked for installation.
5. After merging without further edits, wait for Windows CI on main. Say “install Jarvis upgrade”. JARVIS verifies the PR head, all reviewed files on main and local originals before requesting approval. Installation stages files and backs up originals under JARVIS-backup-* in the project folder. Quit and restart after installation.
6. An installation error triggers rollback of files already applied. A power failure or conflicting edit may require manual recovery. Quit JARVIS and open the backup manifest.json. Restore each “replaced” file to its original relative path and remove only unchanged files marked “created” by that upgrade. Never paste the staged directory into the project.

## Windows sign-in widget

Launch Start-JARVIS.cmd once after copying the update. A normal Windows Vision launch registers a JARVIS Widget shortcut in the current user's Startup folder. No administrator access is needed. The shortcut launches the installed Vision environment with pythonw.exe at Windows sign-in, using the existing profile. It starts only after you sign in. Keep the project in place. If you move it, open the launcher from the new folder to refresh the shortcut.

F8 → Windows → Start as widget at sign-in controls the shortcut. You can also disable JARVIS Widget in Windows Startup apps. If you disabled the shortcut there, re-enable it in Windows first. Uncheck the F8 option before removing JARVIS. Quit JARVIS ends this session. X keeps the widget running. Opening the launcher a second time brings back the existing window.

The widget uses the existing microphone and voice settings. Live mode can send speech to Gemini. Setup and lock screens still require your attention. The widget shows “Resuming” during automatic recovery and “Review ready” for a pending publication decision. Open the main window to review the proposed changes.

## Automatic upgrade recovery

JARVIS saves the request, plan, generated files and phase progress in the local projects.sqlite3 database. It commits each generated file and records every completed phase. Drafts are stored locally in plaintext. Avoid including credentials in requests. Keep the project at the same path and use the same computer profile.

On the next launch, Vision checks for unfinished work once the widget or main window is ready and unlocked. Classic checks before accepting commands. No repeat voice command is needed. JARVIS rechecks main and the local originals, restores completed files, and resumes generation at the next missing file. An interrupted model response is regenerated. If planning was interrupted before a full plan was saved, planning restarts. Temporary connectivity or capacity failures get automatic retries. Windows Vision can start directly in the widget as described above.

Locking suspends generation at a checkpoint. Unlock to resume. Closing to the widget can briefly pause work while JARVIS switches to background recovery. Use F10 Stop to discard generation at the next checkpoint. Declining final publication also clears the draft. If the source changed, reconcile the conflict or request a new upgrade and confirm replacing the saved draft.

Recovery does not grant permission to publish or install. Review is requested again if necessary. If GitHub may have accepted a write, JARVIS checks for the existing pull request and never automatically repeats branch creation. If the branch exists without a PR, review it on GitHub. For power loss during installation, use the backup instructions above.

## Automatic discovery

Vision and Classic start a background scan on launch. Say “Jarvis, check my local tools” to refresh or use F10 → Local tools → Setup status. A successful scan needs no setup wizard. It checks application locations, Claude Desktop in Windows Start apps, the Claude CLI, Ollama on loopback port 11434 and n8n on 5678. It does not start apps, run workflows or sign into accounts. Start Ollama if it is offline. Run the check again after installing tools.

Explicit model choices take priority. Claude Code also looks for an installed model matching ANTHROPIC_MODEL or your Claude settings. Otherwise JARVIS chooses a small local model that fits available RAM, preferring tool support for Claude Code. During discovery it checks capabilities for up to 16 models. Missing metadata means compatibility is unknown. Models can still fail at runtime. Set a manual choice if needed.

Say “ask my reverse engineering agent to describe my project structure”. JARVIS checks user registrations and up to 40 known Claude project folders under your home directory, or just the project you selected plus user registrations. A single likely name is proposed for local approval with the project and request. If uncertain, say “use Claude integration” followed by the exact name and approve the selection. For duplicate names, custom project locations or an unlisted integration, choose a trusted project in F10. Claude Code handles the interactive task and its own permissions. Registration alone does not prove a working connection.

Say “run workflow” followed by the workflow name. Manual mappings take priority. With an existing N8N_API_KEY, JARVIS can also match a single active static POST webhook without authentication by workflow name among the first 100 workflows. Check the displayed path before approving.

## Optional overrides and troubleshooting

1. In **F10 → Local tools**, select **Setup status**. JARVIS checks the current computer, so you can do this before entering any paths. Use **Locate app** if your installation is in a custom location. Select trusted executables only.
2. Select **Ollama model**. Choose an installed local model capable of tool use for Claude Code. This preference is shared by new local requests. The model list comes from Ollama on 127.0.0.1 port 11434. The update does not install or replace your models.
3. Choose **Claude project** and point it at the working folder where you previously configured Claude Code. Choose **Detect Claude agents**. Select the name corresponding to your local reverse engineering assistant. Only names are shown. JARVIS looks at user and project MCP registrations, enabled plugin names and Claude agent files. It does not run discovery scripts or display tokens. If you cannot identify it, inspect the list in Claude Code with /mcp or /agents. You can also choose a trusted standalone app with Locate app. Discovery does not guarantee that a plugin is enabled, authorised or working.
4. Use **Add folder** for course files or other work outside the built-in search locations. **Save folder** sets the document destination. The default is Documents/JARVIS. Existing files are kept. A second file with the same title receives a number.
5. For portable applications, add their trusted parent directory with **App folder**. Use **Browse apps** to refresh the catalogue and **Forget aliases** to clear learned choices. Voice requests do not install new applications.

## Voice commands to try

| Say | Result |
| --- | --- |
| Jarvis, open Spotify | Looks for an installed app even if you have never used it in JARVIS. |
| Jarvis, open Claude | Opens the installed Claude desktop app using its existing sign-in. |
| Jarvis, open Claude in Brave | Opens the Claude website in Brave. Select the correct profile if necessary. |
| Jarvis, ask Claude Code to explain binary search | Runs a text request through the Claude CLI using your selected Ollama model with built-in tools disabled. |
| Jarvis, open Claude Code | Opens an interactive CLI in your selected project. Review permissions in the terminal. |
| Jarvis, open my reverse engineering agent | Opens the chosen subagent or asks Claude Code to check the selected MCP server or plugin. An MCP server is a tool provider, so it may not have an app window. |
| Jarvis, list my Ollama models | Shows locally available models. |
| Jarvis, use Ollama model followed by its name | Changes the local preference when there is a unique match. |
| Jarvis, ask Ollama to draft an email | Produces a draft locally. |
| Jarvis, find my file annual report | Lists matching paths. Use a more specific name when needed. |
| Jarvis, open my document annual report | Asks you to confirm the matching file, then opens its default app. Source files are previewed as text. |
| Jarvis, summarise my document lecture one | Reads an approved file and passes its text to local Ollama. |
| Jarvis, create a PDF about study planning | Drafts and saves a document using local Ollama. |
| Jarvis, save the last answer as study notes | Saves the last successful local tool result. Use Save selected result for a completed F10 task. |
| Jarvis, open my last document | Opens the last saved document after confirmation. |
| Jarvis, teach me n8n | Opens the five guided exercises. |
| Jarvis, build an n8n workflow for summarising meeting notes | Saves an inactive, importable manual-trigger workflow with your prompt and local Ollama model. |
| Jarvis, open continuous Pilot | Opens the Pilot review page. |
| Jarvis, stop Pilot | Requests cancellation. Keyboard or mouse emergency stops can be faster. |

**How speech is routed.** Vision uses the existing Gemini Live voice connection and a new personal action. Live can receive your speech even when the final inference runs locally. If speech recognition chooses another action, use the command field in Local tools. Classic also recognises local commands before normal routing. For offline speech use the existing Classic Whisper setup. Classic uses terminal confirmation for sensitive actions and may need additional packages for document formats. Use Vision for PDF export.

**Claude separation.** Your Pro subscription stays in the Claude desktop app and Brave. For a prompt handoff, approve copying it, then paste and send it yourself. No browser cookies are read. The personal Claude Code route explicitly selects Ollama on localhost and removes Anthropic API credentials from the child environment. It never falls back to a paid API. This does not change global CLI settings or control third-party MCP tools, plugins, telemetry or independent network calls made by those tools. Only open trusted projects.

**App discovery.** On Windows JARVIS checks Start apps, registered application paths, Start menu and desktop shortcuts, Program Files and LocalAppData/Programs. macOS uses application bundles. Linux uses desktop entries. The inventory is refreshed on a miss. Close or ambiguous matches require a local selection. New raw executables and shortcuts can require confirmation. A launch request means the OS was asked to open an app. It does not verify the window appeared. Incorrect, restricted or missing installations can still fail. Speech is never evaluated as a shell command.

**File scope.** The local tools search Desktop, Documents, Downloads, the save location and folders you add. Search skips hidden folders, common secret names and executable formats, with up to 30,000 files per root and 20 results. These are convenience filters, not a security boundary for other JARVIS actions. Use dedicated non-sensitive folders. Preview supports text, CSV, Markdown, source files, Word, PowerPoint and text PDFs up to 12 MB. It reads up to 15 PDF pages and 16,000 characters. Local summaries use up to 12,500 characters. Scanned documents may need OCR elsewhere. Save options include Word, PDF, Markdown and plain text. Stored job results and paths are plaintext in the existing local project database.

## n8n practice

1. Say “open n8n”. JARVIS checks the local editor on port 5678. If it is down, you can approve starting an installed n8n command. Use your normal startup method for a custom Docker deployment. Starting n8n may also start existing schedules.
2. Choose an Ollama model, then use “build an n8n workflow for” followed by a small prompt. In n8n import the JSON from your save folder. Inspect the Manual Trigger and HTTP Request nodes first. No key is embedded and the workflow is inactive.
3. Run it manually. Inspect the response. The generated template assumes n8n and Ollama share the same network namespace. If n8n is in Docker, configure its HTTP node for your own host connection.
4. Follow **Learn n8n** for branching, tool use and webhooks. Listing workflows uses the optional N8N_API_KEY environment variable. The list is limited to the first 100 workflows.
5. For an existing trusted workflow, register a spoken name and production POST path under **n8n webhook**. Use a single path component without credentials. Say “run workflow” and its name. JARVIS asks before sending to the local endpoint. Review downstream actions before approval. Webhook acceptance does not prove downstream success. No workflows are activated by this update.

## Personal automation and resources

- **Tasks** stores requests and results. Queue, select and run a job. Auto prefers Claude Code for code or reasoning when configured, otherwise local Ollama. You can explicitly choose Gemini or a paired computer. If the system is busy, retry later. The app does not silently move your work to a cloud provider. Priority jobs sort first. Interrupted jobs remain available after restart. Retrying starts another inference. Pilot resumes from a fresh view of the screen, without replaying previous actions.
- **Resources** checks CPU, available RAM, battery and NVIDIA GPU utilisation and free VRAM if nvidia-smi is available. The router checks model size against available RAM. It pauses new local jobs at high load, low free memory or low battery. These are estimates, not guarantees that a model will fit.
- **Pilot** uses a local vision model name or, if left blank, your configured Gemini key after confirmation. It observes the primary display, proposes a single action, checks for screen changes and replans. It can scroll, wait and move the mouse automatically. Clicks and text input require individual approval. Keep sensitive apps closed. Confirm only if the target is correct and refocus it immediately. The loop stops on repeated stalls, refusal, cancellation, scaling mismatch, twelve decisions or its three-minute decision budget. A model request can take longer to return. Hold Escape on Windows, move the mouse to a screen corner or use Stop. Model-reported success should be verified.
- **Automations** polls approximately once a minute while the desktop is running and unlocked. Choose an event and an action. Folder, Git commit, Claude finished and connectivity rules initialise with a baseline. Claude finished watches F10 Claude Code jobs, not unrelated terminal sessions. Folder watches the newest file only. Daily summaries use local pending jobs and task titles. Battery, GPU, low memory, Gmail, Outlook, Calendar, GitHub notification and public repository CI failure rules are also available. Event actions can notify you, create a task or request a local summary. Connectivity monitoring contacts Google. Rules can miss events between polls. Notifications may expose titles.
- **Devices** lets another JARVIS computer on your trusted private LAN use a local Ollama model for text inference. On the host select Offer compute, enter its private IPv4 address and choose a model. Transfer the temporary invitation privately to Pair on the second computer. Clear the clipboard. Anyone holding it on the LAN can request inference until expiry. The invitation is tied to the host certificate, is held in memory and expires in one hour. No remote file, shell or mouse access is exposed. Use Disconnect all on the host to revoke. Do not expose the port to the internet.

## Connecting accounts

Use **Accounts → Connect**. Service registration, OAuth permissions and a working OS credential store are required. No developer client IDs, account keys, passwords or grants are bundled.

| Service | Setup and scope |
| --- | --- |
| Google | Select your Desktop OAuth client JSON. Enable Gmail, Calendar, Drive and Sheets in that Google project. Approve read-only mail, calendar and spreadsheet access plus Drive metadata. Sheets reads A1 through K20 by ID. |
| Microsoft | Enter a public client application ID configured for device flow. Approve delegated Mail.Read, Calendars.Read, Files.Read and profile access. |
| GitHub | Enter a device-flow enabled OAuth application client ID. Approve user profile and notifications. Private repository Actions may require additional access not requested here. |
| Slack and Notion | Use existing COMPOSIO_API_KEY and COMPOSIO_USER_ID settings plus the appropriate Composio auth config ID. Sign in in the browser. Inspect a tool and review its JSON arguments before execution. External changes are possible. |

**Check** verifies the presence of the saved grant. **Disconnect** removes it locally. Revoke access in the provider dashboard to invalidate provider-side grants. If an account flow fails, check registration, scopes, account eligibility and callback access. This release adds no enterprise user management or extra cloud agents. Earlier optional hosted features remain separate and are not started by F10.

# JARVIS Projects

Start JARVIS as usual. Press **F9** or say **“Jarvis, open projects.”** No Demarly, FounderOS or Ultron process, Docker container, separate web interface or service URL is required. Earlier loopback adapters remain for compatibility in the Python source. F9, Voice ID and Link use the built-in paths. Data from other servers is not automatically imported.

**X** hides the desktop and its project panels, leaves the existing voice session in its current mute state and shows the small translucent widget. Drag it, click the arrow or say “Jarvis, open the main window” while listening. Other apps can cover it. Use **Quit JARVIS** for a full exit.

## Try a project

1. Type a project name. Save a note starting with the title **Launch** on its own line. Add the goals and evidence below it.
2. Add a task such as **Review [[Launch]] then draft an announcement**. Map shows the link. Import adds searchable UTF-8 text, Markdown, JSON, CSV or text-based PDF notes. Limits are 4 MB and 400,000 characters. Search project ranks matches by phrase and shared words. Coverage lists unlinked and missing references. The map displays up to 200 recent entries. Give notes distinct titles.
3. Select the task. Run **Local** to retrieve matches, split a checklist and flag unresolved links and incomplete items. These are rule-based checks. Choose **Gemini** to draft or reason with a model. Enter roles such as **@Planner @Reviewer** for a team. The confirmation shows the brief including up to six related records and three previous results. Cancel to keep it local. Replies are untrusted text.
4. **Selected thread** shows past runs for that task. **Review inbox** saves a result as knowledge, rejects it or leaves it pending. A second run on the same task can use pending or accepted results. The original task remains open until you mark it done. Team shows recent states. Drag cards in the flat view, or rotate the perspective view with the slider. Close to save layout.
5. Choose **Daily local team** on an open task for an automatic review every 24 hours. One missed review runs when the unlocked assistant returns. Stop it from Actions. No cloud model runs on a schedule. Reminders are independent. **Save digest** records the current dashboard. Earlier snapshots appear under Digest history.
6. **Business** provides editable leads, stages and amounts, relationships, processes and content metrics. Enter amounts in one consistent currency. The report groups pipeline totals and compares post views against their median. Create a custom module with up to 12 text fields. Window positions are saved per project.
7. **Console** opens a local command shell in a chosen trusted folder. Commands run with your account permissions after approval. Avoid interactive or password prompts. Repository overview, Python tests, GitHub checks, PRs and Codex drafts are separate actions. Git, gh or Codex CLI are only needed for their respective actions. Running a project's tests executes its code.

## Storage and connections

The SQLite database at %LOCALAPPDATA%/JarvisAbhay/projects.sqlite3 (home folder fallback) stores plaintext notes, project records, reviews, requests, routine text and history. Keep sensitive material out. Projects separate data in the UI. They do not enforce different OS users or team roles. Back up the database after quitting. An interrupted run can remain marked Running. Check history before a manual retry. No automatic cloud retry.

Gemini uses the existing desktop setup. To enable optional specialist providers at launch, set the appropriate environment pair for a model available on your account. No fallback sends data to a different provider. The F9 limit defaults to ten cloud specialist requests per project per UTC day, counting attempts. This is not a spending limit and does not cover Live, coding tools or phone AI.

| Provider | Key variable | Model variable |
| --- | --- | --- |
| OpenAI | OPENAI_API_KEY | JARVIS_OPENAI_MODEL |
| Claude Code in F10 | Local Ollama | Select a model in Local tools |
| NVIDIA | NVIDIA_API_KEY | JARVIS_NVIDIA_MODEL |

**Connect local agent** generates a private stdio MCP configuration. Paste it into a trusted local MCP client only. The client starts the bundled tool automatically. Keep this configuration private. Reader can search the project and list open tasks. Contributor can also propose notes. Tasks only can list open tasks. Worker can only claim explicitly assigned tasks and submit results. Existing legacy grants retain Contributor permissions until changed or revoked. Proposals require human review. Use **Revoke local agent** to invalidate the grant. This is not a sandbox for processes running as your OS user. There is no public endpoint.

## New F9 actions

Select an action in Projects, then choose **Run**. Start with the local features. Credentials below are optional and should be supplied to the launcher through your private environment. Never paste keys into a project, command history or shared screenshots.

### Work and rendering

- Connect an agent with the Worker role. Select an open task, choose **Assign to worker** and review its content. **Worker queue** shows assignments. An MCP client calls claim to lease one job for ten minutes and submit with the returned lease and its text result. An expired lease allows another claim. Cancel assignment invalidates the lease. The worker must request work. A returned answer goes to Review inbox. Replacing a grant under the same name clears pending assignments for that worker.
- Select a record and choose **Queue PDF**. **Render queue** processes up to 20 pending documents with two local workers. View Render history or Open renders. Keep each record under 300 wrapped lines. Outputs are stored in the renders folder beside the database. Failed or interrupted jobs can be submitted again from their original record.
- **Usage and costs** groups F9 specialist requests by UTC day, provider and model. Set model pricing after the first run using input and output USD rates per million tokens. Estimates only cover subsequent metered calls with both token counts. Missing prices or counts appear as unpriced. They exclude other sessions, cache and reasoning adjustments, compute, provider discounts and taxes. Reconcile with the actual provider invoice.

### Optional provider connections

| Feature | Required setup | What happens |
| --- | --- | --- |
| Temporary computer | E2B_API_KEY and a funded or eligible E2B account | Start cloud desktop downloads the E2B SDK when needed and starts a five-minute Linux desktop after approval. View cloud desktop opens a private authenticated stream URL in your browser. Keep the URL private. Stop cloud desktop discards the machine. |
| Hosted work | A running temporary computer | Cloud Python job sends the reviewed editor contents to Python on that machine. Cloud PDF sends the reviewed queued record and project name for rendering, then downloads the PDF. The remote image needs Python 3, Pillow and a suitable font. Only use trusted code and machines. |
| Composio | COMPOSIO_API_KEY, COMPOSIO_USER_ID, COMPOSIO_ACCOUNT_ID, optional COMPOSIO_VERSION | Use an account already authorised in Composio. Connector catalogue lists pages of tool identifiers. Inspect connector returns a schema. Put a JSON object in the editor, choose Run connector and review the account, tool and arguments. Actions may have external side effects. |
| Telegram | JARVIS_TELEGRAM_TOKEN and JARVIS_TELEGRAM_CHAT | Use your own dedicated bot and numeric private chat ID. Telegram inbox reads the latest matching private text or short voice message in the first 100 pending updates. Voice transcription sends the recording to the configured AI provider. It does not automatically execute messages, consume updates, run a webhook or reply. Use Telegram text reply, Telegram voice file or Telegram record reply. Live recording requires FFmpeg and a working microphone. |

Services can charge for usage. No provider account is provisioned by the update. Third-party service availability, model terms and connected account permissions apply.

## Voice and desktop controls

- **F8 → Voice & identity** prepares a verified local model. Mute Live, record 15 seconds in a quiet room, then use Test voice twice, once with the owner and once with a different speaker. Set the minimum between the two scores only if they separate reliably. Unmute to use it. When enrolled, verification applies to wake, Live microphone turns and local fallback. Use a full phrase. Short samples, mixed speakers, replay and room echo can cause errors. Do not rely on a voiceprint for sensitive approvals.
- **Interrupt Live by speaking** uses the existing echo detector, queues the start of your next phrase, and verifies a profile when enabled. During offline spoken responses say Hey Jarvis with wake detection enabled. Use the stop button if feedback or a noisy room interferes. The metallic effect is optional for Live playback. Offline language selection applies on the next session and requires a compatible speech model.
- **F10 → Pilot** can run for 120 decisions or 30 minutes with continuous mode. Each click and typing step still needs review. Enter auto for local vision or specify a local vision model. Blank uses Gemini after confirmation. Visible button names supplement screen captures. Never share a sensitive window. Use Escape or Stop Pilot.
- **F10 → Activity** shows memory and CPU totals, task counts and recent Pilot actions. Create browser drafts for Gmail or Calendar using the Tasks editor. A private Telegram inbox or automatic local-only text replies can run until stopped or JARVIS exits. Polling consumes bot updates. Use a dedicated bot. Local transcription of Ogg voice notes requires FFmpeg and offline speech.
- F10 routing defaults to local engines. For explicit requests only, OmniRoute needs a running loopback endpoint on port 20128 and OMNIROUTE_MODELS, optionally OMNIROUTE_API_KEY. NVIDIA needs NVIDIA_API_KEY and JARVIS_NVIDIA_MODEL. These providers can transmit data externally and incur charges.


- **Set up Voice ID** downloads the checksum-verified WeSpeaker model and prepares ONNX inference in the local profile. Then mute Live, choose **Record Voice ID** and speak for 15 seconds. JARVIS saves a voiceprint, not raw clips. The change applies immediately. **Forget Voice ID** removes it. If you previously forced JARVIS_VOICE_ID=1, remove that setting when disabling. Previous OpenUltron enrollments are separate. With filtering on, short utterances, unmatched voices and inference failures are rejected. Verification adds latency. It does not secure typed, phone or other input and is not authentication.
- Say **“Jarvis, open Pilot”**. Type one step per line in the editor, for example **switch window**, **scroll -4**, **move 400 300**, **click 400 300**, **type Hello** or **play pause**. Review before running. After three seconds actions target the active window on the primary screen. Check focus carefully. Hold Escape on Windows, use a screen corner, choose Stop Pilot or say **“Jarvis, stop Pilot”**. Voice can lag. Never put passwords in routines. You can save or reload these steps per project.
- **F8** offers seven glass tints. In Core, drag to spin, use the wheel, touch pinch or plus/minus to zoom, and R to reset. On Windows G toggles camera gestures. Pinch and move one hand to spin or change the distance between two pinches to zoom. The camera may need a first-use download.

- **Screen to Pilot** takes a local primary-display screenshot after a delay. Switch to your target window. Return to F9, select Review capture and confirm the exact image and goal before sending to the configured AI provider. Use last Pilot plan places the proposed gestures in the editor. Check every coordinate and action before running. No continuous capture or background execution. Never include sensitive screens.

## JARVIS Link 0.7 for Android

**Auto** adds voice-started routines, waits of 1–30 seconds and one-time rules for charging, unplugging or crossing the 20% battery threshold. Try “battery then wait 2 then volume 30”. Save the routine in Pilot before using it with a battery event. Battery events allow media, volume, battery and wait actions only. Keep Link in the foreground. Leaving the app or tapping Stop cancels those schedules. Guided swipes also support three consecutive swipes. Return to Link to cancel. No screen reading or remote gestures.

See [Personal setup](PERSONAL.md) for the Windows voice commands, model routing and F10 controls.

Only install the Link review APK if using a phone. No Ultron APK is involved. Review builds use temporary keys. Back up phone notes and routines before uninstalling an older build if Android reports a signature conflict. Re-pair via the laptop QR code for laptop commands, replies, alerts or the desktop inbox. Paired mode uses your existing laptop key.

- **On phone** works independently. Type or dictate battery, flashlight on, volume 30, timer 5, remind 20 stretch, alarm 07:30, open Maps, dial followed by a number, WiFi, camera, next track or note followed by text. The one local note is replaced on save. Read note and forget note manage it. Search, news and weather launch web searches. Dial opens the dialer. Device permissions and available Android apps affect results.
- **Pilot** reviews up to eight steps joined with “then”, such as “battery then volume 30 then timer 25”. An app launch goes last. Save a routine under a name and dictate that name into Pilot. Clear the field for the routine list.
- **AI** can ask Gemini directly and attach a selected image. This independent mode requires a session key entered on the phone and a supported model. Each prompt asks before sharing the question, recent text history and selected photo with Google. The app keeps the key in memory only. Clear session after use. Optional spoken replies use an installed offline Android voice. Dictation requests offline recognition but Android controls availability.
- **AI → Touch controls** optionally enables an approved swipe sequence or a centre tap. Android Accessibility is powerful. Enable only when needed. Check the previous app before starting. Reopen Link during the four-second delay to cancel. Avoid sensitive screens. Label navigation can read window content locally. No remote gestures. Disable JARVIS Touch in Android settings afterwards.

- **AI → Offline Gemma** downloads the 2.48 GB Gemma 4 E2B LiteRT model once after confirmation. Keep the app open on Wi-Fi and leave at least 3 GB free for setup. The app verifies the model checksum. Subsequent single-turn text questions run locally on CPU. Empty the input and choose Offline Gemma to remove the model. Large models may exceed phone memory. [Gemma terms](https://ai.google.dev/gemma/terms) apply. No weights are included in the APK.
- **AI → Ask with both cameras** uses visible front and rear previews on Android 11+ devices that support simultaneous cameras. Type a question and configure the phone Gemini session first. Capture both frames and confirm before sharing. If both cameras cannot open, select two photos in the image picker. This is a still-image request. No continuous video is transmitted.

## Reference coverage and remaining work

| Reference | Integrated in JARVIS | Remaining differences |
| --- | --- | --- |
| [Demarly](https://github.com/seanpurvisai/demarly) | Project threads, parallel roles, daily reviews, approval inbox, maps, linked knowledge, scoped MCP workers, hosted computer sessions and streams, Composio tool lookup and execution | Managed always-on agents, native remote OAuth flow, event subscriptions, complete connector permission policies |
| [FounderOS](https://github.com/Bennettxai/FounderOS) | Glass panels, custom record modules, project knowledge, pipeline and content reports, shell, local and cloud PDF jobs, usage estimates, per-client roles | Multi-user identity and isolation, Optimal Engine compatibility, fleet scheduling, exact billing analytics, full PTY and module-builder parity |
| [OpenUltron](https://github.com/codeWithNitish01/OpenUltron) | Local speaker filtering, reviewed desktop routines, independent phone commands and Gemini chat, spoken replies, two-camera questions, on-device Gemma, reviewed screen plans, Telegram inbox and voice replies, one-shot touch, provider options | Reviewed continuous Pilot, session-based Telegram polling, opt-in provider routes and limited mobile navigation. No unrestricted device control |
| [Ultron by Sagar](https://github.com/SAGAR-TAMANG/ultron-by-sagar-builds) | Native Core with spiral and particles, mouse and keyboard controls, touch zoom and one/two-hand pinch controls | Different rendering engine. Physical gesture and touchscreen validation pending. |

This is a feature comparison, not a claim of complete upstream parity. The projects have different licences. The desktop speaker code adapts OpenUltron under Apache 2.0. See vision/OPENULTRON-LICENSE.txt and vision/OPENULTRON-NOTICE.txt. See vision/SAGAR-ULTRON-LICENSE.txt for the orb reference. JARVIS Live retains its own upstream licence and setup requirements.

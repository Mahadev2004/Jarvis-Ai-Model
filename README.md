# JARVIS · Sakha

**[Download for Windows](https://github.com/Mahadev2004/Jarvis-Ai-Model/archive/refs/heads/main.zip)** · [Features](#features-and-voice-commands) · [Classic offline](#classic-offline) · [Android](#jarvis-link-for-android) · [Science Lab](#science-lab) · [Windows test runs](https://github.com/Mahadev2004/Jarvis-Ai-Model/actions/workflows/windows-install.yml)

## Personal assistant

Press **F10 → Local tools** to select an Ollama model, discover Claude integrations and set your document folder. Say “Jarvis, open” followed by an installed app name. Read [Personal setup and voice commands](PERSONAL.md) for Pilot, automations, device pairing, OAuth and the local n8n lessons.

### Building new features by voice

Say “Jarvis, develop a new feature that adds a focus timer to the widget”. JARVIS plans dependency-ordered phases and advances automatically. Follow progress in F10 and review the combined diff once at the end. [Automatic recovery](PERSONAL.md#automatic-upgrade-recovery) resumes saved work on the next unlocked launch. After approval JARVIS publishes one branch and pull request. Review Windows checks and merge before requesting installation. This local development flow is separate from the legacy Mark self_upgrade plugin. See [multi-file upgrades](PERSONAL.md#reviewed-jarvis-upgrades).

## Start on Windows

Run Start-JARVIS.cmd once to enable the [Windows sign-in widget](PERSONAL.md#windows-sign-in-widget) for your account. On subsequent sign-ins the widget resumes unfinished upgrades after unlock. Use F8 → Windows → Start as widget at sign-in to opt out. Live voice uses your existing microphone settings and can send audio to Gemini.

1. Install [64-bit Python](https://www.python.org/downloads/windows/) 3.11, 3.12 or 3.13 with the Python launcher. I recommend 3.11. If you already have one of these versions, skip this step.
2. Extract the entire ZIP to a short folder such as `C:\JARVIS`. Open the folder containing **Start-JARVIS.cmd** and double-click it. Keep the window open while it downloads and checks the Live runtime. You can use the same launcher every day.
3. Select Gemini, paste your [AI Studio key](https://aistudio.google.com/apikey) from an unbilled project into the setup window, then select your microphone and speakers. Free access depends on model availability and quota.
4. Say **“Jarvis, open Calculator.”** Check that Calculator opens. Try **“Sakha, wave mode”** and press **F8** for settings. If voice input is unavailable, use the control button to type a request.

Live keeps its Python packages separate. You can leave MARK installed. No Git, manual pip commands or local AI model download is required for the default launch.

## Automatic hand controls on Windows

Quit JARVIS from the widget, merge the update into your existing folder, then double-click **Start-JARVIS.cmd** online. The launcher installs missing voice and gesture dependencies. The first manual launch after a program update tests the hand model, briefly checks for changing camera frames and a microphone stream, and runs a silent, synthesized “Hey Jarvis” through the local detector. No camera or microphone samples are saved. The sign-in widget and restoring a running window skip these checks. Device warnings do not block startup. Check Windows privacy permissions, the shutter and other apps if a device is busy. The launcher retries missing components on the next full launch.

**GitHub updates on Windows** — The packaged ZIP includes JARVIS-Release.json. On a fresh manual start or widget sign-in, JARVIS checks Mahadev2004/Jarvis-Ai-Model on main over HTTPS without a token. It waits for a successful Windows installation workflow on that exact commit and checks that it descends from the installed release. An update installs automatically and relaunches once. Opening a running widget just restores it. If offline, rate limited or waiting for tests, JARVIS keeps the current version and tries again next start. Only enable this for a repository whose maintainers you trust because new code runs with your Windows account permissions.

After an automatic install, a popup shows the previous and current versions and the file changes. If a download or install fails, **Try repair** retries once with the same checks. A separate prompt can repeat dependency repair and device checks after an update. Continue or let the prompt time out to decline. Local edits and failed Windows tests block installation. JARVIS cannot change hardware permissions or fix a failing GitHub build.

F8 → Updates shows the first eight characters of your installed GitHub commit. Check for updates compares it with main and checks Windows test results without changing files or preferences. When an update is available, enable startup updates, quit from the widget and launch again. You can pause automatic updates in the same section. F8 → System checks shows the last result. A conflicting local edit blocks the update. Move your edit to a safe location and restore the original program file before retrying. Keep the release manifest in place. Config.py, .env, user memory, face data, Live settings and credentials are excluded. Only managed program files get replaced or removed. Backups of changed files are under %LOCALAPPDATA%\JarvisAbhay\updates. Interrupted writes are rolled back at the next updater start. Git checkouts and unmarked folders are left alone.

**Windows taskbar** — Quit from the widget after updating and launch Start-JARVIS.cmd once. The desktop creates a JARVIS Start menu shortcut with a dedicated icon. On startup JARVIS also looks for an existing JARVIS taskbar shortcut pointing to this installation. It backs up a matching legacy link under %LOCALAPPDATA%\JarvisAbhay\shortcut-backups, replaces the link at the same path and requests a Windows icon refresh. The result appears under F8 → Windows. This is best effort. Windows can cache pins separately. If there is no compatible shortcut or the old pin persists, pin JARVIS from Start. This shortcut uses Python's windowed launcher and keeps setup and system checks visible. Use F8 → Windows → Repair shortcut to rebuild the Start menu entry and refresh its icon. If a previously pinned CMD icon remains, unpin that shortcut and pin JARVIS from Start again. The original CMD file remains available for diagnostic output.

**F8 → System checks** shows the last manual launch time, each result and suggested fixes. The startup progress bar counts completed checks, including skipped checks. The microphone test reads a short stream and the wake test uses a synthetic phrase. A pass does not establish that the mic can hear your voice or that wake activation is enabled. Select Run checks on next launch, quit from the widget and relaunch to retest. Unchanged launches skip hardware and model tests. On first installation, Python with Tcl/Tk shows the initial download stages before the Qt dashboard starts.

Optional practice mode with JARVIS fully closed uses **Camera-Check.cmd**. Look for a rising frame count and **Hand seen**.

The main camera button turns green after the model has completed inference and the desktop has decoded a matching preview frame. If a live connection fails, JARVIS tries the same camera once before moving to the next available driver or device. A second click stops the worker and clears the preview.

Say **“Jarvis, start hand gestures”** or **“Jarvis, start hand mouse”**. Both start the same automatic mode. The camera button does this in Wave and Fragments. Core keeps its rotation and zoom controls. The camera stays off at sign-in. The first use may download the local MediaPipe model.

**Camera preview on Windows** — Click the camera at the top right. The lower-left card shows setup progress, then a mirrored view of the frames being analyzed. Green lines join the hand landmarks and the gold dot marks your index fingertip. Watch for “Hand tracked”, then point until “Cursor” appears. The label reports recognition, not an accuracy score. Use one hand for desktop controls. In Core, pinch to rotate or use two pinches to zoom.

Click the camera again to stop and clear the preview. The preview stays inside the main window. Automatic gestures can remain active when you switch to the widget. Frames stay in memory locally, but a screenshot of the visible window can include the preview. If no video appears, check the card for errors. Allow desktop apps under **Windows Settings → Privacy & security → Camera**, close other camera apps and retry. First setup needs internet.

To try the gestures without controlling Windows, say **“Jarvis, practice hand gestures”** or choose **Practise automatic gestures** from the controls menu. Stop practice with the camera button before going live.

| Hand movement | Result |
| --- | --- |
| Point with just your index finger for a moment | Control the primary display cursor |
| Touch thumb to index after pointing, then release | Left-click |
| Keep the pinch closed and move | Drag until release |
| Touch thumb to middle finger after pointing | Right-click once |
| Extend two, three or four adjacent fingers | Pause the cursor and use the swipes below |
| Extend only index and little finger, swipe left or right | Previous or next tab |
| Extend only index and little finger, swipe up or down | Windows + Up or Down for window sizing |

Point again to return to cursor control. Finish a pinch before starting a swipe. Tracking loss releases a drag. Press Escape or say “Jarvis, stop hand gestures” to stop automatic control.

**Swipes only** and **Classic hand mouse** are optional menu choices. Classic retains the [Hand Gesture Control](https://github.com/Mahadev2004/Hand-Gesture-Control-) mappings, including two fingers for tabs, an open palm for switching windows and vertical palm swipes for window sizing.

### Desktop swipes in automatic and swipes-only modes

Hold one hand steady for about a quarter second. Extend the fingers in order from the index finger, keeping the rest curled. The thumb is ignored. Swipe clearly in your intended direction within about half a second. Relax your hand or lower it briefly between commands.

| Fingers | Left | Right | Up | Down |
| --- | --- | --- | --- | --- |
| 2 | Back | Forward | Scroll up | Scroll down |
| 3 | Previous window | Next window | Full screenshot | Full screenshot |
| 4 | Desktop left | Desktop right | Task View | Show or restore desktop |

Back and Forward require an app with navigation history. Window switching uses Alt+Shift+Tab and Alt+Tab. Set up additional virtual desktops in Task View to use four-finger switching. Screenshots capture all attached displays as a PNG in **Pictures → JARVIS Screenshots**. Be mindful of private information and any cloud backups configured for your Pictures folder.

Press the same camera button to stop or say **Jarvis, stop hand gestures** when voice is listening. The camera starts off each time you launch JARVIS. While enabled, anyone in view can trigger a recognised swipe, even with the mic muted. The camera worker runs locally and discards frames. It does not send camera images to Gemini. The browser labs' Hands feature and JARVIS visual questions can also need the camera. Turn off the desktop camera before using those features to avoid conflicting input. The gesture camera does not monitor other applications' camera usage.

The [MediaPipe hand model](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task) is verified against the existing receipt. If absent, it downloads on first use. See [MediaPipe licence](vision/MEDIAPIPE-LICENSE.txt).

## Why I built it

I started JARVIS because I wanted to talk to my laptop in English or Hinglish, open an app, and get back to work. My first offline version loaded an 8B model just to hear “Jarvis, open Brave.” On a 16 GB laptop that left less room for the work I was actually doing.

I split listening, command handling and conversation so each can run independently. Now a shortcut can finish without loading a language model. When I want a longer conversation, I can use a local GGUF model or launch Gemini Live. I also built an Android companion that connects to the same Live session and a Science Lab for exploring models with voice, touch and gestures.

| What I want to do | Start here | What it needs |
| --- | --- | --- |
| Try a local command right now | `python main.py --text` | Python only for basic commands |
| Talk to JARVIS offline | `python jarvis.py offline` | [Classic setup](#classic-offline) |
| Use Gemini, Vision and phone pairing | `python jarvis.py` | [Live setup](#gemini-live), internet and a key |
| Use timers and calculations in a browser | `python jarvis.py lite` | Python and a browser |
| Explore science models | `python jarvis.py lab` | A browser, with optional camera tracking |

I use Python 3.11 for Classic. Run commands from the project root. On macOS use `python3` until the virtual environment is active.

## Features and voice commands

These examples show what you can ask in **Live**. Exact phrasing can vary. Desktop actions depend on your permissions, installed apps and the active session. Set a dedicated Workspace folder for project files.

| Feature | What it does | Try it |
| --- | --- | --- |
| Voice and text | Speak in English or Hinglish, interrupt speech, use push-to-talk or type. Select audio devices in settings. | “Kal kahan chhoda tha?” |
| Vision | Switch between a wave, a core and a humanoid face with audio-driven lip sync. Use the control button to attach files or pair a phone. | “Sakha, chehra dikhao.” |
| Desktop control | Find installed apps, move or minimise windows, adjust volume and check system usage on request. | “Minimise Brave and tell me how much RAM is in use.” |
| Screen and files | Inspect the visible screen with permission, find files and summarise supported documents. | “Explain the error on my screen.” |
| Web and media | Search the web, check weather, look up flights, navigate supported browsers and play videos. Browser automation needs Playwright engines. | “What’s the weather in Mumbai?” |
| Reminders and routines | Schedule reminders, run recurring tasks and check background work. The task indicator appears while tracked jobs run. | “Remind me in 20 minutes to check the build.” |
| Memory | Save a checkpoint with the next step and recall it after a restart. | “Remember my progress. Next I need to test audio.” |
| Android Link | Pair by QR, send reviewed commands to the desktop and opt into app-category alerts. The laptop must stay awake and reachable. | From the phone, “Open Calculator on my laptop.” |
| Science Lab | Explore six teaching models by mouse, touch or camera gestures. The Live bridge controls the four Workbench modules. | Open **Science-Lab.cmd**, select Chaos and drag to rotate. |
| Local modes | Classic runs offline voice commands after preparation. Lite handles quick typed tasks without a cloud key. | “What is 18 plus 24?” |

### All 26 built-in JARVIS actions

These ship alongside the MARK desktop tools. The names link the user-facing features to the [Python implementations](online/features). External accounts, device access and paid features remain opt-in.

| Area | Actions | Functions and requirements |
| --- | --- | --- |
| Files and notes | `document_reader`, `knowledge_search`, `csv_analyst` | Read text and PDF passages, locate matching notes by line, profile CSV or TSV data and calculate aggregates. |
| Coding | `repo_inspector`, `coding_workbench`, `developer_connect` | Inspect local Git history and changes, propose edits, open a project in VS Code or hand work to Claude Code. Install the relevant CLI first. |
| GitHub | `github_connect`, `github_publisher` | Inspect repositories, prepare a reviewed draft pull request or publish an approved workspace project. Requires authenticated GitHub CLI and Git for publishing. |
| Literature | `literature_research`, `research_sources`, `research_notebook`, `hypothesis_board` | Find arXiv and Crossref records, check Europe PMC sources, save source-linked notes and track hypothesis revisions. Metadata alone does not establish a paper’s findings. |
| Maths and space | `scientific_lab`, `astronomy_research` | Calculate statistics, fit a line, run symbolic calculus or query NASA astronomy and exoplanet data. Online catalogues require internet. |
| Interactive models | `jarvis_lab`, `virtual_lab`, `spatial_engineer`, `anatomy_connect` | Control the Workbench, explore geometric models, dimension 3D parts or request technical figures through Claude Code. Use `python jarvis.py spatial` for optional 3D assets. |
| Communication | `mail_connect`, `whatsapp_connect` | Read authorised Gmail data, draft local email files or open a WhatsApp draft for review. You send the message yourself. |
| Presentations and media | `presentation_studio`, `creative_studio` | Create editable PowerPoint drafts. Cloud image and video generation requires separate paid access and is disabled by default. |
| Background work | `workflow_jobs`, `jarvis_resume` | Queue supported read tasks and save one explicit progress checkpoint in local plaintext. Keep secrets out of checkpoints. |
| Software | `software_manager`, `self_upgrade` | Find packages, review Windows installations through WinGet and prepare source change proposals. Self-upgrade is disabled by default. |

## Classic offline

Windows desktop setup includes TinyASR. For a standalone offline session, use **Start-Offline.cmd** after the first online launch.

[TinyASR](https://github.com/dkaraush/tinyasr/tree/82df8aaa266baacd80f54f80459028dd24e55b31) (Apache 2.0) provides English and Hindi speech recognition, with TinyLID selecting one language per turn. Mixed-language speech can be less reliable. The setup caches approximately 69 MiB of compressed assets including Silero VAD, the WebAssembly decoder and the upstream license under JarvisAbhay/tinyasr in local app data. The installer verifies each file against a pinned Git blob. Recognition uses in-memory 16 kHz mono audio with no network access. The Windows setup adds a separate Wasmtime runtime for the desktop local speech provider.

Set `JARVIS_STT=auto` (default) for TinyASR first and cached faster-whisper on errors, `tinyasr` to require TinyASR or `whisper` to keep the previous engine. To prepare Whisper separately, install `faster-whisper`, set `JARVIS_STT=whisper` and run `python main.py --prepare`. Silent turns do not trigger a second recognizer. Lite dictation also uses this local selection. TinyASR transcribes speech only. The wake word, command router, optional chat model and installed voices are separate.

### Automatic offline voice and Hey Jarvis on Windows

1. **Start-JARVIS.cmd** prepares TinyASR and [openWakeWord](https://github.com/dscripka/openWakeWord) 0.6 with the Hey Jarvis ONNX model. The bundled upstream pretrained wake models are for noncommercial use under CC BY-NC-SA 4.0.
2. For an optional test with your own voice, run **Check-WakeWord.cmd** with JARVIS closed. Say “Hey Jarvis” twice, pausing between attempts. The local check uses the selected microphone for up to 20 seconds. It prints model scores, never stores recordings and runs no commands.
3. Launch **Start-JARVIS.cmd**. In F8, enable the wake word if off. When the assistant is sleeping, say “Hey Jarvis”, pause, then speak. The saved wake setting is preserved.
4. On a Gemini connection failure, the desktop starts a separate local microphone loop while Gemini retries. Say “Hey Jarvis”, then ask for the time, “18 plus 24”, “open Calculator”, “open Notepad”, “open Brave” or “open Chrome”. Other questions use a suitable installed local Ollama model when available. The offline loop does not run arbitrary tools. If wake detection is off or unavailable, include “Jarvis” in each command. Mute, input lock, push-to-talk and configured voice verification still apply.
5. A successful reconnect releases local capture before Gemini starts listening again. Unfinished audio and replies are discarded. Repeat an interrupted command if needed. Invalid keys and intentional settings reconnects do not switch on fallback. Set `JARVIS_AUTO_OFFLINE=0` before launch to disable it.

### Classic setup

Try `python main.py --text` and type `18 plus 24`. It should print `42`. Type `quit` to exit. For a local voice session, create a separate environment.

```sh
python -m venv .venv-classic
```

On Windows PowerShell, activate with `.\.venv-classic\Scripts\Activate.ps1`. On macOS or Linux, use `source .venv-classic/bin/activate`. While you have internet access, install the voice dependencies and cache TinyASR.

```sh
python -m pip install -r requirements-offline.txt
python main.py --prepare
python jarvis.py offline
```

Say “Jarvis, open Calculator” or “Sakha, what is 18 plus 24?” Try “Jarvis, quit” to exit. Voice mode uses a wake word. Typed commands go straight to the router. Grant microphone permission when needed. Linux may also need PortAudio and eSpeak installed. Windows and macOS use installed voices. If speech output is unavailable, replies still print.

### Local chat is optional

Install `python -m pip install llama-cpp-python` if you want open-ended answers. This can require a C++ build toolchain. Choose an instruct GGUF model with a chat template and set `JARVIS_GGUF` to its local path. I recommend starting with a quantized 1–3B model on a memory-constrained laptop. The original fallback path is `models/llm/Llama-3-8B-Instruct.Q4_K_M.gguf`. Weights are not bundled.

| Setting | Default | Why change it |
| --- | --- | --- |
| `JARVIS_WHISPER` | `base` | Use `tiny` to reduce memory, or a local faster-whisper model directory. Run `--prepare` again after changing model names. |
| `JARVIS_LANGUAGE` | `auto` | Set `en` or `hi` for a single language. |
| `JARVIS_BEAM` | `1` | Try `5` if speech recognition misses words. This can take longer. |
| `JARVIS_STT_DEVICE` | `cpu` | Use `cuda` only with a compatible GPU and CTranslate2 runtime. |
| `JARVIS_IDLE_SECONDS` | `120` | Use `0` to release the chat model after each reply. Reloading adds latency. |
| `JARVIS_NETWORK_SKILLS` | Off | Set `1` to opt into opening YouTube and the Windows WinGet install flow. |

Classic keeps inference local after preparation. It does not fall back to Gemini. Apps you launch may use their own network connections. Face commands need OpenCV and camera permission. The existing camera backend targets Windows. Phone pairing and the animated desktop interface run in Live.

### What changed under the hood

- I adapted MARK LVIII’s speech detection to process 20 ms frames. It buffers the start of a word, waits for 700 ms of quiet after speech and caps a turn at 15 seconds. It sends audio to the selected local recognizer in memory.
- I kept the local command router and wake-word aliases. App shortcuts and simple arithmetic bypass chat. Face recognition loads on demand. The router now passes the actual user prompt to the chat model.
- I removed an idle background thread from Classic because the active brain had no learning callback. The first chat question loads the GGUF model, and a timer frees it after inactivity.

In one Linux smoke test, a synthetic “Jarvis, open Calculator” ended capture at 3.02 seconds. The old capture window was fixed at five seconds. With Base Whisper and a Qwen2.5 0.5B Q4_K_M test model, process memory went from **218 MiB** before chat to **869 MiB** with chat loaded and **300 MiB** after release. I used a one-second timeout for the test and mocked app launch. These figures exclude physical microphone latency and will vary by hardware, model and language.

## Gemini Live

### Windows and macOS quick start

1. Install 64-bit Python 3.11, 3.12 or 3.13. Extract the project ZIP to a short, writable path or clone the repository.
2. Double-click **Start-JARVIS.cmd** on Windows or **Start-JARVIS.command** on macOS. If the executable bit was lost on extraction, run `sh Start-JARVIS.command` in Terminal from this directory. On Mac, allow microphone access and grant Accessibility or Screen Recording only for the features you use. The first launch downloads the pinned MARK LVIII source, builds a private virtual environment, runs upstream setup including Playwright browsers, installs JARVIS features, and checks discovery. Later launches reuse that runtime.
3. Choose Gemini in the setup window and enter a key from your own **unbilled** Google AI Studio project. Do not paste keys into code or chat. Check the microphone and output device and try “Calculate six times seven” and “Remember my progress. Next I need to test the mic.” Then ask “Kal kahan chhoda tha?”
4. Set a dedicated folder in Workspace settings before asking for files, research exports or local project work. Start small. Optional connectors need their own accounts or software.

Cloud mode sends audio, relevant context and tool results to Gemini. Free access depends on Google's quotas and availability. A key alone cannot prove billing is disabled. This launcher does not set up billing. Paid generation in the recovered Creative Studio and self-upgrade are off by default. No automatic switch from offline to cloud.

### Windows installation checks

The launcher selects a supported 64-bit interpreter, creates an isolated environment and retries interrupted source downloads. It installs the Python libraries for PDF reading, PowerPoint, symbolic maths and Gmail authentication. Signing in to Gmail is optional. The installer checks package compatibility and verifies all 26 JARVIS actions.

If the app closes during setup, read the last message in the launcher window. Run these from PowerShell in the extracted folder if you need to diagnose or repair an installation.

| Command | When to use it |
| --- | --- |
| `.\Start-JARVIS.cmd check` | Confirm that all 26 built-ins registered. This does not test your microphone or online accounts. |
| `.\Start-JARVIS.cmd setup` | Repair dependencies and retry browser downloads after a network interruption. Close JARVIS first. Your existing settings stay in place. |
| `.\Start-JARVIS.cmd benchmark` | Check wave and face rendering without a Gemini key. |

If the Playwright download is blocked, Live can still open. Automated browsing needs the browser downloads to finish. If typed requests work but speech fails, check Windows microphone privacy settings and the input device under F8.

### Vision

Closing the Vision window keeps JARVIS running in a translucent 288 × 58 widget. Drag its waveform or label to move it. It stays above ordinary windows by default. Change this in F8 → Windows → Keep widget above other apps. Use the arrow to maximize or the three dots for a normal window, Settings or **Quit JARVIS**. The microphone and any enabled gestures continue as configured. With Live connected and listening, say “Jarvis, widget mode” or “Jarvis, open the main window”. Muting still takes priority. The widget remembers its position separately from the voice configuration.


Say “JARVIS, appear” or “Sakha, wave mode”. The upper-right button switches views, pairs a phone, attaches a file, accepts typed input, mutes or interrupts speech. Phone pairing needs the Live dashboard running. Press F8 for JARVIS settings and select Wave, Fragments or Core. Your selection survives restarts. Background briefings stay behind View result. Close the result to return to your selected view. The upstream console is available only through the explicit troubleshooting command below. The task indicator follows code jobs, active desktop tasks and workflow workers. An individual tool may finish before the next poll. The face uses the upstream mesh and speech timing with custom particle lighting. Keep the preview personal and noncommercial.

Use the commands below from the project folder. On macOS substitute python3 for python.

| Command | Purpose |
| --- | --- |
| python jarvis.py | Default Gemini Live launch. Existing provider preferences are preserved |
| python jarvis.py menu | Choose a mode |
| python jarvis.py console | Launch Live with the upstream console for troubleshooting |
| python jarvis.py benchmark | After setup, measure the isolated renderer at 720p, without an API key |
| python jarvis.py lite | Local lightweight console, no Gemini setup |
| python jarvis.py offline | Local voice assistant in the active Classic environment |
| python jarvis.py live | Install if absent and open Gemini Live |
| python jarvis.py setup | Install or repair dependencies and recheck an existing runtime |
| python jarvis.py check | Check built-in action discovery |
| python jarvis.py spatial | Download and verify optional Three.js and MediaPipe assets for both 3D tools |
| python jarvis.py lab | Start the separate Science Lab dashboard. Leave it open while using Live. |
| python jarvis.py extensions | Open the optional drop-in folder. Restart after adding trusted code. |

The Live runtime lives at `%LOCALAPPDATA%\JarvisAbhay\87ae1c6c50\live`. On macOS the path is `~/JarvisAbhay/87ae1c6c50/live`. Its sibling venv holds Python dependencies. Keep config, memory and credentials private. Setup preserves installed code and user settings on repeat runs. Changes to bundled features in a newer checkout are not automatically copied over an existing installation.

### Built in versus optional

[26 built-in actions](online/features.txt) register through the native action loader. They cover document and repository search, coding, research, calculations, notebooks, GitHub, communications, workflows, presentations, spatial tools and task recall. **jarvis_resume** stores one explicitly requested checkpoint in local plaintext. **jarvis_lab** controls the interactive Science Lab. Spatial geometry, Anatomy, cloud services and external app integrations depend on the corresponding local assets, accounts and tools. Live installs the four dependency lists in `online/requirements-*.txt` during setup. The original pack notes describe older standalone installers and are for historical reference only.

For future features, use the separate extensions folder. A trusted Python file defines a PLUGIN dictionary with name, description and OBJECT parameters plus a run(parameters) function. Names must be unique. Extensions execute with local user permissions. They are independent of the 26 bundled actions.

Vision only retains the current renderer, reuses a float buffer, pauses frame drawing while minimized and slows idle repaints. Live defaults numeric thread pools to one thread unless explicitly set in the parent environment. The benchmark measures two isolated draws repeatedly. Its resident memory includes the test process and excludes the running assistant. For a real comparison, check the entire process tree in Task Manager or Activity Monitor after launch, during voice playback and while minimized.

## JARVIS Link for Android

[Version 0.6 setup, Phone Link voice shortcuts, sharing controls and private VPN access](companion/README.md)

Use the [Android companion review workflow](https://github.com/Mahadev2004/Jarvis-Ai-Model/actions/workflows/android-review.yml) for the latest successful main build. The older tracked APK predates the new features. Version 0.5 adds timed phone routines, charging triggers and guided swipe sequences alongside optional on-device Gemma inference and concurrent front and rear previews on compatible hardware. It includes phone commands, named routines, local touch controls, the Science Lab and optional standalone Gemini sessions. Paired mode needs no phone key. See [Projects and Link](PROJECTS.md) for permissions, usage and limits. Back up phone notes before replacing an older test build. Review signing keys differ and Android may require uninstalling and pairing again.

### Pair once

1. Use a private Wi-Fi network shared by the computer and phone. Extract this package into a new writable directory. Install Python 3.11–3.13. Start Start-JARVIS.cmd on Windows or Start-JARVIS.command on Mac. Allow time for first-run setup. Enter the Gemini key only on the computer. Earlier Live settings and feature code are reused if present. Run this version's launcher every time. The legacy console mode skips the Link integration.
2. Open the control button → Pair phone. If Windows prompts for network access, use a trusted private network only. The dashboard uses HTTPS on TCP 8001. The existing HTTP port 8000 redirects. Do not forward either port to the Internet.
3. Install the review APK on Android 9 or later. Open JARVIS Link → Scan laptop QR. Allow camera access and scan directly from inside the app. Confirm the computer address. The native app checks the certificate fingerprint from this QR. Do not share the code. The QR lasts ten minutes, can be used once, and is shared with the legacy browser login. Scanning in a regular camera/browser first consumes it. Only one native companion can be paired at a time.
4. When Connected · Live appears, type “Open Calculator on my laptop” or tap Dictate, review the transcript, and send. The phone sends text to your desktop Gemini session. Dictation uses the phone's configured speech provider and requests offline recognition when available. Queued means accepted by the dashboard, not completed. Confirm the result in the reply or on the laptop. The app shows recent assistant replies, including other speech in the same session, for up to two minutes. It does not stream the laptop screen.
5. To receive phone alerts on the laptop, open Phone settings in the app. Android notification access allows reading all notifications. This app uses only the package, notification flags and visibility. It forwards only the app category for the switches you enable. All are off initially. No sender, message, OTP or attachment is forwarded. No backfill. Repeated alerts from one app within four seconds are grouped. For minimized JARVIS, computer notification permissions and a working system tray are needed.
6. To receive laptop requests on Android allow the app to display notifications. Keep the app open or opt into background polling under Phone settings with notification access granted. Ask JARVIS to check the phone battery, find the phone, request a timer, or open Clock, WhatsApp or Wi-Fi settings. Android shows a tap-to-open request for apps and timers. Find phone plays a brief ringtone subject to sound settings. The phone checks for requests every 2–8 seconds while visible or roughly 30 seconds with background mode enabled. Power saving and Android restrictions can delay or prevent delivery. Requests expire after 45 seconds and are not retried automatically.
7. Disconnect Android on the laptop revokes the native link. Also use Unpair in the app to clear its local settings and revoke Android notification access in system settings if no longer wanted. Use the existing web dashboard's separate device controls for old browser sessions.

### Limits and diagnostics

- Keep the laptop awake, connected, and JARVIS Live running. The app requires a reachable private IPv4 address. Guest Wi-Fi isolation, VPN routing and firewalls can block access. Link tries private LAN discovery and an optional VPN address. Pair again if the certificate changes. Commands respect JARVIS input lock. OS lock screens and local approvals can still prevent execution. There is no unattended login or general remote desktop.
- A disconnected command is never silently retried. Check the laptop before repeating a request. Alerts are best effort. If the listener is restricted on your Android build, phone command entry still works without notification access.
- The laptop stores a hash of the pairing token in its private runtime config folder. The phone stores an encrypted token using Android Keystore. Native and browser pairing are distinct after login. This is a locally signed review APK. A build signed with another key will require uninstalling the previous test build and pairing again.
- The desktop tests cover the link routes with FastAPI TestClient (requires fastapi and httpx). Run python -m unittest test_companion in an environment with these dependencies. The APK was compiled for target SDK 35, signature verified and aligned. Physical camera, background notification delivery, OS-specific approvals and a live Gemini session have not been exercised here.
- To rebuild on Linux use companion/build.sh with JDK 21, Gradle 9.6.1, Android platform 36 and Build Tools 35.0.0, Python 3 and ANDROID_HOME set. This script is for test builds only. The release variant uses the local Gradle debug key. GitHub review builds can have different signatures. APK includes ZXing Core 3.5.3 and the Apache 2.0 licence. See companion/assets/NOTICE.txt.

## Hosted workspaces

Use these opt-in shortcuts in Vision or Classic, or launch a site directly from the terminal. Each opens in your browser on demand. No second assistant, API key or background lab server is required.

| Website | Voice examples | Terminal |
| --- | --- | --- |
| [Cosmos](https://jarvis-cosmos.clymber-lab.workers.dev/) | Open Cosmos · Open astronomy lab · Open black hole · Open quantum lab · Open waves lab | `python jarvis.py cosmos` |
| [Genesis](https://jarvis-genesis.clymber-lab.workers.dev/) | Open Genesis · DNA lab kholo · Open experiment lab · Open chemistry lab · Open anatomy lab | `python jarvis.py genesis` |
| [Forge](https://jarvis-forge.clymber-lab.workers.dev/) | Open Forge · Open maths lab · Open engineering lab · Open neural network lab · Open whiteboard | `python jarvis.py forge` |
| [Nexus](https://jarvis-nexus.clymber-lab.workers.dev/) | Open Nexus · Open research papers · Open knowledge graph · Open lab archive | `python jarvis.py nexus` |

### First connected session

1. Start JARVIS in Vision or run `python main.py --text` for a keyboard test. Keep that process open. A direct site visit or a one-shot `python jarvis.py cosmos` launch runs independently.
2. Say **Jarvis, open astronomy lab**. If your browser requests access to the local network for the official lab, allow it for that origin to enable the link. Wait for **JARVIS connected**. The first connection can require a separate permission on each site.
3. Try **Jarvis, set star mass to two**, **pause simulation**, **zoom in**, **resume simulation** or **save snapshot**. Classic voice mode requires the wake word for each command. The desktop routes a limited command vocabulary to the most recently focused linked lab. Read the result on screen.
4. Try **Open physics lab** and **set gravity to 3.7**, **open neural network lab** and **train network**, or **open 3D heart** and **set separation to 0.5**. **Open Cosmos** starts the interactive universe. **Open wormhole lab**, **open quantum well** and **open chaos lab** select other models.
5. **Open Nexus** in the same session to import new saved readings. The lab sends its mode, timestamp and displayed result only. The local session retains up to 100 summaries in memory. Imported copies remain in the Nexus notebook. Older results can also be imported via Export JSON. Reopen a lab through JARVIS after a refresh or restart. Opening the same lab again replaces its previous link.

### Hands, voice and offline use

Select **Hands** to enable local MediaPipe tracking. Pinch and drag horizontally to rotate, vertically to adjust the first slider, or use two pinches to zoom. Hold a fist to pause, a palm to resume, or two fingers up to advance. Pinch to choose a world or draw on Forge's whiteboard. Switching tabs stops tracking. First use downloads the model. The browser's **Speak** button uses one-shot browser speech recognition, which may send audio to the browser provider. Use **Controls** for typed commands.

Only a local loopback port opens, on demand. Each site gets a different temporary token in a URL fragment, removed from the address bar on load. Do not share the launch URL. There is no command execution endpoint. If local connections are blocked, use standalone controls. App pages cache after first successful load in a supported browser. Camera files and 3D organs cache on first use. Cloud services, uncached files and browser speech may need internet.

**Ask Nexus** searches local notes by terms and topic. Optional Gemini search uses an in-memory key supplied in Nexus. It sends the question and up to 24 passages directly to Google for embeddings and selected passages for generation. Provider quotas and charges may apply. The desktop Gemini key is never shared automatically.

For the original local gesture lab, use **Open science lab** in Vision or run `python jarvis.py lab`. Native app commands remain available.

## Science Lab

**Start here.** Extract the ZIP into its own folder for a clean test. On Windows double-click Science-Lab.cmd. On macOS open Science-Lab.command or run `sh Science-Lab.command`. Python 3.11–3.13 is recommended. These launchers open a loopback server on port 8765 and need no model, subscription or Gemini key. Stop the server with Ctrl+C before opening another instance.

- Select a world and press Explore or tap twice. Rotate by dragging, zoom with wheel or touch, and change the model parameter. Use the arrows, R, + and −. Save PNG exports the scene. Guide lists controls. Workbench opens the four earlier labs and their save history. The existing Gemini command bridge still targets those four modules.
- Run Install-Gestures once with internet access to download the verified MediaPipe assets. Then use Gestures on the universe screen or press G and allow camera access. The camera is optional, runs in a local worker and stops when hidden. If loading fails, check the installer output. Mouse and touch remain available.
- To link gestures to Live, launch Start-JARVIS, say “Jarvis, activate core”, then “Open science lab” or use the control menu. Enable gestures in that tab. Keep the tab visible. The desktop link is temporary and ends on refresh or when you stop the lab server. A standalone lab only controls itself.
- Point with an index finger, then pinch to select and drag. A direct pinch rotates. Two pinches change zoom. Swipe with an open hand to change the selected experiment. Hold a palm to stop narration and linked Live speech, hold a fist to pause or resume, raise two fingers to switch views, or hold a thumb up to enter a selected experiment. The recogniser expects upright hands. It cannot approve external actions, move desktop files or control other apps.
- The six explorers are teaching models. Strings uses classical standing waves. Quantum well uses a stationary infinite well. Only the horizon radius is quantitative in Black hole. Wormhole illustrates a geometric slice. Geometry draws twisted strips. Chaos integrates the Lorenz equations with RK4, step 0.01, over 40 model time units and then repeats. The dim trace shows the full trajectory. The central core is decorative.
- The universe uses projected 3D curves and particles on Canvas. It caps drawing at roughly 30 FPS. The desktop core uses Qt. The Calystria site and Sagar Tamang’s ULTRON UI inspired the navigation and interaction design. No assets from those sites are bundled.

## JARVIS Lite

**Start a focus timer, check a calculation or open Notepad without loading an 8B language model.**


### Try the browser demo

Download [index.html](index.html) and open it in a modern browser. Try “calculate 18% of 2450”, “timer 10 seconds” or “time”. All three run in the tab. Closing the tab clears the session and cancels the timer. The standalone demo has no microphone, AI model or desktop access.

### Use the local console

With Python 3.11, run this from the project folder.

```sh
python console_lite.py
```

The console opens on a temporary loopback port. Keep the terminal open and press Ctrl+C to stop. No packages or model downloads are required for the basic features. On Windows, try “open notepad” or “open calculator”. Only those two executables are supported. Keep the server local.

### Optional offline models

Install only the features you need in a virtual environment. Download model files separately before going offline.

- **Dictation** — Use the Classic offline setup above or install faster-whisper and sounddevice with a cached Whisper model. The mic records five seconds on the host. Review the transcript before sending.
- **Chat** — Install `python -m pip install llama-cpp-python`. Set `JARVIS_GGUF` to a compatible local instruct GGUF file. A small quantized model is a better starting point on a memory-constrained laptop. The fallback path is `models/llm/Llama-3-8B-Instruct.Q4_K_M.gguf`. Type “ask explain recursion in two sentences”. Each request is independent.

Lite releases its optional models after each request. It has no continuous listening, spoken replies or phone link.

## Tests

The [Windows workflow](.github/workflows/windows-install.yml) targets Windows Server 2022 with 64-bit Python 3.11. It checks an installation in paths containing spaces, launches both browser engines, exercises the first-run UI without a key, benchmarks rendering and checks that repair keeps a configuration file. See [run history](https://github.com/Mahadev2004/Jarvis-Ai-Model/actions/workflows/windows-install.yml) for actual results. These checks do not exercise physical audio devices, a real Gemini conversation or an Android phone.

Run `python -m unittest test_offline test_jarvis test_console_lite` with NumPy installed. Link tests use `python -m unittest test_companion` with FastAPI and httpx installed. In `online/mark-science-lab`, run `python -m unittest discover -s tests` and `node --test tests/*.test.mjs`.

## Credits and licensing

I adapted the voice activity detector and Whisper settings from [FatihMakes’ pipeline](https://github.com/FatihMakes/Mark-LVIII/blob/87ae1c6c50acbbee19020fe646b0f04512a70635/providers/engine_pipeline.py) and [Whisper provider](https://github.com/FatihMakes/Mark-LVIII/blob/87ae1c6c50acbbee19020fe646b0f04512a70635/providers/stt_whisper.py). I changed the buffering, end-of-turn handling and model loading to work with my synchronous Classic router.

Gemini Live, the current Qt window and the action/extension framework come from [FatihMakes / MARK LVIII](https://github.com/FatihMakes/Mark-LVIII/tree/87ae1c6c50acbbee19020fe646b0f04512a70635), copyright 2026 FatihMakes, [CC BY-NC 4.0](online/MARK-LICENSE.txt). Personal, noncommercial use. The launcher downloads that version separately and modifies the staged prompt and settings hook. The recovered LVI packs were converted to native actions with shared settings, isolated installation, an explicit task checkpoint and a Science Lab adapter. The identical LVI licences are consolidated [here](online/notes/research-creator/LICENSE). The portable voice example and old launcher are reference sources only.

The Android client uses ZXing Core for QR scanning. See [third-party notices](companion/assets/NOTICE.txt). I drew inspiration for the lab from Calystria and Sagar Tamang’s ULTRON interface. I keep API keys, local models, signing keys and personal settings out of new releases.

## Built-in project workspace

Press F9 or say “Jarvis, open projects” in Vision. [Projects and Link](PROJECTS.md) covers the built-in project team, linked knowledge, custom modules, local MCP tools, Voice ID, phone controls, reference coverage and remaining gaps. The F9 Actions menu includes a PDF queue, model cost estimates, scoped worker tasks, optional hosted desktops, Composio, Telegram and screen-assisted Pilot. None of the four reference projects needs to be running. Close the main window to keep the assistant in its draggable widget. Use Quit JARVIS to exit.

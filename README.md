# JARVIS · Sakha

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

## Classic offline

Try `python main.py --text` and type `18 plus 24`. It should print `42`. Type `quit` to exit. For a local voice session, create a separate environment.

```sh
python -m venv .venv-classic
```

On Windows PowerShell, activate with `.\.venv-classic\Scripts\Activate.ps1`. On macOS or Linux, use `source .venv-classic/bin/activate`. While you have internet access, install the voice dependencies and cache Whisper.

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

- I adapted MARK LVIII’s speech detection to process 20 ms frames. It buffers the start of a word, waits for 700 ms of quiet after speech and caps a turn at 15 seconds. It sends audio directly to Whisper in memory.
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

### Vision

Say “JARVIS, appear” or “Sakha, wave mode”. The upper-right button switches views, pairs a phone, attaches a file, accepts typed input, mutes or interrupts speech. Phone pairing needs the Live dashboard running. Use F8 for the full console and settings. The task indicator follows code jobs, active desktop tasks and workflow workers. An individual tool may finish before the next poll. The face uses the upstream mesh and speech timing with custom particle lighting. Keep the preview personal and noncommercial.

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

[26 built-in actions](online/features.txt) register through the native action loader. They cover document and repository search, coding, research, calculations, notebooks, GitHub, communications, workflows, presentations, spatial tools and task recall. **jarvis_resume** stores one explicitly requested checkpoint in local plaintext. **jarvis_lab** controls the interactive Science Lab. Spatial geometry, Anatomy, cloud services and external app integrations depend on the corresponding local assets, accounts and tools. Optional Python packages are listed in online/requirements-*.txt. The original pack notes describe older standalone installers and are for historical reference only.

For future features, use the separate extensions folder. A trusted Python file defines a PLUGIN dictionary with name, description and OBJECT parameters plus a run(parameters) function. Names must be unique. Extensions execute with local user permissions. They are independent of the 26 bundled actions.

Vision only retains the current renderer, reuses a float buffer, pauses frame drawing while minimized and slows idle repaints. Live defaults numeric thread pools to one thread unless explicitly set in the parent environment. The benchmark measures two isolated draws repeatedly. Its resident memory includes the test process and excludes the running assistant. For a real comparison, check the entire process tree in Task Manager or Activity Monitor after launch, during voice playback and while minimized.

## JARVIS Link for Android

One JARVIS session runs on your computer. The native companion in companion/ uses the same MARK dashboard and command queue. Android needs no Gemini key. The APK also contains the touch version of the Science Lab. This build supersedes the separate OpenUltron adapter. It keeps the instant phone actions idea and uses a small native client instead of a second AI or Accessibility Pilot.

[Download JARVIS-Link.apk](https://github.com/Mahadev2004/Jarvis-Ai-Model/raw/refs/heads/main/companion/JARVIS-Link.apk) for Android 9 or newer. This review build has not been tested on a physical phone.

APK SHA-256 `727f1a3fa21fd0eff5d7cb8dffb778ed5ae1121cf6f8fdf5db4f891ff355d576`

### Pair once

1. Use a private Wi-Fi network shared by the computer and phone. Extract this package into a new writable directory. Install Python 3.11–3.13. Start Start-JARVIS.cmd on Windows or Start-JARVIS.command on Mac. Allow time for first-run setup. Enter the Gemini key only on the computer. Earlier Live settings and feature code are reused if present. Run this version's launcher every time. The legacy console mode skips the Link integration.
2. Open the control button → Pair phone. If Windows prompts for network access, use a trusted private network only. The dashboard uses HTTPS on TCP 8001. The existing HTTP port 8000 redirects. Do not forward either port to the Internet.
3. Install the review APK on Android 9 or later. Open JARVIS Link → Scan laptop QR. Allow camera access and scan directly from inside the app. Confirm the computer address. The native app checks the certificate fingerprint from this QR. Do not share the code. The QR lasts ten minutes, can be used once, and is shared with the legacy browser login. Scanning in a regular camera/browser first consumes it. Only one native companion can be paired at a time.
4. When Connected · Live appears, type “Open Calculator on my laptop” or tap Dictate, review the transcript, and send. The phone sends text to your desktop Gemini session. Dictation uses the phone's configured speech provider and requests offline recognition when available. Queued means accepted by the dashboard, not completed. Confirm the result in the reply or on the laptop. The app shows recent assistant replies, including other speech in the same session, for up to two minutes. It does not stream the laptop screen.
5. To receive phone alerts on the laptop, open Phone settings in the app. Android notification access allows reading all notifications. This app uses only the package, notification flags and visibility. It forwards only the app category for the switches you enable. All are off initially. No sender, message, OTP or attachment is forwarded. No backfill. Repeated alerts from one app within four seconds are grouped. For minimized JARVIS, computer notification permissions and a working system tray are needed.
6. To receive laptop requests on Android allow the app to display notifications. Keep the app open or opt into background polling under Phone settings with notification access granted. Ask JARVIS to check the phone battery, find the phone, request a timer, or open Clock, WhatsApp or Wi-Fi settings. Android shows a tap-to-open request for apps and timers. Find phone plays a brief ringtone subject to sound settings. The phone checks for requests every 3 seconds while visible or roughly 15 seconds with background mode enabled. Power saving and Android restrictions can delay or prevent delivery. Requests expire after 45 seconds and are not retried automatically.
7. Disconnect Android on the laptop revokes the native link. Also use Unpair in the app to clear its local settings and revoke Android notification access in system settings if no longer wanted. Use the existing web dashboard's separate device controls for old browser sessions.

### Limits and diagnostics

- Keep the laptop awake, connected, and JARVIS Live running. The app requires a reachable private IPv4 address. Guest Wi-Fi isolation, VPN routing and firewalls can block access. A changed IP can require a new QR and a fresh dashboard certificate. Commands respect JARVIS input lock. OS lock screens and local approvals can still prevent execution. There is no unattended login or general remote desktop.
- A disconnected command is never silently retried. Check the laptop before repeating a request. Alerts are best effort. If the listener is restricted on your Android build, phone command entry still works without notification access.
- The laptop stores a hash of the pairing token in its private runtime config folder. The phone stores an encrypted token using Android Keystore. Native and browser pairing are distinct after login. This is a locally signed review APK. A build signed with another key will require uninstalling the previous test build and pairing again.
- The desktop tests cover the link routes with FastAPI TestClient (requires fastapi and httpx). Run python -m unittest test_companion in an environment with these dependencies. The APK was compiled for target SDK 35, signature verified and aligned. Physical camera, background notification delivery, OS-specific approvals and a live Gemini session have not been exercised here.
- To rebuild on Linux use companion/build.sh with JDK 17 or 21, Android platform 35 and Build Tools 35.0.0, Python 3, zip, curl and ANDROID_HOME set. This script is for test builds only. It uses an ephemeral review key by default. APK includes ZXing Core 3.5.3 and the Apache 2.0 licence. See companion/assets/NOTICE.txt.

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

- **Dictation** — Install `python -m pip install faster-whisper sounddevice`. Set `JARVIS_WHISPER` to a local faster-whisper model directory or pre-cache the default tiny model. The mic records five seconds on the host. Review the transcript before sending.
- **Chat** — Install `python -m pip install llama-cpp-python`. Set `JARVIS_GGUF` to a compatible local instruct GGUF file. A small quantized model is a better starting point on a memory-constrained laptop. The fallback path is `models/llm/Llama-3-8B-Instruct.Q4_K_M.gguf`. Type “ask explain recursion in two sentences”. Each request is independent.

Lite releases its optional models after each request. It has no continuous listening, spoken replies or phone link.

## Tests

Run `python -m unittest test_offline test_jarvis test_console_lite` with NumPy installed. Link tests use `python -m unittest test_companion` with FastAPI and httpx installed. In `online/mark-science-lab`, run `python -m unittest discover -s tests` and `node --test tests/*.test.mjs`.

## Credits and licensing

I adapted the voice activity detector and Whisper settings from [FatihMakes’ pipeline](https://github.com/FatihMakes/Mark-LVIII/blob/87ae1c6c50acbbee19020fe646b0f04512a70635/providers/engine_pipeline.py) and [Whisper provider](https://github.com/FatihMakes/Mark-LVIII/blob/87ae1c6c50acbbee19020fe646b0f04512a70635/providers/stt_whisper.py). I changed the buffering, end-of-turn handling and model loading to work with my synchronous Classic router.

Gemini Live, the current Qt window and the action/extension framework come from [FatihMakes / MARK LVIII](https://github.com/FatihMakes/Mark-LVIII/tree/87ae1c6c50acbbee19020fe646b0f04512a70635), copyright 2026 FatihMakes, [CC BY-NC 4.0](online/MARK-LICENSE.txt). Personal, noncommercial use. The launcher downloads that version separately and modifies the staged prompt and settings hook. The recovered LVI packs were converted to native actions with shared settings, isolated installation, an explicit task checkpoint and a Science Lab adapter. The identical LVI licences are consolidated [here](online/notes/research-creator/LICENSE). The portable voice example and old launcher are reference sources only.

The Android client uses ZXing Core for QR scanning. See [third-party notices](companion/assets/NOTICE.txt). I drew inspiration for the lab from Calystria and Sagar Tamang’s ULTRON interface. I keep API keys, local models, signing keys and personal settings out of new releases.

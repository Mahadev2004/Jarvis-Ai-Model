# JARVIS · Sakha

A desktop assistant with three separate launch paths. Your existing offline setup and a separate installation of MARK can coexist with Gemini Live.

### Windows quick start

1. Install 64-bit Python 3.11, 3.12 or 3.13. Extract the project ZIP to a short, writable path or clone the repository.
2. Double-click **Gemini-Live.cmd**. The first launch downloads the pinned MARK LVIII source, builds a private virtual environment, runs upstream setup including Playwright browsers, installs JARVIS features, and checks discovery. Later launches reuse that runtime.
3. Choose Gemini in the setup window and enter a key from your own **unbilled** Google AI Studio project. Do not paste keys into code or chat. Check the microphone and output device and try “Calculate six times seven” and “Remember my progress. Next I need to test the mic.” Then ask “Kal kahan chhoda tha?”
4. Set a dedicated folder in Workspace settings before asking for files, research exports or local project work. Start small. Optional connectors need their own accounts or software.

Cloud mode sends audio, relevant context and tool results to Gemini. Free access depends on Google's quotas and availability. A key alone cannot prove billing is disabled. This launcher does not set up billing. Paid generation in the recovered Creative Studio and self-upgrade are off by default. No automatic switch from offline to cloud.

### Launch options

Double-click **Start-JARVIS.cmd** or use the commands below.

| Command | Purpose |
| --- | --- |
| python jarvis.py lite | Local lightweight console, no Gemini setup |
| python jarvis.py offline | Original main.py using your current Python environment, models and dependencies |
| python jarvis.py live | Install if absent and open Gemini Live |
| python jarvis.py setup | Install or repair dependencies and recheck an existing runtime |
| python jarvis.py check | Check built-in action discovery |
| python jarvis.py spatial | Download and verify optional Three.js and MediaPipe assets for both 3D tools |
| python jarvis.py lab | Start the separate Science Lab dashboard. Leave it open while using Live. |
| python jarvis.py extensions | Open the optional drop-in folder. Restart after adding trusted code. |

Use your original activated environment for Classic. The original main.py retains its network-dependent skills and speech output. No process in the Live launch path starts Classic or preloads its local Llama and Whisper models.

The Live runtime lives at `%LOCALAPPDATA%\JarvisAbhay\87ae1c6c50\live`. Its sibling venv holds Python dependencies. Keep config, memory and credentials private. Setup preserves installed code and user settings on repeat runs. Changes to bundled features in a newer checkout are not automatically copied over an existing installation.

### Built in versus optional

[26 built-in actions](online/features.txt) register through the native action loader. They cover document and repository search, coding, research, calculations, notebooks, GitHub, communications, workflows, presentations, spatial tools and task recall. **jarvis_resume** stores one explicitly requested checkpoint in local plaintext. **jarvis_lab** controls the interactive Science Lab. Spatial geometry, Anatomy, cloud services and external app integrations depend on the corresponding local assets, accounts and tools. Optional Python packages are listed in online/requirements-*.txt. The original pack notes describe older standalone installers and are for historical reference only.

For future features, use the separate extensions folder. A trusted Python file defines a PLUGIN dictionary with name, description and OBJECT parameters plus a run(parameters) function. Names must be unique. Extensions execute with local user permissions. They are independent of the 26 bundled actions.

### Sources and scope

Gemini Live, the current Qt window and the action/extension framework come from [FatihMakes / MARK LVIII](https://github.com/FatihMakes/Mark-LVIII/tree/87ae1c6c50acbbee19020fe646b0f04512a70635), copyright 2026 FatihMakes, [CC BY-NC 4.0](online/MARK-LICENSE.txt). Personal, noncommercial use. The launcher downloads that version separately and modifies the staged prompt and settings hook. The recovered LVI packs were converted to native actions with shared settings, isolated installation, an explicit task checkpoint and a Science Lab adapter. The identical LVI licences are consolidated [here](online/notes/research-creator/LICENSE). The portable voice example and old launcher are reference sources only.

No personal Mark clone, API key, or local account settings are imported. The original offline assistant predates the Live integration and has separate provenance. UI concepts are pending selection.

### JARVIS Lite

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

The classic launcher constructs Whisper and Llama at startup. Lite runs one model request at a time in a separate process and releases it after each request. This trades repeated loading time for lower idle memory. Peak memory still depends on the selected model. Workers time out after two minutes. Lite omits always-on listening, spoken replies, background learning and the full skill router.

### Tests

Run `python -m unittest test_console_lite` for HTTP routing, origin checks, shortcut restrictions and mocked chat. Hardware and model compatibility require separate local testing.

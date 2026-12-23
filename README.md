# JARVIS Lite

**Start a focus timer, check a calculation or open Notepad without loading an 8B language model.**

This is a lightweight companion to the original JARVIS voice assistant. It adapts an existing project. The upstream source and licence have yet to be verified. The new work here is the Lite interface, command handling, local Python bridge and on-demand model workers. The existing assistant remains available through `main.py`.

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

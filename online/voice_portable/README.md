# Mark-LV voice path: portable integration

A new, minimal **adaptation**, not a verbatim copy or exact reproduction of Mark-LV.
Runs a speech-to-text -> model -> streaming sentence segmentation -> text-to-speech loop.
The only LLM contract is `stream(messages) -> Iterator[str]`, where each item is a text delta.
Swap in any model using `CallableLLM(fn)` or `OpenAICompatibleLLM(...)`.

## Usage

`pip install -r requirements.txt`
`python example.py`

Set `LLM_MODEL`, `LLM_BASE_URL`, and `LLM_API_KEY` first.
The first Whisper run downloads model weights. EdgeTTS requires network.
Microphone/speaker devices must be present.

Custom model:
```python
from voice_bridge import VoiceAssistant, CallableLLM
assistant = VoiceAssistant(llm=CallableLLM(lambda messages: my_model(messages)))
assistant.listen_once()
```

Text-only test: `VoiceAssistant(llm=CallableLLM(...)).respond("hello", speak=False)`.
Supply stubs for `stt` and `tts` in unit tests.

## Direct source-function inventory

- `main.py`: `JarvisLive._listen_audio` (16kHz microphone capture, wake gate, PTT, echo tail), `_send_realtime` (PCM to Gemini), `_receive_audio` (audio chunks, user/output transcripts, tool response, turn finalization), `_play_audio` (24kHz PCM playback), `interrupt`, `speak`, `_build_config`, `_execute_tool`.
- `core/stt.py`: `WhisperSTT.transcribe` and `VoskSTT.process_chunk`.
- `core/tts.py`: `EdgeTTSEngine.speak`, `KokoroTTSEngine.speak`, `ElevenLabsTTSEngine.speak`, `TTSPlayer.speak/stop`, `create_tts_player`.
- `core/llm_client.py`: `call_llm`, `call_llm_stream`, `_stream_openai`, `call_llm_text` (Ollama or OpenAI-compatible text generation; supports tool call structures).
- `core/echo.py`: `EchoGuard.note_output`, `EchoGuard.is_user_speech` (echo suppression).
- `core/wake_word.py`: local wake detection.
- `core/audio_devices.py`: `configure`, `list_devices`, `resolve`.

## Important limitations

The original main conversational route is *Gemini Live native speech-to-speech*,
not Whisper -> arbitrary LLM -> Edge TTS. This adaptation replaces that route
to remove Gemini coupling. It does not transfer Gemini Live's native
speech timing, emotion/proactivity, full-duplex interaction, native tool calls,
session resumption, or synchronized visemes.

The simple RMS energy gate is **not** Mark-LV's wake-word / acoustic echo
filter; use a robust VAD and audio echo cancellation for production.
There is no automatic acoustic barge-in. You can manually call `interrupt()`.
The provided OpenAI-compatible adapter emits text only; implement model-specific
tool dispatch, content safety checks, and streaming error/retry logic separately.

Original repository: https://github.com/FatihMakes/Mark-LV
Review its LICENSE before redistributing upstream code.

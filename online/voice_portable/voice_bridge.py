"""Provider-independent voice pipeline adapted from Mark-LV's modular patterns.

Requires: numpy, sounddevice, faster-whisper, edge-tts, miniaudio, requests
Optional: inject your own transcriber, LLM, and TTS objects instead.
"""
from __future__ import annotations
import asyncio
import json
import re
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

import numpy as np

SAMPLE_RATE = 16000
_SENTENCE = re.compile(r"[.!?](?=\s|$)")


class WhisperTranscriber:
    def __init__(self, model="base", language=None):
        from faster_whisper import WhisperModel
        self.model = WhisperModel(model, device="auto", compute_type="default")
        self.language = language

    def transcribe(self, samples: np.ndarray) -> str:
        segments, _ = self.model.transcribe(
            samples.astype(np.float32), language=self.language,
            beam_size=1, condition_on_previous_text=False,
            vad_filter=True,
        )
        return " ".join(s.text.strip() for s in segments).strip()


def capture_utterance(
    sample_rate: int = SAMPLE_RATE,
    max_seconds: float = 20,
    silence_seconds: float = 0.75,
    start_threshold: float = 0.012,
    end_threshold: float = 0.009,
    block_ms: int = 30,
    device=None,
) -> np.ndarray:
    """Capture one spoken utterance with a simple energy gate.

    Not a neural VAD; tune thresholds for your microphone. Input is mono float32.
    """
    import queue
    import sounddevice as sd
    q = queue.Queue(maxsize=128)
    blocksize = int(sample_rate * block_ms / 1000)
    chunks = []
    started = False
    silent_blocks = 0
    max_blocks = int(max_seconds * 1000 / block_ms)
    silence_limit = int(silence_seconds * 1000 / block_ms)

    def callback(indata, frames, timing, status):
        try:
            q.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    with sd.InputStream(samplerate=sample_rate, channels=1, dtype="float32",
                        blocksize=blocksize, device=device, callback=callback):
        for _ in range(max_blocks):
            chunk = q.get(timeout=max_seconds + 1)
            level = float(np.sqrt(np.mean(chunk * chunk)))
            if not started:
                if level < start_threshold:
                    continue
                started = True
            chunks.append(chunk)
            silent_blocks = silent_blocks + 1 if level < end_threshold else 0
            if silent_blocks >= silence_limit:
                break
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)


class OpenAICompatibleLLM:
    """For OpenAI-compatible APIs, including LM Studio/vLLM/compatible gateways.
    base_url is the API root, e.g. http://localhost:1234/v1.
    """
    def __init__(self, model: str, base_url: str, api_key: str = "not-needed",
                 timeout: int = 120):
        self.model, self.base_url, self.api_key, self.timeout = (
            model, base_url.rstrip("/"), api_key, timeout
        )

    def stream(self, messages: list[dict]) -> Iterator[str]:
        import requests
        with requests.post(
            self.base_url + "/chat/completions",
            headers={"Authorization": "Bearer " + self.api_key},
            json={"model": self.model, "messages": messages, "stream": True},
            timeout=self.timeout, stream=True,
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line:
                    continue
                line = line.decode("utf-8") if isinstance(line, bytes) else line
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                event = json.loads(data)
                choices = event.get("choices") or []
                if choices:
                    delta = choices[0].get("delta") or {}
                    if delta.get("content"):
                        yield delta["content"]


class CallableLLM:
    """Adapt any text-generating LLM: fn(messages) -> str."""
    def __init__(self, fn: Callable[[list[dict]], str]):
        self.fn = fn

    def stream(self, messages: list[dict]) -> Iterator[str]:
        result = self.fn(messages)
        if result:
            yield str(result)


class EdgeSpeaker:
    def __init__(self, voice="en-US-GuyNeural"):
        self.voice = voice

    async def _synth(self, text: str) -> bytes:
        import edge_tts
        result = bytearray()
        async for part in edge_tts.Communicate(text, self.voice).stream():
            if part["type"] == "audio":
                result.extend(part["data"])
        return bytes(result)

    def speak(self, text: str, cancel: threading.Event | None = None) -> None:
        import miniaudio
        import sounddevice as sd
        if cancel is not None and cancel.is_set():
            return
        payload = asyncio.run(self._synth(text))
        if not payload or (cancel is not None and cancel.is_set()):
            return
        pcm = miniaudio.decode(payload, output_format=miniaudio.SampleFormat.FLOAT32,
                              nchannels=1)
        samples = np.asarray(pcm.samples, dtype=np.float32)
        sd.play(samples, pcm.sample_rate)
        try:
            while sd.get_stream().active:
                if cancel is not None and cancel.wait(0.05):
                    sd.stop()
                    return
                if cancel is None:
                    sd.wait()
                    break
        finally:
            sd.stop()

    def stop(self):
        import sounddevice as sd
        sd.stop()


def sentences(chunks: Iterator[str]) -> Iterator[str]:
    """Buffer streamed tokens into speakable sentences; flush final fragment."""
    buf = ""
    for chunk in chunks:
        buf += chunk
        while True:
            match = _SENTENCE.search(buf)
            if not match:
                break
            end = match.end()
            piece, buf = buf[:end].strip(), buf[end:].lstrip()
            if piece:
                yield piece
    if buf.strip():
        yield buf.strip()


@dataclass
class VoiceAssistant:
    llm: object
    stt: object = field(default_factory=WhisperTranscriber)
    tts: object = field(default_factory=EdgeSpeaker)
    system_prompt: str = "You are a concise, helpful voice assistant."
    history: list[dict] = field(default_factory=list)
    on_event: Callable[[str, str], None] | None = None
    _cancel: threading.Event = field(default_factory=threading.Event, init=False)

    def interrupt(self):
        self._cancel.set()
        self.tts.stop()

    def reset(self):
        self.interrupt()
        self.history.clear()

    def respond(self, user_text: str, speak: bool = True) -> str:
        """Process text through arbitrary LLM; optionally speak each sentence."""
        self._cancel.clear()
        self.history.append({"role": "user", "content": user_text})
        if self.on_event:
            self.on_event("user", user_text)
        messages = [{"role": "system", "content": self.system_prompt}, *self.history]
        utterances = []
        for sentence in sentences(self.llm.stream(messages)):
            if self._cancel.is_set():
                break
            utterances.append(sentence)
            if self.on_event:
                self.on_event("assistant_chunk", sentence)
            if speak:
                self.tts.speak(sentence, self._cancel)
        reply = " ".join(utterances)
        if not self._cancel.is_set() and reply:
            self.history.append({"role": "assistant", "content": reply})
            if self.on_event:
                self.on_event("assistant", reply)
        return reply

    def listen_once(self) -> str:
        audio = capture_utterance()
        if not len(audio):
            return ""
        transcript = self.stt.transcribe(audio)
        if transcript:
            self.respond(transcript)
        return transcript

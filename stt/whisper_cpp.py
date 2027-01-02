"""Classic local voice input. Adapted from FatihMakes/MARK LVIII (CC BY-NC 4.0),
providers/engine_pipeline.py and providers/stt_whisper.py, revision 87ae1c6c50.
Synchronous streaming gate with bounded pre-roll and no temporary microphone files.
"""
from collections import deque
import os

RATE = 16000
FRAME_MS = 20
BLOCK = RATE * FRAME_MS // 1000


class Turn:
    def __init__(self, max_seconds=15):
        self.limit = max(1, int(max_seconds * 1000 / FRAME_MS))
        self.frames = deque(maxlen=300 // FRAME_MS)
        self.noise = .006
        self.speech = self.quiet = 0
        self.active = False
        self.samples = []

    def feed(self, block):
        import numpy as np
        level = float(np.sqrt(np.mean(block * block)))
        if not self.active:
            self.noise = min(level, self.noise + (level - self.noise) * .002)
        voiced = level >= max(.006, self.noise * 3.5)
        if not self.active:
            self.frames.append(block)
            self.speech = self.speech + FRAME_MS if voiced else 0
            if self.speech < 240:
                return False
            self.active = True
            self.samples.extend(self.frames)
            self.frames.clear()
        else:
            self.samples.append(block)
        self.quiet = 0 if voiced else self.quiet + FRAME_MS
        return self.quiet >= 700 or len(self.samples) >= self.limit


class WhisperSTT:
    def __init__(self, lang="auto", model_size=None):
        self.lang = lang
        self.name = model_size or os.getenv("JARVIS_WHISPER", "base")
        self.model = None

    def load(self, *, download=False):
        if self.model is None:
            from faster_whisper import WhisperModel
            device = os.getenv("JARVIS_STT_DEVICE", "cpu")
            self.model = WhisperModel(
                self.name, device=device, compute_type="float16" if device == "cuda" else "int8",
                cpu_threads=min(4, os.cpu_count() or 1), local_files_only=not download,
            )
        return self.model

    def transcribe_file(self, wav_path):
        # faster-whisper accepts a path or an in-memory mono float32 array.
        parts, _ = self.load().transcribe(
            wav_path, language=None if self.lang == "auto" else self.lang.split("-")[0],
            initial_prompt="Jarvis, Sakha, Calculator, Brave, Chrome, WhatsApp, Notepad.",
            beam_size=int(os.getenv("JARVIS_BEAM", "1")), condition_on_previous_text=False, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 350},
        )
        return " ".join(p.text.strip() for p in parts).strip()

    def listen_and_transcribe(self, duration=15):
        import numpy as np
        import sounddevice as sd
        from config import AUDIO_INPUT_DEVICE
        gate = Turn(duration)
        with sd.InputStream(device=AUDIO_INPUT_DEVICE, channels=1, samplerate=RATE,
                            dtype="float32", blocksize=BLOCK) as stream:
            while True:
                samples, overflow = stream.read(BLOCK)
                if overflow:
                    gate = Turn(duration)
                    continue
                if gate.feed(samples[:, 0].copy()):
                    break
        return self.transcribe_file(np.concatenate(gate.samples))

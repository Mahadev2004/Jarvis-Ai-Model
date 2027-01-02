"""Local input selection. Model downloads are restricted to explicit setup."""
import os
import sys
from .whisper_cpp import WhisperSTT
from .tinyasr_local import TinyASR, prepare


class OfflineSpeech(WhisperSTT):
    def __init__(self, lang=None, model_size=None):
        super().__init__(lang or os.getenv('JARVIS_LANGUAGE','auto'), model_size)
        self.choice = os.getenv('JARVIS_STT','auto').lower()
        if self.choice not in ('auto','tinyasr','whisper'):
            raise ValueError('JARVIS_STT must be auto, tinyasr or whisper')
        self.tiny = None
        self.backup = False

    def load(self, *, download=False):
        if self.choice=='whisper' or self.backup:
            return super().load(download=download)
        if self.tiny is None:
            try:
                if download:
                    prepare()
                self.tiny = TinyASR(self.lang)
            except Exception as error:
                if self.choice=='tinyasr' or download:
                    raise
                self.use_backup(error)
                return self.model
        return self.tiny

    def use_backup(self, error):
        try:
            super().load(download=False)
        except Exception as exc:
            raise RuntimeError(f'TinyASR unavailable ({error}). No working cached Whisper ({exc}).') from exc
        self.backup = True
        self.tiny = None
        print(f'TinyASR unavailable ({error}). Using cached Whisper.',file=sys.stderr)

    def transcribe_file(self, samples):
        engine = self.load()
        if self.tiny is not None:
            try:
                return engine.transcribe(samples)
            except Exception as error:
                if self.choice=='tinyasr':
                    raise
                self.use_backup(error)
        return super().transcribe_file(samples)

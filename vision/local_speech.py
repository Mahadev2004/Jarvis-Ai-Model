"""Use the prepared TinyASR pack for the desktop's local STT provider only."""
import asyncio
import os
from pathlib import Path
import sys


def install():
    if os.getenv('JARVIS_STT','auto').lower()=='whisper':
        return
    root=str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.append(root)
    from stt.tinyasr_local import CACHE, RUNTIME
    if not (CACHE/'tinyasr.wasm').is_file() or not RUNTIME.is_dir():
        return
    from providers import stt_whisper
    patch_local(stt_whisper)


def patch_local(provider):
    from stt.offline import OfflineSpeech
    cls=provider.WhisperSTT
    if getattr(cls,'_jarvis_tiny',False):
        return
    original, warm, probe=cls.transcribe, cls.warmup, cls.probe

    def enabled(self, language=''):
        return self.backend=='local' and (language or self.language or 'auto') in ('auto','en','hi','hi-Deva')

    async def get(self):
        async with self._load_lock:
            lang=self.language or os.getenv('JARVIS_LANGUAGE','auto')
            current=getattr(self,'_offline',None)
            if current is None or current.lang!=lang:
                current=OfflineSpeech(lang,self.model_name)
                await asyncio.to_thread(current.load)
                self._offline=current
            return current

    async def transcribe(self,pcm,sample_rate=provider.audio.MIC_RATE,language='',log=None):
        if not enabled(self,language):
            return await original(self,pcm,sample_rate,language,log)
        if not pcm or provider.audio.duration_s(pcm,sample_rate)<.25:
            return ''
        if language:
            self.language=language
        local=await get(self)
        samples=provider.audio.to_float32(provider.audio.resample(pcm,sample_rate,16000))
        text=await asyncio.to_thread(local.transcribe_file,samples)
        self.detected_language=local.tiny.last.split('-')[0] if local.tiny and text else ''
        return text

    async def warmup(self,log=None):
        if not enabled(self):
            return await warm(self,log)
        local=await get(self)
        if log:
            log('SYS: Offline speech ready · '+('TinyASR' if local.tiny else 'Whisper'))

    def check(self):
        return (True,'TinyASR · local English and Hindi') if enabled(self) else probe(self)

    cls.transcribe,cls.warmup,cls.probe=transcribe,warmup,check
    cls._jarvis_tiny=True

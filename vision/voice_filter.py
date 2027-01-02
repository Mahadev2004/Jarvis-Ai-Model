"""Opt-in speaker gate for 16 kHz Live input. No stored recordings."""
import asyncio
import math
import time
import numpy as np
if __package__:
    from . import speaker
else:
    import speaker


class Sentence:
    def __init__(self):
        self.buf = bytearray()
        self.quiet = 0

    def feed(self, data):
        if not data or len(data)%2:
            self.buf.clear()
            return
        samples = np.frombuffer(data, dtype='<i2').astype('f')
        if np.mean(samples*samples) < 230**2:
            if not self.buf:
                return
            self.quiet += len(samples)
        else:
            self.quiet = 0
        self.buf.extend(data)
        if self.quiet >= 8000 or len(self.buf) >= 32000*8:
            return self.finish()

    def finish(self):
        raw = bytes(self.buf)
        self.buf.clear()
        self.quiet = 0
        return raw


def matches(raw):
    score = speaker.score(np.frombuffer(raw, dtype='<i2').astype('f') / 32768)
    ok=score is not None and math.isfinite(score) and score >= speaker.threshold()
    speaker.last_result=("Verified" if ok else "Rejected",time.monotonic())
    return ok


def install(main,required=lambda:True):
    class VerifiedLive(main.JarvisLive):
        async def _receive_audio(self):
            queue=self.audio_in_queue
            original=queue.put_nowait
            effect=Resonance()
            def enqueue(data):
                original(effect.apply(data) if speaker.metallic and isinstance(data,(bytes,bytearray)) else data)
            queue.put_nowait=enqueue
            try:await super()._receive_audio()
            finally:queue.put_nowait=original

        async def _send_realtime(self):
            sentence = Sentence()
            last_note = -100
            def permitted():
                return not (main.inputlock.held() or self.ui.muted or
                            (self._wake_enabled and not self._awake))
            while True:
                try:
                    msg = await asyncio.wait_for(self.out_queue.get(), timeout=.65)
                except asyncio.TimeoutError:
                    msg = None
                if not required():
                    sentence=Sentence()
                    if msg is not None and permitted():
                        await self.session.send_realtime_input(audio=main.types.Blob(
                            data=msg["data"],mime_type=msg.get("mime_type","audio/pcm")))
                    continue
                if not permitted():
                    sentence = Sentence()
                    continue
                if msg is None:
                    raw = sentence.finish()
                elif msg.get("mime_type","audio/pcm") in ("audio/pcm","audio/pcm;rate=16000"):
                    raw = sentence.feed(msg["data"])
                else:
                    sentence = Sentence()
                    continue
                if not raw:
                    continue
                try:
                    ok = await asyncio.to_thread(matches,raw)
                except Exception:
                    ok = False
                if not ok:
                    if time.monotonic()-last_note > 8:
                        self.ui.write_log("ERR: Voice not verified. Open F8 → Voice & identity.")
                        last_note = time.monotonic()
                    continue
                # A trailing pause lets server VAD end a turn after push-to-talk.
                if msg is None:
                    raw += bytes(19200)
                for offset in range(0,len(raw),4096):
                    if not permitted():
                        break
                    await self.session.send_realtime_input(audio=main.types.Blob(
                        data=raw[offset:offset+4096],mime_type='audio/pcm;rate=16000'))
    main.JarvisLive = VerifiedLive


class Resonance:
    """Short comb delays for an optional metallic Live output. Never touches mic PCM."""
    def __init__(self):
        self.tail=np.zeros(379,dtype=np.float32)

    def apply(self,data):
        if not data or len(data)%2:return data
        signal=np.frombuffer(data,dtype='<i2').astype('f')
        buf=np.concatenate((self.tail,signal))
        self.tail=buf[-379:].copy()
        mixed=.78*signal+.24*buf[242:-137]-.16*buf[:-379]
        return np.clip(mixed,-32768,32767).astype('<i2').tobytes()

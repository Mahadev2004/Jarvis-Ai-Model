"""Live barge-in. Keep the runtime's normal microphone, echo tail and wake processing."""
import asyncio
from collections import deque
import time
import types

if __package__:
    from . import speaker,voice_filter
else:
    import speaker,voice_filter


class Guard:
    def __init__(self,host,main,loop):
        self.host,self.main,self.loop=host,main,loop
        self.blocks=deque(maxlen=40)
        self.generation=0
        self.reset()

    def reset(self):
        self.generation+=1
        self.blocks.clear()
        self.hits=0
        self.pending=False
        self.last=0.

    def eligible(self):
        h=self.host
        return (speaker.barge and not self.main.inputlock.held() and not h.ui.muted and
                not h._phone_active and (not h._ptt_enabled or h._ptt_held) and
                (not h._wake_enabled or h._awake) and h._is_speaking and not h._interrupted)

    def observe(self,frame,status):
        if status or not self.eligible():
            self.reset()
            return
        now=time.monotonic()
        if now-self.last>.25:self.reset()
        self.last=now
        h=self.host
        detected=h._echo.is_user_speech(frame,self.main.SEND_SAMPLE_RATE,self.main._pcm_level(frame))
        self.blocks.append(frame.tobytes())
        if self.pending:return
        if not detected:
            if self.hits<max(3,h._echo.required_blocks):
                self.hits=0
                while len(self.blocks)>2:self.blocks.popleft()
                return
        else:self.hits+=1
        if self.hits<max(3,h._echo.required_blocks):return
        if speaker.required() and len(self.blocks)<18:return
        self.pending=True
        self.loop.call_soon_threadsafe(self.schedule,self.generation,b"".join(self.blocks))

    def schedule(self,generation,raw):
        if generation==self.generation:
            asyncio.create_task(self.check(generation,raw))

    async def check(self,generation,raw):
        if generation!=self.generation:return
        owner=speaker.required()
        try:
            if owner and not await asyncio.to_thread(voice_filter.matches,raw):return
            if (generation!=self.generation or not self.eligible() or time.monotonic()-self.last>.3
                    or owner!=speaker.required()):return
            h=self.host
            # Stop before queuing the buffered prefix; the normal sender verifies the complete turn too.
            prefix=b"".join(self.blocks)
            h.interrupt()
            if not h.out_queue.full():
                h.out_queue.put_nowait({"data":prefix,"mime_type":"audio/pcm"})
            h.ui.vision.offline_notice.emit("Interrupted · listening")
        except Exception:
            if generation==self.generation:h.ui.write_log("SYS: Interruption unavailable. Check microphone and Voice ID.")
        finally:
            if generation==self.generation:self.reset()


def install(main):
    parent=main.JarvisLive
    listen=parent._listen_audio
    class Responsive(parent):
        async def _listen_audio(self):
            guard=Guard(self,main,asyncio.get_running_loop())
            # Give only this coroutine its own sounddevice facade. Never patch global audio APIs.
            class Audio:
                def InputStream(_,**kwargs):
                    normal=kwargs.pop("callback")
                    def callback(data,frames,timing,status):
                        try:guard.observe(data,status)
                        except Exception:guard.reset()
                        normal(data,frames,timing,status)
                    return main.sd.InputStream(callback=callback,**kwargs)
            local=types.FunctionType(listen.__code__,dict(listen.__globals__,sd=Audio()),
                                     listen.__name__,listen.__defaults__,listen.__closure__)
            try:await local(self)
            finally:guard.reset()
    main.JarvisLive=Responsive

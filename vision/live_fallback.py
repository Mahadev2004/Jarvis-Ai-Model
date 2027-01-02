"""Keep a separate, local microphone turn loop only during Gemini outages."""
import asyncio
from contextlib import asynccontextmanager
import os
import queue
import re
import socket
import sys
import threading
import time

WAKE = re.compile(r'^(?:hey[ ,]+)?(?:jarvis|jervis|sakha|जार्विस|सखा)(?=$|[\s,.!?।:])',re.I)


def network_failure(exc):
    children = getattr(exc, 'exceptions', ())
    if children:
        return any(network_failure(e) for e in children)
    if isinstance(exc, (ConnectionError, TimeoutError, socket.gaierror)):
        return True
    if isinstance(exc, OSError) and getattr(exc,'winerror',None) in (10050,10051,10054,10060,10061,10065,11001):
        return True
    if type(exc).__name__ in ('ConnectionClosedError','ConnectError','ConnectTimeout','ReadTimeout'):
        return True
    return any(x in str(exc).lower() for x in (
        'getaddrinfo failed','network is unreachable','no close frame received',
        'connection reset by peer','temporary failure in name resolution',
        'connection timed out','cannot connect to host','all connection attempts failed'))


def command(text):
    text=text.strip()
    match=WAKE.match(text)
    if match:
        return text[match.end():].strip(' ,.:;!?।')


def allowed(host, main):
    return (not main.inputlock.held() and not host.ui.muted and host.ui._win._ready
            and not host._phone_active and not host._is_speaking)


def decode(raw, recognizer, verify, awakened=False):
    import numpy as np
    if (verify() if callable(verify) else verify):
        if __package__:
            from .voice_filter import matches
        else:
            from voice_filter import matches
        if not matches(raw):
            return None
    text=recognizer.transcribe_file(np.frombuffer(raw,dtype='<i2').astype('f')/32768)
    cmd=command(text)
    return text.strip() if awakened and cmd is None and text.strip() else cmd


def respond(text, valid):
    from skills.router import simple_math, _launch_app
    normalized = text.lower()
    if normalized in ('','status','are you online','are you offline'):
        return 'Offline voice is active. Gemini is reconnecting.'
    if __package__:
        from .phone_shortcuts import PHRASES, launch
    else:
        from phone_shortcuts import PHRASES, launch
    if normalized in PHRASES and valid():
        return launch(PHRASES[normalized])
    answer = simple_math(normalized)
    if answer is not None:
        return answer
    app = re.fullmatch(r'(?:please )?(?:open|launch|start) (?:the )?(calculator|notepad|brave|chrome)(?: on my computer)?',normalized)
    if app:
        if not valid():
            return ''
        name=app.group(1)
        return 'Opening '+name if _launch_app(name) else 'Could not open '+name
    if normalized in ('what time is it','what is the time','time'):
        return time.strftime('%I:%M %p')
    # No remote models, shell, tool execution, or forwarding to the next session.
    if __package__:
        from . import personal
    else:
        import personal
    import httpx
    try:
        models=personal.ollama_models()
        choice=personal.select_model(models,personal.resources(),
            personal.preferences().get('model') or os.getenv('JARVIS_OLLAMA_MODEL'),False,text)
        if choice and valid():
            with httpx.Client(trust_env=False, timeout=30) as client:
                result=client.post(personal.BASE+'/api/chat',json={'model':choice,
                    'messages':[{'role':'system','content':'Answer briefly. You can only answer questions. Never claim to execute actions.'},
                                {'role':'user','content':text}],
                    'stream':False,'options':{'num_predict':128,'num_ctx':2048}})
                result.raise_for_status()
                return result.json()['message']['content'].strip()
    except (httpx.HTTPError,ValueError,KeyError,OSError):
        pass
    return 'Local chat unavailable. Try the time, arithmetic or opening Calculator.'


def speak(text, stop):
    if sys.platform!='win32' or stop.is_set():
        return
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        voice=win32com.client.Dispatch('SAPI.SpVoice')
        if stop.is_set():
            return
        voice.Speak(text[:600],17)  # asynchronous plain text
        while not voice.WaitUntilDone(50):
            if stop.is_set():
                voice.Speak('',19)
                break
    finally:
        pythoncom.CoUninitialize()


class Offline:
    def __init__(self,host,main,verify):
        self.host,self.main,self.verify=host,main,verify
        self.frames=queue.Queue(maxsize=30)
        self.stop=threading.Event()
        self.playback=None
        self.busy=False
        self.generation=0
        self.task=None
        self.awake_until=0

    def notice(self,text):
        self.host.ui.vision.offline_notice.emit(text)

    def valid(self):
        return not self.stop.is_set() and allowed(self.host,self.main)

    def capture(self, data, frames, timing, status):
        if self.busy:
            if self.playback and self.valid() and not status and self.host._wake_enabled and self.host._wake_detector and (not self.host._ptt_enabled or self.host._ptt_held):
                self.host._wake_detector.feed(data)
            return
        if status or not self.valid():
            self.awake_until=0
            if self.host._wake_detector:self.host._wake_detector.reset()
            self.generation+=1
            return
        held=not self.host._ptt_enabled or self.host._ptt_held
        if held and self.host._wake_enabled and self.host._wake_detector:
            self.host._wake_detector.feed(data)
        try:
            self.frames.put_nowait((self.generation,data.tobytes() if held else None))
        except queue.Full:
            self.generation+=1

    async def close(self):
        self.stop.set()
        if self.playback:self.playback.set()
        if self.host._wake_detector:self.host._wake_detector.reset()
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task,return_exceptions=True)

    async def run(self):
        try:
            await self.listen()
        except Exception as exc:
            self.notice('Offline voice unavailable · check Setup-TinyASR.cmd and microphone')
            self.host.ui.write_log('SYS: Offline voice unavailable · '+type(exc).__name__)

    async def listen(self):
        from stt.offline import OfflineSpeech
        if __package__:
            from .voice_filter import Sentence
        else:
            from voice_filter import Sentence
        speech=OfflineSpeech()
        await asyncio.to_thread(speech.load)
        if self.host._wake_enabled:
            await asyncio.to_thread(self.host._ensure_wake_detector)
        main=self.main
        device=main.audio_devices.resolve(main.get_input_device(),'input')
        def stream(dev):
            return main.sd.InputStream(device=dev,samplerate=16000,channels=1,
                dtype='int16',blocksize=640,callback=self.capture)
        try:
            mic=stream(device)
        except Exception:
            if device is None:raise
            mic=stream(None)
        with mic:
            self.notice('Offline voice · say Jarvis before each command')
            segment=Sentence()
            generation=self.generation
            while not self.stop.is_set():
                await asyncio.sleep(.02)
                while not self.frames.empty():
                    epoch,data=self.frames.get_nowait()
                    if epoch!=self.generation or not self.valid():
                        continue
                    if generation!=epoch:
                        generation,segment=epoch,Sentence()
                    raw=segment.feed(data) if data else segment.finish()
                    if not raw or len(raw)<8000:
                        continue
                    gated=self.host._wake_enabled and self.host._wake_detector and self.host._wake_detector.ready
                    awakened=time.monotonic()<self.awake_until
                    if gated and not awakened:continue
                    self.busy=True
                    try:
                        text=await asyncio.to_thread(decode,raw,speech,self.verify,awakened)
                        if text=='' and awakened:
                            self.notice('Offline · listening for a command')
                            self.awake_until=time.monotonic()+7
                            continue
                        self.awake_until=0
                        if text is None or not self.valid():continue
                        answer=await asyncio.to_thread(respond,text,self.valid)
                        if answer and self.valid():
                            self.notice('Offline · '+answer)
                            self.playback=threading.Event()
                            try:
                                await asyncio.to_thread(speak,answer,self.playback)
                                if not self.playback.is_set():await asyncio.sleep(.25)
                            finally:self.playback=None
                    except Exception as exc:
                        self.notice('Offline command failed · '+type(exc).__name__)
                    finally:
                        self.generation+=1
                        self.busy=False


def install(main,verify=False):
    if os.getenv('JARVIS_AUTO_OFFLINE','1')=='0':
        return

    class ResilientLive(main.JarvisLive):
        _local_voice=None

        def _on_wake_detected(self):
            if not self._wake_enabled or not allowed(self,main):return
            if self._local_voice is not None:
                if not self._local_voice.stop.is_set():
                    if self._local_voice.playback:self._local_voice.playback.set()
                    self._local_voice.awake_until=time.monotonic()+7
                    self._local_voice.notice('Offline · Hey Jarvis detected')
                return
            super()._on_wake_detected()

        async def _listen_audio(self):
            if self._wake_enabled and not (self._wake_detector and self._wake_detector.ready):
                self.ui.vision.offline_notice.emit('Wake detector missing · run Setup-Voice.cmd or turn off wake word')
                self._awake=False
            return await super()._listen_audio()

        async def _stop_local_voice(self):
            worker=self._local_voice
            if worker:
                await worker.close()
                self._local_voice=None
                if self._wake_enabled:self._awake=False

        @asynccontextmanager
        async def _open_session(self,live_model,config):
            gemini=self._engine_caps is None
            if not gemini:
                await self._stop_local_voice()
            try:
                async with super()._open_session(live_model,config) as session:
                    previous=self._local_voice
                    await self._stop_local_voice()
                    if previous:
                        self.ui.vision.offline_notice.emit('Gemini Live reconnected')
                    yield session
            except Exception as exc:
                if gemini and network_failure(exc) and not main._is_reconnect_signal(exc):
                    if self._local_voice is None or self._local_voice.task.done():
                        worker=self._local_voice=Offline(self,main,verify)
                        worker.task=asyncio.create_task(worker.run())
                else:
                    await self._stop_local_voice()
                raise

        async def run(self):
            try:
                return await super().run()
            finally:
                await self._stop_local_voice()

    main.JarvisLive=ResilientLive

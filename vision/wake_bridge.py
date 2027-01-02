"""Local Hey Jarvis detector. Keep package and ONNX models outside Live."""
from pathlib import Path
import os
import queue
import subprocess
import sys
import threading
import time

HOME=Path(os.getenv('LOCALAPPDATA') or Path.home())/'JarvisAbhay'/'wake'
LIB=HOME/('oww-0.6-'+sys.implementation.cache_tag)
FILES={'melspectrogram.onnx':1087958,'embedding_model.onnx':1326578,'hey_jarvis_v0.1.onnx':1271370}
BASE='https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/'


def directory():
    if LIB.is_dir() and str(LIB) not in sys.path:
        sys.path.append(str(LIB))
    import openwakeword
    return Path(openwakeword.__file__).parent/'resources'/'models'


def ready():
    try:
        folder=directory()
        return all((folder/n).stat().st_size==size for n,size in FILES.items())
    except (ImportError,OSError,ValueError):
        return False


def load():
    directory()
    from openwakeword.model import Model
    return Model(wakeword_models=['hey_jarvis'],inference_framework='onnx')


def prepare(logger=print,notify=None,repair=False):
    import urllib.request
    import tempfile
    try:
        if repair or not (LIB/'openwakeword').exists():
            (notify or logger)('Installing local wake detection…')
            subprocess.run([sys.executable,'-m','pip','install','--disable-pip-version-check',
                            '--upgrade','--target',str(LIB),'openwakeword==0.6.0'],check=True)
        folder=directory()
        folder.mkdir(exist_ok=True,parents=True)
        for name,size in FILES.items():
            path=folder/name
            if path.is_file() and path.stat().st_size==size:
                continue
            with urllib.request.urlopen(BASE+name,timeout=60) as response:
                data=response.read(size+1)
            if len(data)!=size:
                raise ValueError('Incomplete '+name)
            with tempfile.TemporaryDirectory(dir=folder) as td:
                temp=Path(td)/name
                temp.write_bytes(data)
                temp.replace(path)
        load()
        return True,'Hey Jarvis ONNX detector ready'
    except Exception as exc:
        return False,str(exc)


class Frames:
    def __init__(self,model):
        self.model=model
        self.pending=bytearray()

    def reset(self):
        self.pending.clear()
        self.model.reset()

    def feed(self,pcm):
        import numpy as np
        self.pending.extend(pcm)
        peak=0.
        while len(self.pending)>=2560:
            block=bytes(self.pending[:2560])
            del self.pending[:2560]
            scores=self.model.predict(np.frombuffer(block,dtype='<i2').copy())
            peak=max([peak]+[float(v) for k,v in scores.items() if 'jarvis' in k.lower()])
        return peak


class Detector:
    def __init__(self,on_detect,logger=print,notify=print):
        self.detect,self.log,self.notify=on_detect,logger,notify
        self.ready=False
        self.q=queue.Queue(32)
        self.epoch=0
        self.last=-100.

    def start(self):
        if self.ready:return True
        try:
            self.frames=Frames(load())
        except Exception as exc:
            self.log('Wake detector failed: '+str(exc))
            return False
        self.ready=True
        threading.Thread(target=self.loop,daemon=True,name='JarvisWake').start()
        return True

    def reset(self):
        self.epoch+=1

    def stop(self):
        self.ready=False
        self.reset()

    def feed(self,frame):
        if not self.ready:return
        try:self.q.put_nowait((self.epoch,frame.tobytes()))
        except queue.Full:self.reset()

    def loop(self):
        history=bytearray()
        epoch=self.epoch
        while self.ready:
            try:
                version,pcm=self.q.get(timeout=.25)
            except queue.Empty:
                continue
            try:
                if version!=self.epoch:continue
                if epoch!=version:
                    history.clear()
                    self.frames.reset()
                    epoch=version
                history.extend(pcm)
                del history[:-64000]
                peak=self.frames.feed(pcm)
                now=time.monotonic()
                if self.ready and version==self.epoch and peak>=.5 and now-self.last>=1.5:
                    self.last=now
                    if not owner_wake(bytes(history)):
                        self.notify("Wake voice rejected · speak clearly or check F8 → Voice & identity")
                        self.reset()
                        continue
                    if not self.ready or version!=self.epoch:continue
                    self.reset()
                    self.detect()
            except Exception as exc:
                self.ready=False
                self.log(str(exc))
                self.notify('Wake detection failed. Run Setup-Voice.cmd.')


def owner_wake(raw):
    if __package__:from . import voice_filter
    else:import voice_filter
    try:return not voice_filter.speaker.required() or voice_filter.matches(raw)
    except Exception:return False


def install(main):
    from core import wake_word
    wake_word.install_and_download=prepare
    wake_word.is_ready=ready
    main.WakeWordDetector=Detector
    main.wake_install=prepare
    main.wake_is_ready=ready


if __name__=='__main__':
    ok,message=prepare(repair="--repair" in sys.argv)
    print(message)
    sys.exit(0 if ok else 1)

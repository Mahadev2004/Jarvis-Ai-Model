"""Windows offline check with the real ONNX models and synthetic test WAVs."""
import sys
import wave
import time
from pathlib import Path
from unittest.mock import patch
import numpy as np
import wake_bridge as wake


def read(path):
    with wave.open(path) as wav:
        assert wav.getframerate()==16000 and wav.getnchannels()==1 and wav.getsampwidth()==2
        return bytes(48000)+wav.readframes(wav.getnframes())+bytes(32000)


def check(positive, negative):
    frames=wake.Frames(wake.load())
    for size in (1024,640):
        for label,pcm,expected in [('quiet',bytes(96000),False),('unrelated',negative,False),
                                   ('wake',positive,True),('after reset',positive,True)]:
            frames.reset()
            peak=max(frames.feed(pcm[i:i+size*2]) for i in range(0,len(pcm),size*2))
            print(size,label,round(peak,5),flush=True)
            assert (peak>=.5)==expected, (size,label,peak)



def threaded(positive,negative):
    hits=[]
    detector=wake.Detector(lambda:hits.append(time.monotonic()))
    assert detector.start()
    try:
        for size in (1024,640,1024):
            detector.reset()
            before=len(hits)
            for pcm in (negative,positive):
                for i in range(0,len(pcm),size*2):
                    detector.feed(np.frombuffer(pcm[i:i+size*2],dtype='<i2').reshape(-1,1))
                    time.sleep(size/32000)
                time.sleep(.25)
                assert detector.ready
                if pcm is negative:assert len(hits)==before
            assert len(hits)==before+1, (size,hits)
            print('Wake after stream change',size,'OK',flush=True)
    finally:
        detector.stop()


def microphone():
    import sounddevice as sd
    sys.path.insert(0,str(Path.cwd()))
    from memory.config_manager import get_input_device
    from core import audio_devices
    audio_devices.configure(16000,24000)
    dev=audio_devices.resolve(get_input_device(),'input')
    print('Input:',sd.query_devices(dev,'input')['name'],flush=True)
    if not wake.ready():
        print('Run Setup-Voice.cmd first.')
        return
    detector=wake.Frames(wake.load())
    print('Local check only. No actions or recordings. Say Hey Jarvis twice, with a pause.')
    hits=0
    last=-10
    peak=0
    level=0
    with sd.InputStream(device=dev,samplerate=16000,channels=1,dtype='int16',blocksize=1024) as stream:
        end=time.monotonic()+20
        while time.monotonic()<end:
            block,over=stream.read(1024)
            if over:
                detector.reset()
                continue
            level=max(level,float(np.abs(block.astype('f')).max()))
            score=detector.feed(block.tobytes())
            peak=max(peak,score)
            if score>=.5 and time.monotonic()-last>1.5:
                hits+=1
                last=time.monotonic()
                print(f'Detected Hey Jarvis ({hits}) score {score:.3f}',flush=True)
                detector.reset()
                if hits>=2:break
    print(f'Detections {hits}, peak score {peak:.3f}, input peak {level:.0f}/32768')
    if not hits:print('Check your selected input and microphone volume. Say Hey Jarvis clearly.')


if __name__=='__main__':
    if sys.argv[1:]==['--mic']:
        microphone()
    else:
        with patch('socket.socket.connect',side_effect=AssertionError('unexpected network')):
            positive,negative=read(sys.argv[1]),read(sys.argv[2])
            check(positive,negative)
            threaded(positive,negative)

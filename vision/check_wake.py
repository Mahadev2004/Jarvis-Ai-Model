"""Windows offline check with the real ONNX models and synthetic test WAVs."""
import sys
import wave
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


if __name__=='__main__':
    with patch('socket.socket.connect',side_effect=AssertionError('unexpected network')):
        check(read(sys.argv[1]),read(sys.argv[2]))

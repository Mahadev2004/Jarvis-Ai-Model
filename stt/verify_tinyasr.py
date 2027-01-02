"""Windows integration test, with synthetic speech and no microphone access."""
import wave
import sys
from unittest.mock import patch
import numpy as np
from .offline import OfflineSpeech

if __name__ == '__main__':
    with wave.open(sys.argv[1]) as f:
        assert (f.getframerate(),f.getnchannels(),f.getsampwidth())==(16000,1,2)
        audio=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype('f')/32768
    with patch('socket.socket.connect',side_effect=AssertionError('network during recognition')):
        speech=OfflineSpeech()
        engine=speech.load()
        engine.model('hi')
        for turn in range(2):
            text=speech.transcribe_file(audio)
            print(engine.last,text,flush=True)
            assert 'calculator' in text.lower(),text
        assert engine.transcribe(np.zeros(16000,dtype='f'))==''

import asyncio
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from stt.offline import OfflineSpeech
from stt.tinyasr_local import choose
from vision.local_speech import patch_local


class SpeechTests(unittest.TestCase):
    def test_language(self):
        self.assertEqual(choose({'en':.13,'hi':.77},'en'),'hi')
        self.assertEqual(choose({'en':.21,'hi':.25},'en'),'en')

    @patch.dict(os.environ,JARVIS_STT='auto')
    @patch('stt.offline.TinyASR')
    @patch('stt.whisper_cpp.WhisperSTT.load')
    def test_silence(self,backup,tiny):
        tiny.return_value.transcribe.return_value=''
        self.assertEqual(OfflineSpeech().transcribe_file([0]),'')
        backup.assert_not_called()

    @patch.dict(os.environ,JARVIS_STT='auto')
    @patch('stt.offline.TinyASR')
    def test_backup(self,tiny):
        tiny.return_value.transcribe.side_effect=RuntimeError('failed')
        cached=Mock()
        cached.transcribe.return_value=([SimpleNamespace(text='Hello')],None)
        factory=Mock(return_value=cached)
        with patch.dict('sys.modules',{'faster_whisper':SimpleNamespace(WhisperModel=factory)}):
            engine=OfflineSpeech()
            self.assertEqual(engine.transcribe_file([1]),'Hello')
            self.assertTrue(factory.call_args.kwargs['local_files_only'])
            self.assertTrue(engine.backup)

    @patch.dict(os.environ,JARVIS_STT='tinyasr')
    @patch('stt.offline.TinyASR',side_effect=FileNotFoundError)
    def test_strict(self,tiny):
        with self.assertRaises(FileNotFoundError):
            OfflineSpeech().load()

    @patch.dict(os.environ,JARVIS_STT='auto')
    @patch('stt.offline.TinyASR')
    def test_local_and_api(self,tiny):
        class Provider:
            language=''
            model_name='base'
            backend='local'
            _load_lock=asyncio.Lock()
            async def transcribe(self,*args):return 'API'
            async def warmup(self,*args):pass
            def probe(self):return True,'old'
        audio=SimpleNamespace(MIC_RATE=16000,duration_s=lambda *_:1,resample=lambda x,*_:x,to_float32=lambda x:x)
        patch_local(SimpleNamespace(WhisperSTT=Provider,audio=audio))
        tiny.return_value.last='hi'
        tiny.return_value.transcribe.return_value='नमस्ते'
        engine=Provider()
        self.assertEqual(asyncio.run(engine.transcribe(b'input')),'नमस्ते')
        self.assertEqual(engine.detected_language,'hi')
        engine.backend='api'
        self.assertEqual(asyncio.run(engine.transcribe(b'input')),'API')
        tiny.assert_called_once()

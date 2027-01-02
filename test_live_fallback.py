import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
import unittest
import numpy as np
from vision import live_fallback as live, wake_bridge as wake


class Base:
    _engine_caps=None
    _wake_detector=None
    _wake_enabled=False
    _phone_active=False
    _ptt_enabled=False
    _is_speaking=False
    _awake=True

    @asynccontextmanager
    async def _open_session(self,model,config):
        if isinstance(config,Exception):raise config
        yield model

    def _on_wake_detected(self):
        self._awake=True


class SessionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.main=NS(JarvisLive=Base,inputlock=NS(held=lambda:False),
                     _is_reconnect_signal=lambda exc:False)
        live.install(self.main)
        self.host=self.main.JarvisLive()
        self.host.ui=NS(muted=False,_win=NS(_ready=True),vision=NS(offline_notice=Mock()),write_log=Mock())

    async def disconnected(self,error):
        with self.assertRaises(type(error)):
            async with self.host._open_session('gemini',error):pass

    async def test_failure_in_call_repeated_retry_then_return(self):
        started=asyncio.Event()
        released=asyncio.Event()
        async def listen(worker):
            started.set()
            try:await asyncio.Future()
            finally:released.set()
        with patch.object(live.Offline,'listen',listen):
            with self.assertRaises(ExceptionGroup):
                async with self.host._open_session('gemini',None):
                    raise ExceptionGroup('disconnect',[ConnectionResetError()])
            await asyncio.wait_for(started.wait(),2)
            first=self.host._local_voice
            await self.disconnected(TimeoutError())
            self.assertIs(first,self.host._local_voice)
            self.host._wake_enabled=True
            self.host._on_wake_detected()
            self.assertGreater(first.awake_until,0)
            async with self.host._open_session('gemini',None):
                self.assertTrue(released.is_set())
                self.assertFalse(first.valid())
                self.assertIsNone(self.host._local_voice)
                self.assertFalse(self.host._awake)
                self.host._on_wake_detected()
                self.assertTrue(self.host._awake)

    async def test_no_switch_for_key_settings_or_local(self):
        await self.disconnected(ValueError('API key not valid'))
        self.assertIsNone(self.host._local_voice)
        self.main._is_reconnect_signal=lambda exc:True
        await self.disconnected(TimeoutError())
        self.assertIsNone(self.host._local_voice)
        self.host._engine_caps={}
        self.main._is_reconnect_signal=lambda exc:False
        await self.disconnected(ConnectionRefusedError())
        self.assertIsNone(self.host._local_voice)

    async def test_capture_gates(self):
        w=live.Offline(self.host,self.main,False)
        data=np.ones(640,dtype='int16')
        for obj,attr in [(self.host.ui,'muted'),(self.host,'_phone_active'),(self.host,'_is_speaking')]:
            setattr(obj,attr,True)
            w.capture(data,None,None,None)
            setattr(obj,attr,False)
        self.main.inputlock.held=lambda:True
        w.capture(data,None,None,None)
        self.assertTrue(w.frames.empty())
        self.main.inputlock.held=lambda:False
        self.host._ptt_enabled=True
        self.host._ptt_held=False
        w.capture(data,None,None,None)
        self.assertIsNone(w.frames.get_nowait()[1])
        await w.close()
        self.assertFalse(w.valid())

    async def test_single_command_and_no_stale_dispatch(self):
        callbacks=[]
        mic=Mock()
        mic.__enter__=Mock()
        mic.__exit__=Mock(return_value=False)
        def stream(**kwargs):
            callbacks.append(kwargs['callback'])
            return mic
        self.main.sd=NS(InputStream=stream)
        self.main.audio_devices=NS(resolve=lambda *a:None)
        self.main.get_input_device=lambda:None
        with patch('stt.offline.OfflineSpeech') as cls,patch.object(live,'speak'),patch.object(live,'respond',return_value='42') as respond:
            cls.return_value.transcribe_file.return_value='Jarvis, 18 plus 24'
            await self.disconnected(ConnectionError())
            for _ in range(100):
                if callbacks:break
                await asyncio.sleep(.01)
            for level in [1500]*10+[0]*14:
                callbacks[0](np.full(640,level,dtype='int16'),None,None,None)
            for _ in range(100):
                if respond.called:break
                await asyncio.sleep(.01)
            async with self.host._open_session('gemini',None):
                mic.__exit__.assert_called_once()
                respond.assert_called_once()
                self.assertEqual(respond.call_args.args[0],'18 plus 24')
                self.assertFalse(respond.call_args.args[1]())


class WakeTests(unittest.TestCase):
    def test_split_and_reset(self):
        model=Mock()
        model.predict.return_value={'hey_jarvis':.8,'other':1}
        frames=wake.Frames(model)
        self.assertEqual(frames.feed(bytes(2048)),0)
        self.assertEqual(frames.feed(bytes(512)),.8)
        self.assertEqual(model.predict.call_args.args[0].shape,(1280,))
        frames.feed(bytes(2048))
        frames.reset()
        self.assertEqual(frames.feed(bytes(512)),0)
        model.reset.assert_called_once()

    def test_local_wake_and_identity(self):
        speech=Mock()
        speech.transcribe_file.return_value='Open calculator'
        self.assertIsNone(live.decode(bytes(8000),speech,False))
        self.assertEqual(live.decode(bytes(8000),speech,False,True),'Open calculator')
        with patch('vision.voice_filter.matches',return_value=False):
            self.assertIsNone(live.decode(bytes(8000),speech,True,True))
        self.assertEqual(live.command('Hey Jarvis, 18 plus 24.'),'18 plus 24')
        self.assertEqual(live.respond('18 plus 24',lambda:True),'42')
        self.assertIsNone(live.command('you know Jarvis open calculator'))
        self.assertIsNone(live.command('Jarvisian'))

    def test_detached_result(self):
        with patch('skills.router._launch_app') as launch:
            self.assertEqual(live.respond('open calculator',lambda:False),'')
            launch.assert_not_called()

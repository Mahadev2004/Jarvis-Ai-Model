import asyncio
import os
import unittest
from unittest.mock import Mock,patch
from pathlib import Path
from types import SimpleNamespace as NS
import numpy as np
from vision import wake_bridge,interruption,speaker,voice_filter,ultron_tools as extra,personal


class Interruption(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.host=NS(_is_speaking=True,_interrupted=False,_phone_active=False,_ptt_enabled=False,
            _wake_enabled=False,ui=Mock(),interrupt=Mock(),out_queue=asyncio.Queue(),
            _echo=NS(required_blocks=5,is_user_speech=Mock(return_value=True)))
        self.host.ui.muted=False
        self.main=NS(inputlock=NS(held=lambda:False),SEND_SAMPLE_RATE=16000,_pcm_level=lambda f:1)
        self.frame=np.ones(1024,dtype="int16")

    async def feed(self,count,reset=False):
        guard=interruption.Guard(self.host,self.main,asyncio.get_running_loop())
        with patch.object(speaker,"barge",True):
            for _ in range(count):guard.observe(self.frame,None)
            if reset:guard.reset()
            for _ in range(40):
                if not guard.pending:break
                await asyncio.sleep(.005)

    @patch.object(speaker,"required",return_value=False)
    async def test_prefix_and_echo(self,_):
        self.host._echo.is_user_speech.return_value=False
        await self.feed(30)
        self.host._echo.is_user_speech.return_value=True
        await self.feed(4)
        await self.feed(6,True)
        self.host.interrupt.assert_not_called()
        await self.feed(6)
        self.host.interrupt.assert_called_once()
        self.assertEqual(self.host.out_queue.get_nowait()["data"],self.frame.tobytes()*6)

    @patch.object(speaker,"required",return_value=True)
    async def test_owner(self,_):
        with patch.object(voice_filter,"matches",return_value=False):
            await self.feed(25)
            self.assertFalse(wake_bridge.owner_wake(b"unknown"))
        self.host.interrupt.assert_not_called()
        with patch.object(voice_filter,"matches",return_value=True):
            await self.feed(19)
            self.assertTrue(wake_bridge.owner_wake(b"owner"))
        self.host.interrupt.assert_called_once()

    @patch.object(speaker,"required",return_value=False)
    async def test_interlocks(self,_):
        self.host.ui.muted=True
        await self.feed(10)
        self.host.ui.muted=False
        self.host._ptt_enabled=True
        self.host._ptt_held=False
        await self.feed(10)
        self.host._ptt_enabled=False
        self.main.inputlock.held=lambda:True
        await self.feed(10)
        self.host.interrupt.assert_not_called()

    async def test_audio(self):
        raw=np.arange(4096,dtype="<i2").tobytes()
        audio=voice_filter.Resonance()
        self.assertEqual(audio.apply(raw[:40])+audio.apply(raw[40:]),voice_filter.Resonance().apply(raw))
        self.assertNotEqual(audio.apply(raw),raw)


class Integration(unittest.TestCase):
    def test_private_inbox(self):
        self.assertTrue(extra.ownership({"chat":{"id":1,"type":"private"},"from":{"id":1}},"1"))
        self.assertFalse(extra.ownership({"chat":{"id":1,"type":"private"},"from":{"id":2}},"1"))
        self.assertFalse(extra.ownership({"chat":{"id":1,"type":"group"},"from":{"id":1}},"1"))

    @patch.dict(os.environ,{"OMNIROUTE_MODELS":"combo","NVIDIA_API_KEY":""})
    def test_provider(self):
        with patch.object(personal,"resources",return_value={}):
            self.assertEqual(personal.route("hello","OmniRoute")[:2],("OmniRoute","combo"))
            with self.assertRaises(ValueError):personal.route("hello","NVIDIA")
        with patch.object(extra.httpx,"Client") as client:
            post=client.return_value.__enter__.return_value.post
            post.return_value.json.return_value={"choices":[{"message":{"content":"ok"}}]}
            self.assertEqual(extra.generate("OmniRoute","combo","hello"),"ok")
            self.assertEqual(post.call_args.args[0],"http://127.0.0.1:20128/v1/chat/completions")

    def test_drafts(self):
        self.assertIn("body=a%26b",extra.draft("Email","Test","a&b"))
        self.assertIn("action=TEMPLATE",extra.draft("Calendar","Team","notes"))

    def test_web(self):
        root=Path(__file__).parent
        css=(root/"vision/vision_web.css").read_text(encoding="utf8").strip()
        for page in ("index.html","online/mark-science-lab/web/atlas.css","online/features/_virtual_lab_assets/style.css","online/features/_spatial_engineer_assets/style.css","companion/assets/universe.html"):
            self.assertTrue(css in (root/page).read_text(encoding="utf8"),page)

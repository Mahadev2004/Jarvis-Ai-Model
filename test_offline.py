import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from main import LocalChat, command_from, IntentRouter
from stt.whisper_cpp import Turn, WhisperSTT, BLOCK
from brain.llm_offline import BrainLLM


def frame(level):
    return np.full(BLOCK, level, dtype=np.float32)


class VoiceTests(unittest.TestCase):
    def test_quiet_and_click_do_not_trigger(self):
        turn = Turn()
        for volume in [0]*300 + [.15]*4 + [0]*300:
            self.assertFalse(turn.feed(frame(volume)))
        self.assertFalse(turn.active)
        self.assertEqual(len(turn.frames), 15)
        self.assertFalse(turn.samples)

    def test_end_after_pause(self):
        turn = Turn()
        for level in [0]*20 + [.04]*20 + [0]*30 + [.05]*10 + [0]*34:
            self.assertFalse(turn.feed(frame(level)))
        self.assertTrue(turn.feed(frame(0)))
        self.assertEqual(len(turn.samples), 3+20+30+10+35)

    def test_continuous_audio_bounded(self):
        turn = Turn(1)
        for _ in range(49):
            self.assertFalse(turn.feed(frame(.07)))
        self.assertTrue(turn.feed(frame(.07)))

    def test_no_download_and_no_temp_file(self):
        model = Mock()
        model.transcribe.return_value = ([SimpleNamespace(text="Jarvis")], None)
        factory = Mock(return_value=model)
        source = Mock()
        source.__enter__ = Mock(return_value=source)
        source.__exit__ = Mock(return_value=False)
        source.read.side_effect = [(frame(v)[:,None],False) for v in [.06]*15+[0]*35]
        with patch.dict(sys.modules, {"faster_whisper":SimpleNamespace(WhisperModel=factory),
                                     "sounddevice":SimpleNamespace(InputStream=lambda **kw:source)}):
            stt = WhisperSTT()
            stt.load()
            self.assertEqual(stt.listen_and_transcribe(), "Jarvis")
        self.assertTrue(factory.call_args.kwargs["local_files_only"])
        factory.assert_called_once()
        self.assertIsInstance(model.transcribe.call_args.args[0],np.ndarray)

    def test_wake_boundaries(self):
        self.assertIsNone(command_from("Jarvisian"))
        self.assertEqual(command_from("Hey Sakha, open Brave"), "open Brave")
        self.assertEqual(command_from("Jarvis. Jarvis."), "")
        self.assertEqual(command_from("what is 3.14?", True), "what is 3.14?")

    def test_no_model_for_shortcut(self):
        chat = LocalChat()
        with patch("skills.router._launch_app",return_value=True) as launch:
            IntentRouter().handle(command_from("Jarvis open-calculator."), chat)
        launch.assert_called_once_with("calculator")
        self.assertIsNone(chat.model)

    def test_chat_receives_text(self):
        b = BrainLLM.__new__(BrainLLM)
        b.system_prompt = "JARVIS"
        b.llm = Mock()
        b.llm.create_chat_completion.return_value={"choices":[{"message":{"content":"42"}}]}
        self.assertEqual(b.chat("18 + 24"),"42")
        messages = b.llm.create_chat_completion.call_args.kwargs["messages"]
        self.assertEqual(messages[-1],{"role":"user","content":"18 + 24"})

    def test_model_reuse_and_release(self):
        with patch("brain.llm_offline.BrainLLM") as factory:
            chat = LocalChat()
            try:
                chat.chat("first")
                chat.chat("second")
                factory.assert_called_once()
            finally:
                chat.close()
            factory.return_value.llm.close.assert_called_once()
            self.assertIsNone(chat.model)

    def test_arithmetic_skips_model(self):
        chat = LocalChat()
        router = IntentRouter()
        self.assertEqual(router.handle("What is 18 plus 24?", chat), "42")
        self.assertEqual(router.handle("2.3 times 3", chat), "6.9")
        self.assertIn("undefined", router.handle("2 / 0", chat))
        self.assertIsNone(chat.model)

    def test_network_skills_opt_in(self):
        with patch.dict("os.environ", {"JARVIS_NETWORK_SKILLS":"0"}),patch("webbrowser.open") as op:
            IntentRouter().handle("open youtube", LocalChat())
            op.assert_not_called()

"""JARVIS Classic. Local command routing, optional GGUF chat and installed voices."""
import argparse
import os
import re
import threading
import time

from skills.router import IntentRouter
from stt.offline import OfflineSpeech
from tts.tts_pyttsx3 import SimpleTTS

WAKE = re.compile(r"\b(?:hey[ ,]+)?(?:jarvis|jervis|darvis|derrish|douglas|sakha|जार्विस|सखा)\b", re.I)
EXIT = {"quit", "exit", "band ho jao", "close yourself", "stop jarvis",
        "jarvis stop", "jarvis band ho jao", "jarvis exit", "jarvis quit"}


def command_from(text, typed=False):
    if typed:
        return text.strip()
    if not WAKE.search(text):
        return None
    if not WAKE.sub(" ", text).strip(" ,.:;!?।"):
        return ""
    return " ".join(WAKE.sub(" ", text, count=1).split()).strip(" ,.:;!?।")


class LocalChat:
    """Hold one model across follow-ups and release it when idle."""
    def __init__(self, idle=120):
        self.idle = idle
        self.lock = threading.Lock()
        self.model = self.timer = None

    def chat(self, text):
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            if self.model is None:
                from brain.llm_offline import BrainLLM
                self.model = BrainLLM()
            try:
                return self.model.chat(text)
            finally:
                # A cancelled timer can already be waiting for the lock.
                if self.idle > 0:
                    self.timer = threading.Timer(self.idle, self._expire)
                    self.timer.daemon = True
                    self.timer.start()
                else:
                    self._release()

    def _expire(self):
        with self.lock:
            if self.timer is threading.current_thread():
                self._release()

    def _release(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if self.model:
            model, self.model = self.model, None
            model.llm.close()

    def close(self):
        with self.lock:
            self._release()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", action="store_true", help="Keyboard and console only")
    parser.add_argument("--prepare", action="store_true", help="Prepare local speech models while connected")
    args = parser.parse_args()
    stt = OfflineSpeech()
    if args.prepare:
        stt.load(download=True)
        print("Offline speech ready:", "TinyASR" if stt.tiny else stt.name)
        return
    if not args.text:
        try:
            stt.load()
            print("Offline speech:", "TinyASR" if stt.tiny else "Whisper")
        except Exception as exc:
            raise SystemExit(f"Voice unavailable: {exc}\nRun python main.py --prepare while online or use --text.")
    chat = LocalChat(int(os.getenv("JARVIS_IDLE_SECONDS", "120")))
    from vision.desk_tools import startup,recover_classic
    startup()
    recover_classic()
    router = IntentRouter()
    speak = print if args.text else SimpleTTS().speak
    print("JARVIS Classic | Type a command or say 'Jarvis' followed by a command. Quit to exit.")
    try:
        while True:
            try:
                text = input("> ") if args.text else stt.listen_and_transcribe()
            except EOFError:
                break
            except Exception as exc:
                raise SystemExit(f"Voice input failed: {exc}\nTry python main.py --text.")
            if not text.strip():
                continue
            if not args.text:
                print("Heard:", text)
            cmd = command_from(text, args.text)
            if text.lower().strip(" ,.!?।") in EXIT or (cmd and cmd.lower() in EXIT):
                break
            if cmd is None:
                continue
            if not cmd:
                speak("Haan Abhay, bolo.")
                continue
            started = time.monotonic()
            try:
                from vision.lab_sites import destination, launch, control
                from vision.desk_tools import classic
                target = destination(cmd)
                reply = launch(target, connected=True) if target else (classic(cmd) or control(cmd) or router.handle(cmd, brain=chat))
            except Exception as exc:
                print("Command unavailable:", exc)
                continue
            print(f"Response time after transcription: {time.monotonic()-started:.2f}s")
            speak(reply)
            for message in router.jobs.pop_done_messages():
                speak(message)
    except KeyboardInterrupt:
        pass
    finally:
        chat.close()


if __name__ == "__main__":
    main()

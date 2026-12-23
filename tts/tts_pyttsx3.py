"""Use installed voices only. Missing speech support leaves console replies available."""
import sys
import subprocess


class SimpleTTS:
    def __init__(self):
        self.engine = None
        self.disabled = False

    def speak(self, text):
        print(f"JARVIS: {text}")
        if self.disabled or not text:
            return
        try:
            if sys.platform == "darwin":
                subprocess.run(["/usr/bin/say"], input=text, text=True, check=True)
                return
            if self.engine is None:
                import pyttsx3
                self.engine = pyttsx3.init()
                self.engine.setProperty("rate", 175)
            self.engine.say(text)
            self.engine.runAndWait()
        except Exception as exc:
            self.disabled = True
            print(f"Local speech output unavailable. Continuing in text mode: {exc}")

"""Windowed Windows entry point. Keep console children on one hidden console."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def launch():
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    env = dict(os.environ, JARVIS_LAUNCH_CHECK="1", JARVIS_WINDOWED="1", PYTHONUTF8="1")
    for key in ("PYTHONHOME", "PYTHONPATH"):
        env.pop(key, None)
    try:
        code = subprocess.call(
            [str(Path(sys.executable).with_name("python.exe")), "-X", "utf8", "jarvis.py"],
            cwd=ROOT, env=env, startupinfo=startup, creationflags=subprocess.CREATE_NEW_CONSOLE,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        code = 1
    if code and not os.getenv("JARVIS_UNATTENDED"):
        ctypes.windll.user32.MessageBoxW(None,
            "JARVIS could not start. Run Start-JARVIS.cmd from the installation folder for repair details.",
            "JARVIS", 0x10)
    return code


if __name__ == "__main__":
    sys.exit(launch())

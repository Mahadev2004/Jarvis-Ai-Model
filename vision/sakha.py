"""Lightweight speech rules adapted from JARVIS main.py and skills/router.py.

Avoid importing the offline model, FaceDB, or camera on the Live path.
"""
import re
from functools import wraps

if __package__:
    from .lab_sites import destination
else:
    from lab_sites import destination

WAKE = {"jarvis", "sakha", "jervis", "darvis", "derrish", "douglas"}
ALIASES = {"brave browser": "brave", "google chrome": "chrome",
           "you tube": "youtube", "yt": "youtube", "brave browse": "brave",
           "brave draws": "brave"}


def view_command(text):
    words = re.findall(r"[a-z0-9]+", text.lower())
    while words and words[0] in WAKE | {"hey"}:
        words.pop(0)
    cmd = " ".join(words)
    if cmd in ("maximize", "maximise", "maximize jarvis", "maximise jarvis", "show jarvis",
               "open jarvis", "open main window", "open the main window", "full screen", "fullscreen"):
        return "maximize"
    if cmd in ("widget mode", "switch to widget mode", "show widget", "minimize jarvis",
               "minimise jarvis", "go to background", "go to the background"):
        return "widget"
    if cmd in ("open projects", "open project workspace", "show my projects"):
        return "projects"
    if cmd in ("open settings","settings kholo"):return "settings"
    if cmd in ("open controls","open control panel"):return "controls"
    if cmd in ("upload file","upload a file","attach a file"):return "attach"
    if cmd in ("open text input","type a message","open chat"):return "write"
    target = destination(cmd)
    if target:
        return "site/" + target
    if cmd in ("open offline science lab", "open science lab", "open the science lab", "science lab kholo"):
        return "lab"
    if cmd in ("activate core","core mode","holographic core","show the core"):
        return "orb"
    if cmd in ("appear", "show your face", "chehra dikhao", "humanoid mode", "switch to humanoid"):
        return "face"
    if cmd in ("wave mode", "hide your face", "wave dikhao", "switch to wave", "show the wave"):
        return "wave"


def app_aliases(handler):
    @wraps(handler)
    def run(parameters=None, *args, **kwargs):
        name = (parameters or {}).get("app_name")
        if isinstance(name, str):
            key = " ".join(name.lower().split())
            if key in ALIASES:
                parameters = dict(parameters, app_name=ALIASES[key])
        return handler(parameters, *args, **kwargs)
    return run

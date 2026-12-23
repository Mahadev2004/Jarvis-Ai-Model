"""A small, explicit checkpoint between voice sessions."""
from pathlib import Path
import os
import tempfile
import threading
from core.outcome import done, failed, untrusted

TOOL = {
    "name": "jarvis_resume",
    "description": "Save the current task and next step when asked to remember progress, or recall it after sleep. Never save secrets. Only recall on request.",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "enum": ["save", "recall"]},
        "note": {"type": "STRING", "description": "Short summary and next step, max 800 characters."}
    }, "required": ["action"]}
}
FILE = Path(__file__).resolve().parents[1] / "memory" / "jarvis_checkpoint.txt"
LOCK = threading.Lock()


def run(parameters):
    with LOCK:
        try:
            if parameters.get("action") == "recall":
                if not FILE.exists():
                    return "No task checkpoint yet."
                return untrusted("task checkpoint", FILE.read_text(encoding="utf8")[:800])
            note = parameters.get("note")
            if parameters.get("action") != "save" or not isinstance(note, str) or not 0 < len(note.strip()) <= 800:
                return failed("jarvis_resume", "Provide a short task summary and next step.")
            FILE.parent.mkdir(exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=FILE.parent, mode="w", encoding="utf8", delete=False) as f:
                f.write(note.strip())
            os.replace(f.name, FILE)
            return done("jarvis_resume", saved=True)
        except OSError:
            return failed("jarvis_resume", "Local checkpoint unavailable.")


TOOL["handler"] = run

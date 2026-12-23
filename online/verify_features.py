"""Verify built-in action discovery without opening a microphone."""
from pathlib import Path
from core.action_loader import discover_actions

base = Path(__file__).resolve().parent
expected = set((base / "features.txt").read_text().split())
registry = discover_actions(base / "actions")
missing = sorted(expected - registry.names())
if missing:
    raise SystemExit("Missing JARVIS actions: " + ", ".join(missing))
print(f"JARVIS: {len(expected)} built-in actions passed discovery.")

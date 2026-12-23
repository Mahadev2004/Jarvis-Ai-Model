"""Adapter for the local Science Lab 0.3 dashboard."""
from pathlib import Path
import json
import sys

from core.outcome import untrusted

LAB = Path(__file__).resolve().parents[1] / "mark-science-lab"
sys.path.insert(0, str(LAB))
try:
    from mark_science_gemini import SCIENCE_FUNCTION_NAMES, dispatch_science_function
finally:
    sys.path.remove(str(LAB))

TOOL = {
    "name": "jarvis_lab",
    "description": "Control the local Science Lab dashboard. Call lab_status before changing parameters. Only save when asked.",
    "tier": "extra",
    "parameters": {"type": "OBJECT", "properties": {
        "tool": {"type": "STRING", "enum": sorted(SCIENCE_FUNCTION_NAMES)},
        "module": {"type": "STRING", "enum": ["physics","astronomy","quantum","dna"]},
        "parameter": {"type": "STRING"}, "value": {"type": "NUMBER"},
        "sequence": {"type": "STRING"}, "action": {"type": "STRING"},
        "gate": {"type": "STRING"}, "limit": {"type": "INTEGER"}, "run_id": {"type": "INTEGER"}
    }, "required": ["tool"]}
}


def run(parameters):
    args = dict(parameters)
    tool = args.pop("tool", "")
    return untrusted("Science Lab", json.dumps(dispatch_science_function(tool, args)))


TOOL["handler"] = run

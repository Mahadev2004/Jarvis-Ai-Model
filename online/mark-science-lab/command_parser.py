"""Deterministic, safe MARK command adapter. No shell or code execution."""
import re

MODULE_WORDS = {
    "physics": ("physics", "pendulum", "mechanics"),
    "dna": ("dna", "genetics", "molecular", "helix", "biology"),
    "astronomy": ("astronomy", "space", "orbits", "orbital", "planets", "solar"),
    "quantum": ("quantum", "qubit", "bloch"),
}

PARAMETER_ALIASES = {
    "physics": {
        "gravity": "gravity", "g": "gravity",
        "first length": "length1", "length one": "length1", "length 1": "length1",
        "second length": "length2", "length two": "length2", "length 2": "length2",
        "first angle": "angle1", "angle one": "angle1", "angle 1": "angle1",
        "second angle": "angle2", "angle two": "angle2", "angle 2": "angle2",
        "mass one": "mass1", "mass 1": "mass1", "first mass": "mass1",
        "mass two": "mass2", "mass 2": "mass2", "second mass": "mass2",
    },
    "dna": {
        "pitch": "pitch", "twist": "pitch", "base pairs per turn": "pitch",
        "rise": "rise", "rotation speed": "spin", "spin": "spin",
    },
    "astronomy": {
        "star mass": "starMass", "sun mass": "starMass", "solar mass": "starMass",
        "eccentricity": "eccentricity", "speed": "daysPerSecond", "days per second": "daysPerSecond",
    },
    "quantum": {"shots": "shots", "sample size": "shots"},
}


def parse_command(command, current_module="physics"):
    """Return intent as data. Client chooses whether to apply it."""
    if not isinstance(command, str) or not command.strip():
        return {"action": "error", "message": "Enter a command to continue."}
    if len(command) > 2000:
        return {"action": "error", "message": "Command exceeds the 2,000 character limit."}
    utterance = re.sub(r"\s+", " ", command.strip().lower())
    current_module = current_module if current_module in MODULE_WORDS else "physics"

    if utterance in {"help", "?", "commands", "what can you do"}:
        return {
            "action": "help",
            "message": 'Try "open astronomy", "set gravity to 8.5", "pause", '
                       '"apply H", or "save experiment". This is a rule-based adapter, '
                       'not a connected AI agent.',
        }

    # Require intent to switch rather than matching a field casually mentioned.
    if re.search(r"\b(open|switch to|go to|select|show|launch|enter)\b", utterance):
        for module, synonyms in MODULE_WORDS.items():
            if any(re.search(r"\b" + re.escape(term) + r"\b", utterance) for term in synonyms):
                return {"action": "select_module", "module": module,
                        "message": f"Opening {module.title()} Lab."}

    if re.search(r"\b(save|record)\b", utterance):
        return {"action": "save", "message": "Saving the current experiment."}
    if re.search(r"\b(reset|restart|start over|clear experiment)\b", utterance):
        return {"action": "reset", "message": "Resetting the active simulation."}
    if re.search(r"\b(pause|stop|freeze)\b", utterance):
        return {"action": "pause", "message": "Simulation paused."}
    if re.search(r"\b(play|resume|run|start)\b", utterance):
        return {"action": "play", "message": "Simulation running."}

    match = re.search(r"\b(?:set|change|adjust|make)\s+(.+?)\s+(?:to|=|at)\s*(-?\d+(?:\.\d+)?)\b", utterance)
    if match:
        label = match.group(1).strip().removeprefix("the ")
        value = float(match.group(2))
        field = PARAMETER_ALIASES[current_module].get(label)
        if field is None:
            return {"action": "unrecognized", "message": f"'{label}' is not a supported parameter in {current_module.title()} Lab."}
        return {"action": "set_parameter", "module": current_module, "parameter": field, "value": value,
                "message": f"Setting {label} to {value:g}."}

    if current_module == "quantum":
        match = re.search(r"\b(?:apply|use|run)\s+(?:the\s+)?(hadamard|pauli[ -]?x|pauli[ -]?y|pauli[ -]?z|phase|t[ -]?gate|s[ -]?gate|h|x|y|z|s|t)\b", utterance)
        if match:
            alias = match.group(1)
            gate = {"hadamard": "H", "pauli-x": "X", "pauli x": "X", "pauli-y": "Y",
                    "pauli y": "Y", "pauli-z": "Z", "pauli z": "Z", "phase": "S",
                    "t-gate": "T", "t gate": "T", "s-gate": "S", "s gate": "S"}.get(alias, alias.upper())
            return {"action": "apply_gate", "module": "quantum", "gate": gate,
                    "message": f"Applying {gate} gate to the prepared qubit."}
        if re.search(r"\b(sample|measure|measurement)\b", utterance):
            return {"action": "measure", "message": "Sampling the current quantum state."}

    return {"action": "unrecognized", "message": "I didn't recognize that. Try 'help' for supported local commands."}

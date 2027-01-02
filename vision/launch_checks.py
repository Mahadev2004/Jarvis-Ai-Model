"""Windows desktop preflight. Keep native libraries and device handles in children."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LIVE = Path.cwd()
CLASSIC = ROOT / ".venv-classic/Scripts/python.exe"
SELF = [sys.executable, "-X", "utf8", str(Path(__file__).resolve())]


def execute(args, cwd=LIVE, timeout=30, quiet=False):
    try:
        return subprocess.run(args, cwd=cwd, timeout=timeout,
                              env=dict(os.environ, JARVIS_UNATTENDED="1", PIP_RETRIES="1",
                                       PIP_DISABLE_PIP_VERSION_CHECK="1"),
                              stdout=subprocess.DEVNULL if quiet else None,
                              stderr=subprocess.DEVNULL if quiet else None).returncode
    except (OSError, subprocess.TimeoutExpired) as exc:
        print("Startup check:", type(exc).__name__, flush=True)
        return 1


def tiny():
    sys.path.insert(0, str(ROOT))
    from stt.tinyasr_local import CACHE, MANIFEST, RUNTIME, checked
    if not all(checked(CACHE / Path(name).name, *meta)
               for name, meta in MANIFEST["files"].items()):
        return 1
    sys.path.append(str(RUNTIME))
    import wasmtime
    wasmtime.Store()
    return execute([str(CLASSIC), "-I", "-c",
                    "import numpy,sounddevice,pyttsx3,wasmtime; wasmtime.Store()"], quiet=True)


SPEECH = """
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$v = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
    $v.SetOutputToWaveFile("$pwd\\hey.wav", $fmt)
    $v.Speak('Hey Jarvis')
} finally { $v.Dispose() }
"""


def wake():
    import wake_bridge
    from check_wake import read
    if not wake_bridge.ready():
        return 1
    detector = wake_bridge.Frames(wake_bridge.load())
    if max(detector.feed(bytes(2560)) for _ in range(32)) >= .5:
        return 42
    detector.reset()
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    with tempfile.TemporaryDirectory() as folder:
        if execute([str(shell), "-NoProfile", "-NonInteractive", "-Command", SPEECH],
                   folder, 10, quiet=True):
            return 42
        pcm = read(str(Path(folder) / "hey.wav"))
        peak = max(detector.feed(pcm[i:i+2048]) for i in range(0, len(pcm), 2048))
        print("Startup Hey Jarvis score", round(peak, 4), flush=True)
        return 0 if peak >= .5 else 42


def mic():
    sys.path.insert(0, str(LIVE))
    import sounddevice as sd
    from memory.config_manager import get_input_device
    from core import audio_devices
    audio_devices.configure(16000, 24000)
    dev = audio_devices.resolve(get_input_device(), 'input')
    with sd.InputStream(device=dev, samplerate=16000, channels=1,
                        dtype='int16', blocksize=1024) as stream:
        data, overflow = stream.read(1024)
        return int(overflow or len(data) != 1024)


def ensure(name, probe, install, report=lambda *args: None):
    report(name, "Checking", "Testing local components…")
    code = probe()
    if code not in (0, 42):
        print("Startup preparing", name, flush=True)
        report(name, "Installing", "Preparing dependencies and models…")
        if install() == 0:
            report(name, "Checking", "Verifying the installation…")
            code = probe()
    print("Startup", name, {0: "OK", 42: "phrase test inconclusive"}.get(
        code, "unavailable, retry online at next launch"), flush=True)
    report(name, "Ready" if code == 0 else "Check",
           "Synthetic test inconclusive. Try saying Hey Jarvis while asleep." if code == 42 else "")
    return code


def run(notify=None):
    def report(key, state, detail=""):
        if notify:
            from health import CHECKS
            notify(key, state, detail or CHECKS[key][1 if state == "Ready" else 2])

    import air_camera as air
    print("Startup checking offline voice and gestures. The camera and microphone "
          "will open briefly for local checks.", flush=True)
    worker = [str(air.PYTHON), "-I", "-X", "utf8", str(HERE / "air_camera.py")]

    def hand_probe():
        if not (air.ENV / "ready").is_file():
            return 1
        return execute(worker + ["--test"], timeout=100)

    def repair_camera():
        return execute([sys.executable, "-I", "-X", "utf8", str(HERE / "air_camera.py"),
                        "--prepare", "--repair"], ROOT, 600)

    def check_voice():
        return ensure("Hey Jarvis", lambda: execute(SELF + ["wake"]),
                      lambda: execute([sys.executable, str(HERE / "wake_bridge.py"),
                                       "--repair"], ROOT, 600), report)

    def check_tiny():
        return ensure("TinyASR", lambda: execute(SELF + ["tiny"], quiet=True),
                      lambda: execute(["cmd.exe", "/d", "/c", "Setup-TinyASR.cmd"], ROOT, 900), report)

    def check_camera():
        return ensure("hand tracking", hand_probe, repair_camera, report)

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda f: f(), [check_voice, check_tiny, check_camera]))
        report("microphone", "Checking", "Opening the selected input…")
        microphone = pool.submit(execute, SELF + ["mic"], LIVE, 8, True)
        warnings = []
        if results[2] != 0:
            report("camera", "Skipped", "Repair hand tracking first, then relaunch.")
        else:
            report("camera", "Checking", "Looking for changing video frames…")
            try:
                import json
                config = json.loads((LIVE / "config/api_keys.json").read_text(encoding="utf8"))
                index = max(0, int(config.get("camera_index", 0)))
            except (OSError, ValueError, TypeError, AttributeError):
                index = 0
            if execute(worker + ["--probe", str(index)], LIVE, 12, True):
                report("camera", "Check")
                warnings.append("camera")
            else:
                report("camera", "Ready")
                print("Startup camera frames OK", flush=True)
        if microphone.result():
            report("microphone", "Check")
            warnings.append("microphone")
        else:
            report("microphone", "Ready")
            print("Startup microphone stream OK", flush=True)
    if warnings:
        print("Startup unavailable:", ", ".join(warnings),
              "- check Windows privacy settings, shutter and other apps.", flush=True)
    warnings.extend(label for label, code in zip(
        ("wake test", "TinyASR", "hand tracking"), results) if code)
    return not any(results), ", ".join(warnings)


if __name__ == "__main__":
    sys.exit({"wake": wake, "tiny": tiny, "mic": mic}[sys.argv[1]]())

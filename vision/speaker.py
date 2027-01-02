"""Adapted from codeWithNitish01/OpenUltron, Apache-2.0. See OPENULTRON-NOTICE.txt.
JARVIS changes: private profile, explicit setup, local inference and strict rejection.
"""
from __future__ import annotations

import logging
import os
from functools import lru_cache

import numpy as np

from pathlib import Path
import sys
import hashlib

log = logging.getLogger("ultron.voice_id")
DIR = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "JarvisAbhay" / "voiceid"
MODEL = DIR / "voxceleb_resnet34_LM.onnx"
PRINT = DIR / "owner.npy"
THRESHOLD = 0.30
MIN_SECONDS = 0.8
SR = 16000

@lru_cache(maxsize=1)
def _mel_bank() -> np.ndarray:
    """Kaldi's 80 triangular mel filters over 256 FFT bins (20 Hz to 8 kHz)."""

    def mel(f):
        return 1127.0 * np.log(1.0 + np.asarray(f) / 700.0)

    edges = np.linspace(mel(20.0), mel(SR / 2), 82)
    bins = mel(np.arange(256) * SR / 512)
    lo, mid, hi = edges[:-2, None], edges[1:-1, None], edges[2:, None]
    up = (bins - lo) / (mid - lo)
    down = (hi - bins) / (hi - mid)
    return np.maximum(0.0, np.minimum(up, down))  # (80, 256)


def fbank(audio: np.ndarray) -> np.ndarray:
    """(frames, 80) log-mel features, mean-normalized, like Kaldi/WeSpeaker."""
    x = audio.astype(np.float64) * 32768.0
    n = 1 + (len(x) - 400) // 160
    frames = x[np.arange(400)[None, :] + 160 * np.arange(n)[:, None]]
    frames -= frames.mean(axis=1, keepdims=True)
    frames[:, 1:] -= 0.97 * frames[:, :-1].copy()
    frames[:, 0] *= 0.03
    window = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(400) / 399)) ** 0.85
    power = np.abs(np.fft.rfft(frames * window, 512)) ** 2
    feats = np.log(np.maximum(power[:, :256] @ _mel_bank().T, 1.19e-7))
    return (feats - feats.mean(axis=0)).astype(np.float32)


URL = (
    "https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM"
    "/resolve/main/voxceleb_resnet34_LM.onnx"
)
SHA256 = "7bb2f06e9df17cdf1ef14ee8a15ab08ed28e8d0ef5054ee135741560df2ec068"


def ensure_model() -> bool:
    """Ensure the cached model matches its pinned checksum, downloading if needed."""
    import hashlib

    import httpx

    try:
        if MODEL.exists():
            if hashlib.sha256(MODEL.read_bytes()).hexdigest() == SHA256:
                return True
            log.warning(
                "Cached voice model didn't match its checksum; downloading again"
            )
            MODEL.unlink()

        DIR.mkdir(parents=True, exist_ok=True)
        tmp = MODEL.with_suffix(".part")
        r = httpx.get(URL, follow_redirects=True, timeout=120)
        r.raise_for_status()
        tmp.write_bytes(r.content)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != SHA256:
            tmp.unlink()
            log.warning("Voice model download didn't match its checksum")
            return False
        tmp.replace(MODEL)
        return True
    except Exception as exc:
        log.warning("Voice model download failed: %s", exc)
        return False


@lru_cache(maxsize=1)
def _session():
    if hashlib.sha256(MODEL.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Voice model verification failed. Enroll again.')
    runtime_path()
    import onnxruntime as ort

    return ort.InferenceSession(str(MODEL), providers=["CPUExecutionProvider"])


def embed(audio: np.ndarray) -> np.ndarray:
    """Unit-length 256-number voiceprint of one clip (16 kHz float audio)."""
    out = _session().run(None, {"feats": fbank(audio)[None]})[0][0]
    return out / np.linalg.norm(out)


def enroll(clips: list[np.ndarray]) -> None:
    """Save the owner's voiceprint: the average of a few clips of them talking."""
    mean = np.mean([embed(c) for c in clips], axis=0)
    DIR.mkdir(parents=True, exist_ok=True)
    if not np.isfinite(mean).all() or np.linalg.norm(mean) < .5:
        raise ValueError("Inconsistent samples. Please enroll again.")
    tmp = PRINT.with_name('enrolling.npy')
    np.save(tmp, mean / np.linalg.norm(mean))
    global _required
    _required=True
    tmp.replace(PRINT)
    _owner.cache_clear()


def forget() -> bool:
    """Delete the voiceprint (everyone is heard again). True if there was one."""
    global _required
    had = PRINT.exists()
    PRINT.unlink(missing_ok=True)
    _owner.cache_clear()
    _required=False
    return had


@lru_cache(maxsize=1)
def _owner() -> np.ndarray | None:
    return np.load(PRINT) if PRINT.exists() else None


def active() -> bool:
    return MODEL.exists() and _owner() is not None


def _speech_seconds(audio: np.ndarray) -> float:
    """Seconds of actual voice: a short "yes" in a 1.5 s clip is mostly silence, and
    judging the silence rejected the owner. ponytail: 20 ms frames above 15% of the
    loudest frame; a VAD model if this misjudges noisy rooms."""
    frames = audio[: len(audio) // 320 * 320].reshape(-1, 320)
    if not len(frames):
        return 0.0
    rms = np.sqrt((frames.astype(np.float64) ** 2).mean(axis=1))
    return float((rms > 0.15 * rms.max()).sum() * 0.02) if rms.max() > 0 else 0.0


def score(audio: np.ndarray) -> float | None:
    """Similarity to the owner (about -1..1), or None when it can't be judged."""
    if not active() or _speech_seconds(audio) < MIN_SECONDS:
        return None
    return float(embed(audio) @ _owner())



RUNTIME = DIR / ('ort-' + sys.implementation.cache_tag)


def runtime_path():
    if RUNTIME.is_dir() and str(RUNTIME) not in sys.path:
        sys.path.append(str(RUNTIME))


def setup():
    import importlib.util
    import subprocess
    if not ensure_model():
        raise RuntimeError('Could not download the verified WeSpeaker model.')
    runtime_path()
    if not importlib.util.find_spec('onnxruntime'):
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--only-binary=:all:',
                        '--target', str(RUNTIME), '--no-deps', 'onnxruntime==1.22.1',
                        'flatbuffers==25.2.10'], check=True, timeout=240)
        runtime_path()
        importlib.invalidate_caches()
    _session()


def record():
    """Use an independent input stream only with a muted Live session."""
    import sounddevice as sd
    clips = []
    with sd.InputStream(samplerate=SR, channels=1, dtype='float32') as stream:
        for _ in range(3):
            data, overflow = stream.read(5 * SR)
            clip = data[:, 0].copy()
            if overflow or _speech_seconds(clip) < MIN_SECONDS:
                raise ValueError('Please speak throughout each five-second sample and try again.')
            clips.append(clip)
    enroll(clips)
    return 'Profile saved locally. Voice ID is active. Unmute Live to continue.'


# Once enrolled, missing model/profile data must cause rejection until explicit removal.
_required = PRINT.exists()
last_result = ('',0.)
def required():
    return _required or os.getenv("JARVIS_VOICE_ID")=="1"


def threshold():
    try:
        value=float((DIR/'minimum.txt').read_text())
        if .25<=value<=.75:return value
    except (ValueError,OSError):pass
    return THRESHOLD


def set_threshold(value):
    if not .25<=value<=.75:raise ValueError('Choose a threshold from 0.25 to 0.75.')
    DIR.mkdir(parents=True,exist_ok=True)
    (DIR/'minimum.txt').write_text(str(value))


def sample():
    import sounddevice as sd
    with sd.InputStream(samplerate=SR,channels=1,dtype='float32') as stream:
        data,overflow=stream.read(4*SR)
        if overflow:raise ValueError('Microphone overflow. Try again.')
        value=score(data[:,0].copy())
    if value is None or not np.isfinite(value):raise ValueError('No usable match. Check enrollment and speak for four seconds.')
    return ('Matched' if value>=threshold() else 'Rejected')+f' · similarity {value:.3f} · minimum {threshold():.2f}'


def preference(key,default):
    try:return (DIR/key).read_text().strip()
    except OSError:return default


def save_option(key,value):
    global metallic,barge
    DIR.mkdir(parents=True,exist_ok=True)
    (DIR/key).write_text(value)
    if key=="barge":barge=value=="On"
    if key=="tone":metallic=value=="Metallic"
    if key=="language":os.environ["JARVIS_LANGUAGE"]=value


metallic=preference("tone","Natural")=="Metallic"
barge=preference("barge","On")=="On"

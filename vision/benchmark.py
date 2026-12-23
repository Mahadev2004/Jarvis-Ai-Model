"""Local renderer test for the installed Live environment. No microphone or key."""
import sys
import time
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path.cwd()))
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QImage, QPainter
from core.avatar import HoloAvatar
from visual import Wave, Face
import psutil


def measure(label, draw):
    samples = []
    process = psutil.Process()
    for i in range(65):
        start = time.perf_counter()
        draw(i)
        if i >= 5:
            samples.append((time.perf_counter() - start)*1000)
    print(f"{label} median {median(samples):.1f} ms, p95 {sorted(samples)[56]:.1f} ms, "
          f"test process RSS {process.memory_info().rss/1048576:.1f} MiB")


if __name__ == "__main__":
    app = QApplication([])
    surface = QImage(1280,720,QImage.Format.Format_RGB32)
    surface.fill(0xff000000)
    painter = QPainter(surface)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    try:
        wave = Wave()
        measure("Wave", lambda i: wave.paint(painter,1280,720,i/30,.25))
        del wave
        face = Face(HoloAvatar())
        measure("Face", lambda i: face.paint(painter,1280,720))
    finally:
        painter.end()
    print("Renderer only. Excludes voice, tools, network, display latency and offline models.")

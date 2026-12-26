"""Verify the real Live import, setup screen and each renderer without an API call."""
from pathlib import Path
import subprocess
import os
import sys


def launch():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import jarvis
    if os.name == "nt" and os.getenv("GITHUB_ACTIONS") == "true":
        from air_camera import PYTHON
        camera = Path(__file__).with_name("air_camera.py")
        subprocess.run([jarvis.PYTHON, "-I", "-X", "utf8", camera, "--prepare"], check=True, timeout=480)
        subprocess.run([PYTHON, "-I", "-X", "utf8", camera, "--test"], check=True, timeout=120)
        subprocess.run([sys.executable, "-m", "unittest", "test_air"], cwd=jarvis.ROOT, check=True)
    subprocess.run([jarvis.PYTHON, "-X", "utf8", __file__, "--inside"],
                   cwd=jarvis.LIVE, check=True, timeout=120)


def check():
    import runpy
    sys.path.insert(0, str(Path.cwd()))
    import main

    def exercise():
        ui = main.JarvisUI("face.png")
        stage = ui.vision
        win = ui._win
        ui._app.processEvents()
        if win._ready or not win._overlay or not win._overlay.isVisible():
            raise RuntimeError("Expected a clean profile with the first-run setup visible")
        if not stage.phone:
            raise RuntimeError("Phone integration did not initialise")
        win._overlay.hide()
        win._ready = True
        stage.enter()
        if sys.platform == "win32":
            assert not stage.air.isHidden() and stage.air.proc is None
            stage.air.active = stage.air.practice = True
            stage.air.perform("screenshot")
            assert stage.note == "Practice · screenshot"
            stage.air.stop()
        for mode in ["wave", "face", "orb", "wave"]:
            stage.choose(mode)
            ui._app.processEvents()
            if stage.grab().isNull() or stage.mode != mode:
                raise RuntimeError(f"Could not render {mode}")
        stage.toggle()
        assert stage.isHidden()
        stage.toggle()
        assert not stage.isHidden()
        print("First-run window, companion, wave, face, core and console OK", flush=True)
        win.hide()
    main.main = exercise
    runpy.run_path(str(Path(__file__).with_name("run.py")), run_name="__main__")


if __name__ == "__main__":
    if sys.argv[1:] == ["--inside"]:
        check()
    else:
        launch()

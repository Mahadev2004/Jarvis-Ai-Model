"""JARVIS desktop launcher. The online runtime lives outside the offline checkout."""
from pathlib import Path
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
PACK = ROOT / "online"
REV = "87ae1c6c50acbbee19020fe646b0f04512a70635"
HOME = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "JarvisAbhay" / REV[:10]
LIVE = HOME / "live"
ENV = HOME / "venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
URL = f"https://codeload.github.com/FatihMakes/Mark-LVIII/zip/{REV}"


def stage(source, target):
    """Assemble in a new folder. Never merge an existing user's Mark config."""
    if target.exists():
        raise FileExistsError(target)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(
        ".git", ".env", "__pycache__", "api_keys.json", "long_term.json", "*.pem"))
    for folder in ("features", "tools", "mark-science-lab"):
        shutil.copytree(PACK / folder, target / folder, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "*.sqlite3"))
    for filename in ("verify_features.py", "features.txt"):
        shutil.copy2(PACK / filename, target)
    actions = target / "actions"
    actions.mkdir(exist_ok=True)
    for name in (PACK / "features.txt").read_text().split():
        wrapper = actions / ("jarvis_builtin_" + name + ".py")
        wrapper.write_text(f"from features.{name} import TOOL\n", encoding="utf8")
    (target / "plugins").mkdir(exist_ok=True)
    entry = target / "main.py"
    body = entry.read_text(encoding="utf8")
    hook = "self.ui.get_plugin_settings = self._plugin_registry.settings_schemas"
    if body.count(hook) != 1:
        raise RuntimeError("Unexpected upstream settings interface")
    body = body.replace(
        hook,
        "from features import settings as builtins_settings\n"
        "        self.ui.get_plugin_settings = lambda: builtins_settings(self._plugin_registry.settings_schemas)"
    )
    entry.write_text(body, encoding="utf8")
    prompt = target / "core/prompt.txt"
    original = prompt.read_text(encoding="utf8") if prompt.exists() else ""
    prompt.write_text(original + "\n\n" + (PACK / "persona.txt").read_text(encoding="utf8"), encoding="utf8")

def install_dependencies(target):
    subprocess.run([PYTHON, "-X", "utf8", "setup.py"], cwd=target, check=True)


def setup():
    import urllib.request
    import venv

    if sys.version_info[:2] not in [(3,11),(3,12),(3,13)]:
        raise SystemExit("Use Python 3.11, 3.12 or 3.13.")
    HOME.mkdir(parents=True, exist_ok=True)
    if not PYTHON.exists():
        venv.EnvBuilder(with_pip=True).create(ENV)
    if LIVE.exists():
        print("Repairing dependencies without replacing your configuration.")
        install_dependencies(LIVE)
        verify()
        return
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        folder = Path(tmp)
        print("Fetching FatihMakes/Mark-LVIII at", REV, flush=True)
        with urllib.request.urlopen(URL, timeout=120) as response:
            with (folder / "source.zip").open("wb") as archive:
                shutil.copyfileobj(response, archive)
        with zipfile.ZipFile(folder / "source.zip") as archive:
            archive.extractall(folder)
        source = folder / ("Mark-LVIII-" + REV)
        target = folder / "assembled"
        stage(source, target)
        install_dependencies(target)
        verify(target)
        target.rename(LIVE)
    print("Setup complete. Start Gemini Live and enter your own free-tier key in the app.")


def verify(target=LIVE):
    subprocess.run([PYTHON, "-X", "utf8", "verify_features.py"], cwd=target, check=True)


def extensions():
    folder = LIVE / "plugins"
    print("Drop trusted Python extensions here and restart JARVIS:", folder)
    if os.name == "nt":
        os.startfile(folder)



def main():
    parser = argparse.ArgumentParser()
    modes = ["lite", "offline", "setup", "live", "check", "spatial", "lab", "extensions"]
    parser.add_argument("mode", nargs="?", choices=modes)
    mode = parser.parse_args().mode
    if not mode:
        print("JARVIS  /  Sakha\n1  Lite    2  Classic offline    3  Install Gemini Live\n4  Gemini Live    5  Check features    6  Install spatial assets    7  Science Lab    8  Extensions")
        selection = input("Choose 1–8 [1] ").strip() or "1"
        if selection not in list("12345678"):
            raise SystemExit("Choose a number from 1 to 7.")
        mode = modes[int(selection)-1]
    if mode == "setup":
        return setup()
    if mode in {"lite", "offline"}:
        return subprocess.call([sys.executable, "console_lite.py" if mode=="lite" else "main.py"], cwd=ROOT)
    if mode == "live" and (not LIVE.exists() or not PYTHON.exists()):
        setup()
    if not LIVE.exists() or not PYTHON.exists():
        raise SystemExit("First run python jarvis.py setup")
    if mode == "check":
        return verify()
    if mode == "extensions":
        return extensions()
    if mode == "spatial":
        from online.spatial_assets import install
        return install(LIVE)
    if mode == "lab":
        return subprocess.call([PYTHON, "server.py", "--open-browser"], cwd=LIVE/"mark-science-lab")
    print("Online mode sends voice and relevant tool context to Gemini. Use an unbilled project.", flush=True)
    return subprocess.call([PYTHON, "-X", "utf8", "main.py"], cwd=LIVE)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"JARVIS could not finish: {exc}. Check the messages above. For Live setup, retry option 3. Lite remains available.")

"""JARVIS desktop launcher. The online runtime lives outside the offline checkout."""
from pathlib import Path
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
import time
import urllib.request
from http.client import IncompleteRead
from vision import bootstrap_progress

ROOT = Path(__file__).resolve().parent
PACK = ROOT / "online"
REV = "87ae1c6c50acbbee19020fe646b0f04512a70635"
HOME = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "JarvisAbhay" / REV[:10]
LIVE = HOME / "live"
ENV = HOME / "venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
URL = f"https://codeload.github.com/FatihMakes/Mark-LVIII/zip/{REV}"


def stage(source, target, *, downloaded=False):
    """Assemble in a new folder. Never merge an existing user's Mark config."""
    if target.exists():
        raise FileExistsError(target)
    ignored = shutil.ignore_patterns(".git", ".env", "__pycache__", "api_keys.json", "long_term.json", "*.pem")
    if downloaded:
        # The archive is disposable. Reuse the extraction instead of copying it.
        for root, dirs, files in os.walk(source):
            for name in ignored(root, dirs + files):
                if name in dirs:
                    dirs.remove(name)
                    shutil.rmtree(Path(root) / name)
                else:
                    (Path(root) / name).unlink()
        source.rename(target)
    else:
        shutil.copytree(source, target, ignore=ignored)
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
    env = dict(os.environ, PIP_DISABLE_PIP_VERSION_CHECK="1")
    env.setdefault("PIP_DEFAULT_TIMEOUT", "60")
    # Resolve the built-in features and upstream packages together.
    args = [PYTHON, "-m", "pip", "install", "-r", "requirements.txt"]
    for name in ("communications", "documents", "presentations", "research"):
        args.extend(["-r", PACK / f"requirements-{name}.txt"])
    if os.name == "nt":
        # win10toast imports pkg_resources.
        args.append("setuptools<81")
    bootstrap_progress.step("Installing desktop dependencies…")
    subprocess.run(args, cwd=target, env=env, check=True)
    bootstrap_progress.step("Preparing browser tools…")
    env.setdefault("PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT", "90000")
    subprocess.run([PYTHON, "-X", "utf8", "setup.py"], cwd=target, env=env, check=True)
    bootstrap_progress.step("Checking installed components…")
    subprocess.run([PYTHON, "-m", "pip", "check"], cwd=target, env=env, check=True)
    if os.name == "nt":
        imports = ("import win32com.client, sounddevice, numpy, fastapi, pypdf, pptx, "
                   "keyring, sympy, google.genai, google_auth_oauthlib, PyQt6.QtWidgets")
        subprocess.run([PYTHON, "-X", "utf8", "-c", imports], cwd=target, env=env, check=True)


def download(folder):
    path = folder / "source.zip"
    for attempt in range(3):
        try:
            with urllib.request.urlopen(URL, timeout=120) as response, path.open("wb") as out:
                shutil.copyfileobj(response, out)
            with zipfile.ZipFile(path) as archive:
                archive.extractall(folder)
            return
        except (OSError, IncompleteRead, zipfile.BadZipFile) as exc:
            if attempt == 2 or getattr(exc, "code", None) in (401, 403, 404):
                raise
            print("Download interrupted. Retrying…", flush=True)
            time.sleep(2 ** attempt)


def usable(*modules):
    if not PYTHON.is_file():
        return False
    try:
        probe = "from importlib.util import find_spec; import sys; sys.exit(any(find_spec(m) is None for m in sys.argv[1:]))"
        return subprocess.run([PYTHON, "-c", probe, *modules], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=15).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def setup():
    import venv

    if sys.version_info[:2] not in [(3,11),(3,12),(3,13)] or sys.maxsize < 2**32:
        raise SystemExit("Use 64-bit Python 3.11, 3.12 or 3.13.")
    HOME.mkdir(parents=True, exist_ok=True)
    if not usable("pip"):
        # Keep the user's live/config, memory and extensions separate from the venv.
        if ENV.exists():
            ENV.rename(HOME / f"venv-backup-{time.time_ns()}")
        bootstrap_progress.step("Preparing a private Python environment…")
        venv.EnvBuilder(with_pip=True).create(ENV)
    if LIVE.exists():
        print("Repairing dependencies without replacing your configuration.")
        install_dependencies(LIVE)
        verify(LIVE)
        return
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        folder = Path(tmp)
        print("Fetching FatihMakes/Mark-LVIII at", REV, flush=True)
        bootstrap_progress.step("Downloading the desktop runtime…")
        download(folder)
        source = folder / ("Mark-LVIII-" + REV)
        target = folder / "assembled"
        stage(source, target, downloaded=True)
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
    from vision.lab_sites import SITES, launch
    parser = argparse.ArgumentParser()
    modes = ["lite", "offline", "setup", "live", "check", "spatial", "lab", "extensions"]
    parser.add_argument("mode", nargs="?", choices=modes + list(SITES) + ["menu", "console", "benchmark", "hands"], default="live")
    mode = parser.parse_args().mode
    if mode in SITES:
        print(launch(mode))
        return 0
    if mode == "menu":
        print("JARVIS  /  Sakha\n1  Lite    2  Classic offline    3  Install Gemini Live\n4  Gemini Live    5  Check features    6  Install spatial assets    7  Science Lab    8  Extensions")
        selection = input("Choose 1–8 [4] ").strip() or "4"
        if selection not in list("12345678"):
            raise SystemExit("Choose a number from 1 to 8.")
        mode = modes[int(selection)-1]
    if mode == "lab":
        env = os.environ.copy()
        assets = LIVE / "features/_virtual_lab_assets/vendor"
        if not (assets / "hand_landmarker.task").is_file():
            assets = HOME / "standalone-assets/features/_virtual_lab_assets/vendor"
        env["JARVIS_HAND_ASSETS"] = str(assets)
        env["JARVIS_LAB_DATA"] = str(LIVE / "mark-science-lab/data" if LIVE.exists() else HOME / "standalone-lab")
        return subprocess.call([sys.executable, "server.py", "--open-browser"], cwd=PACK/"mark-science-lab", env=env)
    if mode == "hands":
        from online.spatial_assets import install
        return install(LIVE if LIVE.exists() else HOME / "standalone-assets", hands_only=True)
    if mode == "spatial" and not LIVE.exists():
        from online.spatial_assets import install
        return install(HOME / "standalone-assets")
    if mode == "setup":
        return setup()
    if mode in {"lite", "offline"}:
        classic = ROOT / ".venv-classic" / ("Scripts/python.exe" if os.name=="nt" else "bin/python")
        interpreter = str(classic) if classic.is_file() and sys.prefix==sys.base_prefix else sys.executable
        return subprocess.call([interpreter, "console_lite.py" if mode=="lite" else "main.py"], cwd=ROOT)
    if mode in {"live", "console"} and (not LIVE.exists() or not usable(
            "PyQt6", "sounddevice", "numpy", "fastapi", "playwright", "pypdf", "sympy", "keyring")):
        if mode == "live" and os.name == "nt" and os.getenv("JARVIS_LAUNCH_CHECK") == "1":
            bootstrap_progress.install(setup)
        else:
            setup()
    if not LIVE.exists() or not PYTHON.exists():
        raise SystemExit("First run python jarvis.py setup")
    if mode == "benchmark":
        return subprocess.call([PYTHON, "-X", "utf8", str(ROOT / "vision" / "benchmark.py")], cwd=LIVE)
    if mode == "check":
        return verify()
    if mode == "extensions":
        return extensions()
    if mode == "spatial":
        from online.spatial_assets import install
        return install(LIVE)
    print("Online mode sends voice and relevant tool context to Gemini. Use an unbilled project.", flush=True)
    env = os.environ.copy()
    for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "OMP_NUM_THREADS"):
        env.setdefault(name, "1")
    entry = LIVE / "main.py" if mode == "console" else ROOT / "vision" / "run.py"
    return subprocess.call([PYTHON, "-X", "utf8", str(entry)], cwd=LIVE, env=env)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, IncompleteRead, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"JARVIS could not finish: {exc}. Check the messages above. For Live setup, retry python jarvis.py setup. Lite remains available.")

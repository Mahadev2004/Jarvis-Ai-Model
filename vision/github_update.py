"""Apply tested main-branch snapshots to packaged Windows installations only."""
import hashlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import sys
import tempfile
import time
import urllib.request
import zipfile

REPO = "Mahadev2004/Jarvis-Ai-Model"
API = "https://api.github.com/repos/" + REPO + "/"
ROOT = Path(__file__).resolve().parents[1]
LIVE = Path.cwd()
HOME = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "JarvisAbhay" / "updates" / hashlib.sha256(
    str(ROOT).casefold().encode()).hexdigest()[:16]
STAMP = "JARVIS-Release.json"
SHA = re.compile("[0-9a-f]{40}")
TYPES = {".py",".pyw",".cmd",".command",".txt",".md",".html",".js",".mjs",".css",
         ".svg",".ico",".png",".ps1",".bat",".sh",".java",".kt",".gradle",".apk"}
FOLDERS = {"vision","brain","tts","stt","online","companion","skills","memory","utils","identity"}
MIRROR = ("online/features/", "online/tools/", "online/mark-science-lab/")
LIMIT = 32 * 1024 * 1024


class Hold(Exception):
    """A safe reason to defer an update."""


def managed(name):
    parts = name.split("/")
    if (not re.fullmatch(r"[A-Za-z0-9_./ +@()-]+",name)
            or any(not p or p.startswith(".") or p.endswith((" ", ".")) or
                   PureWindowsPath(p).is_reserved() for p in parts)):
        return False
    if len(parts)>1 and parts[0] not in FOLDERS:
        return False
    if any(p.lower() in {"config","secrets","data","credentials","backups","__pycache__"}
           for p in parts):
        return False
    if parts[-1].lower() in {"config.py","settings.py","face_name.txt","api_keys.py","credentials.py"}:
        return False
    return (Path(name).suffix.lower() in TYPES or name in
            {"stt/tinyasr.json","online/mark-science-lab/package.json",
             "online/notes/spatial-lab/DEPENDENCY_RECEIPT.json","companion/AndroidManifest.xml","companion/gradle.properties",
             "companion/res/drawable/orb.xml","companion/res/xml/touch.xml",
             "online/notes/research-creator/LICENSE","online/notes/spatial-engineer/LICENSE"})


def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()


def path_for(base,name,live=False):
    if name != STAMP and not managed(("online/" if live else "")+name):
        raise Hold("Unsafe file path. Update skipped.")
    path = base
    for part in name.split("/"):
        path = path / part
        if path.is_symlink() or (path.exists() and getattr(path.stat(follow_symlinks=False),
                "st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise Hold("Linked folder detected. Update skipped.")
    return path


def atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def fetch(url,timeout=6):
    req = urllib.request.Request(url,headers={"User-Agent":"Jarvis-Desktop-Updater/1"})
    with urllib.request.urlopen(req,timeout=timeout) as response:
        data = response.read(LIMIT+1)
        if len(data)>LIMIT:
            raise Hold("Download too large. Update skipped.")
        return data


def api(path,timeout=6):
    return json.loads(fetch(API+path,timeout))


def gate(sha,previous):
    runs = api("actions/runs?branch=main&event=push&head_sha="+sha)["workflow_runs"]
    tests = [r for r in runs if r["head_sha"]==sha and r["head_branch"]=="main"
             and r["event"]=="push" and r["path"]==".github/workflows/windows-install.yml"]
    if not tests or tests[0]["conclusion"]!="success":
        raise Hold("Waiting for Windows tests on "+sha[:8]+". Will retry next launch.")
    if api("compare/"+previous+"..."+sha+"?per_page=1")["status"]!="ahead":
        raise Hold("GitHub history changed. Review main before updating.")


def snapshot(sha):
    tree = api("git/trees/"+sha+"?recursive=1")
    if tree.get("truncated"):
        raise Hold("Incomplete file list. Will retry next launch.")
    hashes = {x["path"]:x["sha"] for x in tree["tree"]
              if x["type"]=="blob" and x["mode"] in ("100644","100755") and managed(x["path"])}
    if len({n.casefold() for n in hashes})!=len(hashes) or not {
            "jarvis.py","vision/run.py","vision/github_update.py","Start-JARVIS.cmd","Start-JARVIS.pyw"
            }.issubset(hashes):
        raise Hold("Incomplete or ambiguous Windows package.")
    data = fetch("https://codeload.github.com/"+REPO+"/zip/"+sha,20)
    files = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist())>LIMIT*3:
            raise Hold("Package too large.")
        for name,h in hashes.items():
            body = z.read("Jarvis-Ai-Model-"+sha+"/"+name)
            if blob(body)!=h:
                raise Hold("File verification failed. Will retry next launch.")
            files[name]=body
    return files


def current(path):
    return blob(path.read_bytes()) if path.exists() else None


def target(area,name):
    if area=="live":
        if not name.startswith(MIRROR) and name not in ("online/features.txt","online/verify_features.py"):
            raise Hold("Unexpected desktop destination.")
        return path_for(LIVE,name[7:],live=True)
    return path_for(ROOT,name)


def restore():
    journal = HOME/"pending.json"
    if not journal.exists():
        return
    plan = json.loads(journal.read_text())
    backup = HOME/str(int(plan["backup"]))
    for area,name,old,new in reversed(plan["changes"]):
        path = target(area,name)
        actual = current(path)
        if actual==old:
            continue
        if actual!=new:
            raise Hold("Recovery paused due to a local edit. Check the update backup.")
        if old is None:
            path.unlink()
        else:
            body = (backup/area/name).read_bytes()
            if blob(body)!=old:
                raise Hold("Backup verification failed. Review the update backup.")
            atomic(path,body)
    journal.unlink()


def apply(previous,sha,files):
    old = previous["files"]
    new = {n:blob(b) for n,b in files.items()}
    changes = []
    def include(area,name,before,after):
        path = target(area,name)
        actual = current(path)
        if actual==after:
            return
        if actual is not None and actual!=before:
            raise Hold("Local changes kept in "+name+". Resolve the conflict to update.")
        changes.append([area,name,actual,after])

    for name in sorted(set(old)|set(new)):
        if not managed(name) or old.get(name)==new.get(name):
            continue
        if name in files and name.endswith((".py",".pyw")):
            compile(files[name],name,"exec")
        include("app",name,old.get(name),new.get(name))
        if name.startswith(MIRROR) or name in ("online/features.txt","online/verify_features.py"):
            include("live",name,old.get(name),new.get(name))

    files[STAMP] = json.dumps({"sha":sha,"files":new},sort_keys=True).encode()
    include("app",STAMP,current(ROOT/STAMP),blob(files[STAMP]))
    backup = HOME/str(time.time_ns())
    for area,name,before,after in changes:
        if before is not None:
            body = target(area,name).read_bytes()
            if blob(body)!=before:
                raise Hold("A file changed during preparation. Retry on next launch.")
            atomic(backup/area/name,body)
    journal = HOME/"pending.json"
    atomic(journal,json.dumps({"backup":backup.name,"changes":changes}).encode())
    try:
        for area,name,before,after in changes:
            path = target(area,name)
            if current(path)!=before:
                raise Hold("Local edit detected. Retry on next launch.")
            if after is None:
                path.unlink()
            else:
                atomic(path,files[name])
        journal.unlink()
    except Exception:
        restore()
        raise


def installed():
    try:
        info = json.loads((ROOT/STAMP).read_text(encoding="utf8"))
        if isinstance(info,dict) and isinstance(info.get("sha"),str) and SHA.fullmatch(info["sha"]) and isinstance(info.get("files"),dict):
            return info
    except (OSError, ValueError):
        pass
    raise Hold("Release information unavailable. Check JARVIS-Release.json.")


def version():
    try:
        return installed()["sha"][:8]
    except Hold:
        return "Development build" if (ROOT/".git").exists() else "Unknown"


def latest(base,progress):
    sha = api("git/refs/heads/main",3)["object"]["sha"]
    if not SHA.fullmatch(sha):
        raise Hold("Invalid GitHub response.")
    if sha != base:
        progress("Checking Windows test results…")
        gate(sha,base)
    return sha


def check_only():
    """Manual checks never write files or change the startup preference."""
    try:
        base = installed()["sha"]
        sha = latest(base,lambda _:None)
        if sha == base:
            return "Up to date · "+sha[:8]
        if (ROOT/".git").exists():
            return "Available · "+sha[:8]+". Update your Git checkout manually."
        action = "Quit from the widget and relaunch to install."
        if (HOME/"paused").exists():
            action = "Enable startup updates, then quit and relaunch."
        return "Available · "+sha[:8]+". "+action
    except Hold as exc:
        return str(exc)
    except OSError:
        return "Cannot reach GitHub. Check your connection or try again later."
    except Exception:
        return "Could not verify this update. Try again later."


def update(progress=lambda message:None):
    if (ROOT/".git").exists() or not (ROOT/STAMP).is_file():
        return False,"Automatic updates require a packaged JARVIS folder."
    if (HOME/"paused").exists():
        return False,"Automatic updates are paused."
    previous = installed()
    base = previous["sha"]
    sha = latest(base,progress)
    if sha==base:
        return False,"Up to date · "+sha[:8]
    progress("Downloading and verifying "+sha[:8]+"…")
    files = snapshot(sha)
    progress("Backing up and installing changes…")
    apply(previous,sha,files)
    return True,"Updated to "+sha[:8]


def startup(widget):
    try:
        restore()
    except Exception:
        raise SystemExit("Update recovery blocked. Review backups in "+str(HOME))
    if os.getenv("GITHUB_ACTIONS")=="true" or os.environ.pop("JARVIS_RELOADED","")=="1":
        return
    try:
        changed,message = update() if widget else interactive()
    except Hold as exc:
        changed,message = False,str(exc)
    except OSError:
        changed,message = False,"Update unavailable. Check connection and folder access."
    except Exception:
        changed,message = False,"Update could not be verified. Will retry next launch."
    if (HOME/"pending.json").exists():
        raise SystemExit("Update needs recovery. Close other apps and restart JARVIS.")
    try:
        atomic(HOME/"status.txt",(time.strftime("%d %b %H:%M")+" · "+message).encode())
    except OSError:
        pass
    return changed


def status():
    try:
        return (HOME/"status.txt").read_text(encoding="utf8")
    except OSError:
        return "No GitHub update check recorded yet."


def interactive():
    from PyQt6.QtWidgets import QApplication,QProgressDialog
    from PyQt6.QtCore import QThread,pyqtSignal,Qt
    import windows_icon

    class Download(QThread):
        progress = pyqtSignal(str)
        error = None

        def run(self):
            try:
                self.result = update(self.progress.emit)
            except Exception as e:
                self.error = e

    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    box = QProgressDialog("Checking GitHub…","",0,0)
    box.setWindowTitle("JARVIS updates")
    box.setCancelButton(None)
    box.setMinimumWidth(350)
    box.setWindowFlag(Qt.WindowType.WindowCloseButtonHint,False)
    windows_icon.decorate(box)
    box.setStyleSheet("QProgressDialog{background:#15182e} QLabel{color:#eff3ff;padding:12px} QProgressBar::chunk{background:#87e2ee}")
    def show(text):
        box.setLabelText(text)
        box.show()
    worker = Download()
    worker.progress.connect(show)
    worker.finished.connect(app.quit)
    worker.start()
    app.exec()
    worker.wait()
    if worker.error:
        raise worker.error
    return worker.result



if __name__ == "__main__":
    sys.exit(20 if startup("--widget" in sys.argv) else 0)

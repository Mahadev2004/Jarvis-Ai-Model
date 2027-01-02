"""Use one Windows application identity for the shortcut and visible windows."""
from pathlib import Path
import os
import subprocess
import sys

APP_ID = "Mahadev2004.Jarvis.Desktop"
ICON = Path(__file__).resolve().with_name("JARVIS.ico")
ROOT = ICON.parents[1]
ENTRY = ROOT / "Start-JARVIS.pyw"


def identify():
    if os.name == "nt":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(APP_ID))


def decorate(window):
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import QApplication
    icon = QIcon(str(ICON))
    if not icon.isNull():
        QApplication.setWindowIcon(icon)
        window.setWindowIcon(icon)


def shortcut_icon():
    # A content-specific filename prevents a stale Shell icon after a logo change.
    import hashlib
    import tempfile
    data = ICON.read_bytes()
    folder = Path(os.environ["LOCALAPPDATA"]) / "JarvisAbhay" / "icons"
    folder.mkdir(parents=True,exist_ok=True)
    icon = folder / ("waveform-"+hashlib.sha256(data).hexdigest()[:16]+".ico")
    if not icon.is_file() or icon.read_bytes()!=data:
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f:
            f.write(data)
        Path(f.name).replace(icon)
    return icon


def install(force=False):
    import pythoncom
    from win32com.shell import shell, shellcon
    from win32com.propsys import propsys, pscon
    target = Path(sys._base_executable).with_name("pythonw.exe")
    if not all(path.is_file() for path in (target, ENTRY, ICON)):
        raise FileNotFoundError("Incomplete launcher")
    testing = os.getenv("GITHUB_ACTIONS") == "true"
    folder = (Path(os.environ["RUNNER_TEMP"]) / "Test shortcuts" if testing else
              Path(shell.SHGetFolderPath(0, shellcon.CSIDL_PROGRAMS, None, 0)))
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "JARVIS.lnk"
    icon = shortcut_icon()
    args = subprocess.list2cmdline(["-E", "-X", "utf8", str(ENTRY)])
    def new_link():
        return pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None,
                                         pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink)
    def read_link():
        link = new_link()
        link.QueryInterface(pythoncom.IID_IPersistFile).Load(str(path))
        return link
    def matches(link):
        store = link.QueryInterface(propsys.IID_IPropertyStore)
        return (Path(link.GetPath(0)[0]) == target and link.GetArguments() == args
                and Path(link.GetIconLocation()[0]) == icon
                and store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue() == APP_ID)
    if path.exists():
        existing = read_link()
        if not force and matches(existing):
            return
        old = existing.GetArguments().lower()
        if not any(name in old for name in ("start-jarvis.cmd", "start-jarvis.pyw")):
            raise FileExistsError("Another application uses this shortcut")
    link = new_link()
    link.SetPath(str(target))
    link.SetArguments(args)
    link.SetWorkingDirectory(str(ROOT))
    link.SetDescription("JARVIS AI Assistant")
    link.SetIconLocation(str(icon), 0)
    store = link.QueryInterface(propsys.IID_IPropertyStore)
    store.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType(APP_ID, pythoncom.VT_LPWSTR))
    store.Commit()
    link.QueryInterface(pythoncom.IID_IPersistFile).Save(str(path), True)
    if not matches(read_link()):
        raise RuntimeError("Shortcut verification failed")
    import ctypes
    # SHCNE_UPDATEITEM and SHCNF_PATHW. Refresh just this shortcut.
    ctypes.windll.shell32.SHChangeNotify(0x2000, 0x0005, ctypes.c_wchar_p(str(path)), None)
    return True


def owns_pin(target, arguments, working_dir, root=ROOT):
    """Recognize only this folder's exact JARVIS launch commands."""
    import re
    from pathlib import PureWindowsPath
    base = PureWindowsPath(root)
    exe = PureWindowsPath(target)
    launcher = base / "Start-JARVIS.cmd"
    if exe == launcher:
        return not arguments.strip()
    if exe == PureWindowsPath(os.environ["SystemRoot"]) / "System32/cmd.exe":
        m = re.fullmatch(r'\s*(?:/d\s+)?/c\s+(?:"([^"]+)"|([^"]+))\s*',arguments,re.I)
        if not m:
            return False
        script = PureWindowsPath(m[1] or m[2])
        return script == launcher or (script == PureWindowsPath(launcher.name)
                                       and PureWindowsPath(working_dir)==base)
    if exe.name.lower() == "pythonw.exe":
        expected = subprocess.list2cmdline(["-E","-X","utf8",str(base/"Start-JARVIS.pyw")])
        return arguments.casefold()==expected.casefold()
    return False


def pin_folder():
    if os.getenv("GITHUB_ACTIONS")=="true":
        return Path(os.environ["RUNNER_TEMP"])/"Test taskbar"
    from win32com.shell import shell, shellcon
    roaming = Path(shell.SHGetFolderPath(0,shellcon.CSIDL_APPDATA,None,0))
    return roaming / "Microsoft/Internet Explorer/Quick Launch/User Pinned/TaskBar"


def repair_pin(force=False):
    """Update an existing JARVIS link in place. Never create or remove pins."""
    import ctypes
    import re
    import stat
    import tempfile
    import time
    import pythoncom
    from win32com.shell import shell
    from win32com.propsys import propsys, pscon

    def read(path):
        link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink,None,
                                         pythoncom.CLSCTX_INPROC_SERVER,shell.IID_IShellLink)
        link.QueryInterface(pythoncom.IID_IPersistFile).Load(str(path))
        return link

    folder = pin_folder()
    if not folder.is_dir():
        return "missing"
    icon = shortcut_icon()
    target = Path(sys._base_executable).with_name("pythonw.exe")
    args = subprocess.list2cmdline(["-E","-X","utf8",str(ENTRY)])
    if not target.is_file() or not ENTRY.is_file():
        raise FileNotFoundError("Windowed launcher unavailable")

    def correct(link):
        return (Path(link.GetPath(0)[0])==target and link.GetArguments()==args
                and Path(link.GetIconLocation()[0])==icon and link.GetIconLocation()[1]==0
                and link.GetShowCmd()==1 and Path(link.GetWorkingDirectory())==ROOT
                and link.QueryInterface(propsys.IID_IPropertyStore).GetValue(
                    pscon.PKEY_AppUserModel_ID).GetValue()==APP_ID)

    state = "missing"
    for path in folder.glob("*.lnk"):
        if not re.fullmatch(r"(?:start-)?jarvis(?:\.cmd)?(?: \(\d+\))?",path.stem,re.I):
            continue
        if path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            continue
        original = path.read_bytes()
        link = read(path)
        if not owns_pin(link.GetPath(0)[0],link.GetArguments(),link.GetWorkingDirectory()):
            continue
        if correct(link):
            if state=="missing":
                state = "current"
            if not force:
                continue
        else:
            # IPersistFile.Load opens the old property store read-only. Build
            # a separate link so the original stays intact until verification.
            link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink,None,
                                             pythoncom.CLSCTX_INPROC_SERVER,shell.IID_IShellLink)
            link.SetDescription("JARVIS AI Assistant")
            link.SetPath(str(target))
            link.SetArguments(args)
            link.SetWorkingDirectory(str(ROOT))
            link.SetShowCmd(1)
            link.SetIconLocation(str(icon),0)
            store = link.QueryInterface(propsys.IID_IPropertyStore)
            store.SetValue(pscon.PKEY_AppUserModel_ID,propsys.PROPVARIANTType(APP_ID,pythoncom.VT_LPWSTR))
            store.Commit()
            backup = Path(os.environ["LOCALAPPDATA"])/"JarvisAbhay"/"shortcut-backups"
            backup.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
                pending = Path(temp)/"JARVIS.lnk"
                link.QueryInterface(pythoncom.IID_IPersistFile).Save(str(pending),True)
                if not correct(read(pending)):
                    raise RuntimeError("Taskbar shortcut verification failed")
                if not path.exists() or path.read_bytes()!=original:
                    raise RuntimeError("Taskbar shortcut changed during repair")
                with (backup/(str(time.time_ns())+".lnk.bak")).open("xb") as f:
                    f.write(original)
                pending.replace(path)
            state = "updated"
        ctypes.windll.shell32.SHChangeNotify(0x2000,0x0005,ctypes.c_wchar_p(str(path)),None)
    return state


def sync_pin(force=False):
    try:
        state = repair_pin(force)
    except Exception:
        state = "failed"
    return {
        "updated":"JARVIS taskbar shortcut updated.",
        "current":"JARVIS taskbar shortcut verified.",
        "missing":"No matching JARVIS pin was found. If needed, pin JARVIS from Start.",
        "failed":"Windows could not update the pin. Retry Repair shortcut or pin JARVIS from Start."
    }[state]

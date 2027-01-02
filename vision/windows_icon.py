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


def install():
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
                and Path(link.GetIconLocation()[0]) == ICON
                and store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue() == APP_ID)
    if path.exists():
        existing = read_link()
        if matches(existing):
            return
        old = existing.GetArguments().lower()
        if not any(name in old for name in ("start-jarvis.cmd", "start-jarvis.pyw")):
            raise FileExistsError("Another application uses this shortcut")
    link = new_link()
    link.SetPath(str(target))
    link.SetArguments(args)
    link.SetWorkingDirectory(str(ROOT))
    link.SetDescription("JARVIS AI Assistant")
    link.SetIconLocation(str(ICON), 0)
    store = link.QueryInterface(propsys.IID_IPropertyStore)
    store.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType(APP_ID, pythoncom.VT_LPWSTR))
    store.Commit()
    link.QueryInterface(pythoncom.IID_IPersistFile).Save(str(path), True)
    if not matches(read_link()):
        raise RuntimeError("Shortcut verification failed")
    return True

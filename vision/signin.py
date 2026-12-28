"""Windows per-user Startup shortcut and one Vision instance per user."""
import os
from pathlib import Path
import subprocess
import sys

ENTRY=Path(__file__).resolve().with_name('run.py')
LABEL='JARVIS Widget.lnk'


def startup_folder():
    import ctypes
    path=ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None,7,None,0,path)!=0 or not path.value:
        raise OSError('Windows Startup folder unavailable.')
    return Path(path.value)


def configure(folder,enabled,pythonw,entry,live):
    link=folder/LABEL
    if not enabled:
        link.unlink(missing_ok=True)
        return
    if not pythonw.is_file() or not entry.is_file() or not (live/'main.py').is_file():
        raise OSError('Start Vision from Start-JARVIS.cmd first.')
    folder.mkdir(parents=True,exist_ok=True)
    # Only fixed commands are evaluated. Paths are supplied as environment data.
    script="""
$ErrorActionPreference = 'Stop'
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($env:JV_LINK)
$shortcut.TargetPath = $env:JV_PYTHON
$shortcut.Arguments = $env:JV_ARGUMENTS
$shortcut.WorkingDirectory = $env:JV_LIVE
$shortcut.Description = 'JARVIS widget at Windows sign-in'
$shortcut.Save()
"""
    shell=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    env=dict(os.environ,JV_LINK=str(link),JV_PYTHON=str(pythonw),JV_LIVE=str(live),
             JV_ARGUMENTS=subprocess.list2cmdline(['-E','-X','utf8',str(entry),'--widget']))
    subprocess.run([str(shell),'-NoProfile','-NonInteractive','-Command',script],env=env,
                   capture_output=True,check=True,timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
    if not link.is_file():raise OSError('Startup shortcut was not created.')


def set_enabled(stage,enabled):
    configure(startup_folder(),enabled,Path(sys.executable).with_name('pythonw.exe'),ENTRY,Path.cwd())
    stage.settings.setValue('startupWidget',enabled)
    stage.settings.setValue('startupLocation',str(ENTRY))
    stage.settings.sync()


def enabled():
    try:return (startup_folder()/LABEL).is_file()
    except OSError:return False


def register(stage):
    if os.name!='nt' or os.getenv('JARVIS_UNATTENDED') or os.getenv('GITHUB_ACTIONS'):return
    saved=stage.settings.value('startupWidget',True,type=bool)
    location=stage.settings.value('startupLocation','')
    if not saved or location==str(ENTRY):return
    # Respect removal from the Startup folder outside JARVIS.
    if location and not enabled():return
    try:
        set_enabled(stage,True)
        stage.notice('Widget enabled at sign-in. Change it in F8 settings.')
    except (OSError,subprocess.SubprocessError):
        stage.notice('Could not enable startup. Check F8 settings.')


def single_instance(widget):
    from PyQt6.QtCore import QLockFile
    folder=Path(os.environ['LOCALAPPDATA'])/'JarvisAbhay'
    folder.mkdir(parents=True,exist_ok=True)
    marker=folder/'restore-window.request'
    lock=QLockFile(str(folder/'vision.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        if lock.error()!=QLockFile.LockError.LockFailedError:
            raise OSError('Unable to lock the JARVIS profile.')
        if not widget:marker.touch()
        raise SystemExit(0)
    marker.unlink(missing_ok=True)
    return lock,marker


def watch(win,marker):
    from PyQt6.QtCore import QTimer
    def restore():
        if not marker.exists():return
        try:marker.unlink()
        except OSError:return
        if win.compact and win.compact.isVisible():win.compact.restore()
        else:
            win.showNormal()
            win.raise_()
            win.activateWindow()
    win.restore_timer=QTimer(win)
    win.restore_timer.timeout.connect(restore)
    win.restore_timer.start(800)

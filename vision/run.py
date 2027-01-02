"""Run the existing staged assistant, attaching the new front end on its Qt thread."""
from pathlib import Path
import sys
import os

if __name__ == "__main__":
    import signin
    import windows_icon
    windows_icon.identify()
    widget='--widget' in sys.argv
    if widget:
        sys.argv.remove('--widget')
        for stream in ('stdout','stderr'):
            if getattr(sys,stream) is None:setattr(sys,stream,open(os.devnull,'w',encoding='utf8'))
        for key in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS'):
            os.environ.setdefault(key,'1')
    warning = ""
    shortcut_notice = ""
    if os.name=='nt':
        instance,restore_marker=signin.single_instance(widget)
        if not os.environ.pop("JARVIS_RELOADED",""):
            import subprocess
            launch = [sys.executable, "-X", "utf8"]
            args = ["--widget"] if widget else []
            updater = Path(__file__).with_name("github_update.py")
            if updater.is_file():
                result = subprocess.call(launch + [str(updater)] + args)
                if result == 20:
                    instance.unlock()
                    env = dict(os.environ, JARVIS_RELOADED="1", JARVIS_UPDATED="1")
                    sys.exit(subprocess.call(launch + [str(Path(__file__).resolve())] + args,env=env))
                if result:
                    import ctypes
                    ctypes.windll.user32.MessageBoxW(None, "JARVIS update recovery needs attention. Close other apps and relaunch. Backups are under %LOCALAPPDATA%\\JarvisAbhay\\updates.", "JARVIS", 0x10)
                    sys.exit(1)
        windows_icon.last_pin_status = windows_icon.sync_pin()
        if not widget:
            try:
                if windows_icon.install():
                    shortcut_notice = "JARVIS shortcut ready in the Start menu"
            except Exception as error:
                if os.getenv("GITHUB_ACTIONS") == "true":
                    raise
                shortcut_notice = "Shortcut unavailable. Try F8 → Repair shortcut."
                print("Shortcut:", type(error).__name__)
            if os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("JARVIS_WINDOWED"):
                import ctypes
                hwnd = ctypes.windll.kernel32.GetConsoleWindow()
                if ctypes.windll.user32.IsWindowVisible(hwnd):
                    raise RuntimeError("Unexpected visible console")
        if not widget and os.environ.pop("JARVIS_LAUNCH_CHECK", "") == "1":
            import update_check
            build = update_check.pending()
            if build is None:
                print("Startup unchanged - using saved checks", flush=True)
                if os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("JARVIS_TEST_LAUNCH") == "1":
                    sys.exit(0)
            else:
                try:
                    import subprocess
                    code = subprocess.call([sys.executable, "-X", "utf8", str(Path(__file__).with_name("health.py"))])
                    if code in (0, 10, 11):
                        ready = code in (0, 10)
                        update_check.record(build)
                        warning = "F8 → System checks" if code else ""
                    else:
                        import launch_checks
                        ready, warning = launch_checks.run()
                        warning = "dashboard unavailable " + warning
                except Exception as exc:
                    print("Startup checks failed:", type(exc).__name__)
                    ready, warning = False, "startup checks"
                if os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("JARVIS_TEST_LAUNCH") == "1":
                    sys.exit(0 if ready else 1)
    sys.path.insert(0, str(Path.cwd()))
    import main
    import local_speech
    try:
        local_speech.install()
    except ImportError as exc:
        print("TinyASR integration unavailable:",exc)
    import speaker
    import voice_filter
    os.environ.setdefault("JARVIS_LANGUAGE",speaker.preference("language","auto"))
    verify=speaker.required
    voice_filter.install(main,verify)
    import wake_bridge, live_fallback
    import interruption
    interruption.install(main)
    wake_bridge.install(main)
    live_fallback.install(main,verify)
    import ui
    from workspace import build_window
    ui.MainWindow=build_window(ui.MainWindow,widget)
    from sakha import app_aliases

    # The loader reuses imported action modules. Keep its OS checks, approval
    # steps and result verification, translating only exact known aliases.
    try:
        from actions.open_app import TOOL
        TOOL["handler"] = app_aliases(TOOL["handler"])
    except (ImportError, KeyError) as exc:
        print("App aliases unavailable:", exc)

    class VisionUI(main.JarvisUI):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            self.vision=self._win.stage
            if os.name=='nt':
                signin.watch(self._win,restore_marker)
                from PyQt6.QtCore import QTimer
                if os.environ.pop("JARVIS_UPDATED","")=="1":
                    from update_popup import show_receipt
                    QTimer.singleShot(900,lambda:show_receipt(self.vision,warning))
                if not widget:
                    QTimer.singleShot(0,lambda:signin.register(self.vision))
                    if shortcut_notice:
                        QTimer.singleShot(1200, lambda: self.vision.notice(shortcut_notice))
                    if warning:
                        QTimer.singleShot(2500, lambda: self.vision.notice("Check " + warning))
            import tool_center
            tool_center.install(main,self.vision)
            import voice_identity
            voice_identity.onboard(self.vision)
            try:
                from phone_link import install
                self.vision.phone=install(main,self.vision.incoming.emit)
                if os.name=="nt":
                    import session_alerts
                    session_alerts.install(self.vision)
            except ImportError as exc:
                print("Android link unavailable:",exc)

    main.JarvisUI=VisionUI
    main.main()

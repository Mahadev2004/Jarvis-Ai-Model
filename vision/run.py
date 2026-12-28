"""Run the existing staged assistant, attaching the new front end on its Qt thread."""
from pathlib import Path
import sys
import os

if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd()))
    import main
    import speaker
    if speaker.PRINT.exists() or os.getenv("JARVIS_VOICE_ID")=="1":
        import voice_filter
        voice_filter.install(main)
    import ui
    from workspace import build_window
    ui.MainWindow=build_window(ui.MainWindow)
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
            import tool_center
            tool_center.install(main,self.vision)
            try:
                from phone_link import install
                self.vision.phone=install(main,self.vision.incoming.emit)
            except ImportError as exc:
                print("Android link unavailable:",exc)

    main.JarvisUI=VisionUI
    main.main()

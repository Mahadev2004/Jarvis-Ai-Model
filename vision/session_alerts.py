"""Observe Windows session transitions without collecting images or keystrokes."""
import os


def install(stage):
    if os.name!="nt":return
    import ctypes
    from ctypes import wintypes as w
    from PyQt6.QtCore import QAbstractNativeEventFilter
    from PyQt6.QtWidgets import QApplication
    api=ctypes.WinDLL("wtsapi32",use_last_error=True)
    hwnd=w.HWND(int(stage.win.winId()))
    link=stage.phone
    class Monitor(QAbstractNativeEventFilter):
        def nativeEventFilter(self,eventType,message):
            if not message:return False,0
            msg=w.MSG.from_address(int(message))
            if msg.message==0x02B1 and msg.hWnd==hwnd.value:
                if msg.wParam in (2,4,7):
                    link.session_locked=True
                    link.exchange.stop()
                elif msg.wParam in (1,3,8):
                    link.session_locked=False
                    if msg.wParam==8:link.unlocked()
            return False,0
    if not api.WTSRegisterSessionNotification(hwnd,0):
        stage.notice("Windows session alerts unavailable")
        return
    stage.session_monitor=Monitor()
    app=QApplication.instance()
    app.installNativeEventFilter(stage.session_monitor)
    app.aboutToQuit.connect(lambda:api.WTSUnRegisterSessionNotification(hwnd))

"""Only the actions in this table can be triggered by the camera process."""
from datetime import datetime
from pathlib import Path

WIN, CTRL, SHIFT, ALT, TAB = 0x5B,0x11,0x10,0x12,0x09
KEYS = {
    "previous tab":(CTRL,SHIFT,TAB), "next tab":(CTRL,TAB),
    "maximize":(WIN,0x26), "minimize":(WIN,0x28),
    "back":(0xA6,), "forward":(0xA7,),
    "previous window":(ALT,SHIFT,TAB), "next window":(ALT,TAB),
    "desktop left":(WIN,CTRL,0x25), "desktop right":(WIN,CTRL,0x27),
    "task view":(WIN,TAB), "show desktop":(WIN,0x44)
}


def shortcut(action,api):
    # Avoid accidentally combining a swipe with physically held modifier keys.
    if any(api.GetAsyncKeyState(k)&0x8000 for k in (CTRL,SHIFT,ALT,WIN,0x5C)):
        return False
    if action in ("scroll up","scroll down"):
        api.mouse_event(0x0800,0,0,360 if action=="scroll up" else -360,0)
        return True
    keys = KEYS[action]
    held=[]
    try:
        for k in keys:
            flags = int(k in (WIN,0x25,0x26,0x27,0x28,0xA6,0xA7))
            api.keybd_event(k,0,flags,0)
            held.append((k,flags))
    finally:
        for k,flags in reversed(held):
            api.keybd_event(k,0,flags|2,0)
    return True


def screenshot(folder):
    # No clipboard or upload. One full virtual-screen PNG per gesture.
    from PIL import ImageGrab
    dest=Path(folder)/"JARVIS Screenshots"
    dest.mkdir(parents=True,exist_ok=True)
    name=datetime.now().strftime("JARVIS-%Y%m%d-%H%M%S-%f.png")
    with ImageGrab.grab(all_screens=True) as image:
        image.save(dest/name,compress_level=2)
    return dest/name

"""Fixed Windows destinations for Phone Link. Clipboard contents stay with Microsoft."""
import os

DESTINATIONS = {
    "phone_link": "ms-settings:mobile-devices-addphone-direct",
    "mobile_devices": "ms-settings:mobile-devices",
    "camera_settings": "ms-settings:camera",
    "windows_camera": "microsoft.windows.camera:",
    "clipboard_settings": "ms-settings:clipboard",
}
PHRASES = {
    "open phone link": "phone_link",
    "open mobile devices": "mobile_devices",
    "open camera settings": "camera_settings",
    "open windows camera": "windows_camera",
    "open clipboard settings": "clipboard_settings",
}


def launch(action):
    try:
        os.startfile(DESTINATIONS[action])
    except (OSError,AttributeError,KeyError):
        return "Could not launch the Windows shortcut. Check Phone Link and Windows Settings."
    return "Requested "+action.replace("_"," ")+"."

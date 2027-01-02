# JARVIS Link 0.7

### Assistant controls

- Open **Assistant** for foreground on-device wake listening on Android 12+ with a compatible recogniser. Say “Hey Jarvis, battery” or “Hey Jarvis, time”. Other requests appear for review. Switch language or install the offline language pack if unavailable. Leaving the activity stops listening. The wake phrase is English. This feature does not authenticate a speaker.
- Tap the pulse to change colour or switch between the face and orb. Morning brief shows local time, battery, pairing and routine counts with links for news and weather.
- Use **Assistant → Messages & replies** to review selected apps locally. Enable notification access and select apps in Phone settings. Text stays on the phone. Use an offline voice for reading and confirm any dictated reply. Android dictation can depend on the installed speech service.
- Navigation by label requires optional Android Accessibility permission, which grants screen access. Only start it on your unlocked phone. Review the supported navigation labels in the preceding app. It stops on ambiguous targets, unsupported apps or return to Link. Disable accessibility when finished.
- Under AI, optional single-turn OpenRouter or NVIDIA text requests require your own model ID, key and confirmation. The prompt is sent to the chosen provider and can incur charges. Nothing routes there automatically.


Use the **JARVIS-Link-review** artifact from the latest successful [Android main run](https://github.com/Mahadev2004/Jarvis-Ai-Model/actions/workflows/android-review.yml?query=branch%3Amain). The APK stored directly in this source folder is an older prototype. The bridge-test-only artifact is emulator instrumentation and should never be installed on your phone.

Android 9 or newer with 64-bit ARM or x86 is required. Back up phone-only notes before replacing an older review build. A different signing key requires removing the older Android build and pairing again. Uninstalling the Android app erases its private data. Leave the laptop installation and its settings in place.

## First connection

1. Start the updated JARVIS Live on your laptop. In F8 choose **Pair phone**. Both devices should be on a trusted private Wi-Fi network.
2. Open **Scan laptop QR** in the Android app. Scan once and confirm the address. The QR contains a short-lived secret. Keep it private.
3. Use **Devices → Connection test** to verify the paired laptop. **Devices → Specs & optimization** shows the active profile. No API key is needed on the phone to use the paired assistant.
4. Open **F8 → Link controls** on the laptop. Enable only the features you want. Sharing switches expire separately after ten minutes by default. The laptop webcam also offers 1, 4 and 8 hour sessions. Closing the panel ends active sharing and clears offered files. The separate Windows unlock alert preference persists until disabled or unpaired.

## Keep Microsoft Phone Link for clipboard and screenshots

Leave cross-device copy and paste enabled in Phone Link on supported phones. Use normal Copy and Paste. When a screenshot is saved only as a file, copy the image first or use Android Share → JARVIS Link for the original. For messages and supported replies use Phone Link. JARVIS notification forwarding stays limited to opted-in app categories.

Say **Open Phone Link**, **Open mobile devices**, **Open Windows Camera**, **Open camera settings** or **Open clipboard settings**. On the laptop these use Live or the local voice fallback. On Android choose Dictate, review and Send to laptop with **Media & lock** enabled. Windows Camera uses its selected source. Choose your phone in the Windows app after enabling it as a connected camera. These shortcuts open the relevant app or settings and leave permissions unchanged.

## What to try

| Goal | Laptop | Android |
| --- | --- | --- |
| Send to phone | Drop files into Link controls or choose Offer files | Share → Receive from laptop, pick a file and where to save |
| Send to laptop | Enable Receive files, then use Open inbox | Share → Send files, Android Share, or send a selected folder as a ZIP |
| Move text manually | Enable Manual clipboard and choose Offer copied text or Copy phone text | Share → Send clipboard or Receive clipboard |
| Use phone video | Enable Phone camera, then optional Phone gestures once frames arrive | Vision & mic → Phone camera → laptop, then Start |
| Listen to the phone | Enable Phone mic to speakers, preferably with headphones | Vision & mic → Microphone → laptop |
| Listen to the laptop | Enable Share laptop mic | Vision & mic → Listen to laptop mic. Use headphones |
| Mirror the phone | Enable Phone screen | Vision & mic → Phone screen → laptop and approve Android capture. Stop from the notification |
| See the laptop | Enable Share desktop, optionally Remote input | Vision & mic → View laptop screen & touchpad. Float uses picture-in-picture when available |
| See the laptop camera | Enable Share webcam locally or respond to the phone request within 45 seconds | Vision & mic → View laptop webcam |
| Receive an unlock alert | Enable Notify paired phone on Windows unlock | Allow notifications. For background polling opt into notification access and background connection under Phone settings |
| Use local inference | Enable Local Ollama with a local model installed and Ollama running | Type a question, then Devices → Ask laptop Ollama. For standalone inference, choose AI and install the optional phone model |
| Read printed text | None | Vision & mic → Read document text. Pick a photo with Latin-script text |

The Android home widget exposes dictation, transfers and vision. Add the JARVIS Link Quick Settings tile to open dictation. Phone dictation requests offline recognition where supported. Review the transcript before sending. Assistant tools such as n8n remain subject to laptop configuration and approval. The direct Ollama route is text only.

Each file can be up to 1 GB. Allow free space for a temporary copy. Pause and resume within a paired session, or reselect an unchanged file after an interruption. Android folder sync sends a manually requested snapshot of up to 500 entries. The laptop keeps existing files when names collide. The app never automatically opens received files. Do not open untrusted attachments. Remote input can interact with unlocked applications. Disable it when finished.

## Away from home

On Windows open **F8 → Link controls → Set up Tailscale**. JARVIS checks the standard Tailscale installation, offers a WinGet installation if missing and displays your private VPN address when connected. If the installer needs approval, complete the Windows prompts. Sign in from the Tailscale tray icon. Install [Tailscale on Android](https://tailscale.com/docs/install/android), approve the VPN prompt and use the same private network.

Choose **Check Tailscale**. Choose Yes to open a VPN pairing QR and scan it using JARVIS Link. Scanning replaces the previous pairing and resets phone Link preferences. To keep an existing pairing, choose No and save the displayed address once under **Devices → Remote address / VPN → Verify**. A saved fallback also helps after the app switches back to LAN. If the check fails, reconnect Tailscale and verify network policy before retrying. Switch the phone to mobile data and repeat Connection test before leaving. Keep JARVIS running and the laptop awake. Allow TCP 8001 only between trusted devices. Optional LAN rediscovery uses UDP 45871. Do not expose these ports on the public internet.

To start a longer visible session, turn off Remote input, select the duration in Link controls, check **Share webcam** and approve locally. Reopen **Vision & mic → View laptop webcam** from the paired phone during that window without additional prompts. The camera remains on throughout the session. Inform everyone in view. The countdown is visible on the laptop. Uncheck Share webcam to stop early. Closing the app, unpairing or locking ends access. Do not leave an unattended computer unlocked for remote viewing. Use unlock alerts for security monitoring.

The laptop camera has no hidden mode. The laptop must grant access, and the preview is visible. The camera stops on expiry or when the controls close. Windows session lock events revoke sharing when the session monitor is available. Unlock alerts report the most recent pending unlock time when the phone polls. They cannot identify a person or prove who used a session that was already unlocked. No photo is taken. Notifications can be delayed by Android background restrictions or network loss.

JARVIS video uses a sequence of compressed previews over the paired connection. It does not install Windows virtual camera or microphone drivers. The active profile considers memory, processor count, Android low-memory status, battery, thermal and power-saving signals, metering and observed latency. Camera IDs, ABI and free space are reported locally. Preview targets are 320, 480 or 720 pixels on the long side. Transfer blocks are 48, 96 or 192 KiB. Foreground polling targets 8, 4 or 2 seconds. Background polling is best effort at 30 seconds.

## Updates and validation

The app checks the public GitHub latest release feed daily and on demand. Android only accepts an APK for the same package and signer with a higher version code after system approval. Use the asset name JARVIS-Link-N.apk where N is the numeric version code. A workflow artifact is separate from a published release. Review builds use the runner's temporary debug key, so future review builds may require a reinstall. Stable updates require a persistent private signing key held outside the repository.

The Android workflow installs the release APK on an Android 15 emulator, opens the main and share screens and runs a separate instrumentation test against a disposable HTTPS bridge. Its synthetic payloads exercise transport only. Check physical cameras, speakers, microphone, gestures, background delivery and VPN routing on your own hardware. If the camera preview stalls, verify the matching laptop switch, close competing camera apps and check camera permissions and the physical shutter.

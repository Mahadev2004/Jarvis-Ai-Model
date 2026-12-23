# Mark spatial lab: setup

This pack is a browser prototype for exploring a Mobius strip, a projected
tesseract and an illustrative orbit on an ordinary screen. It offers mouse
controls and optional webcam hand control. It is a visual learning and
interaction workspace; its scene settings are not validated experimental
predictions, calibrated measurements, physical holograms or time travel.

You can run the lab by itself, without starting Mark, or install the native
`virtual_lab` plugin into a compatible Mark source checkout. The standalone
server uses Python 3.10 or newer and only the standard library. The browser
runtime and hand model are included. There is no `npm install`, `pip install`,
account login, API key or paid model call for the standalone lab.

## 1. Try the standalone lab first

Extract the whole `mark-lvi-spatial-lab-pack.zip` archive. Open a terminal in the
extracted `mark-lvi-spatial-lab-pack` folder, beside `run_lab.py`, `manifest.json`
and `payload/`. Do not run files from inside the ZIP or open `index.html` directly.

On Windows PowerShell:

```powershell
python .\run_lab.py
```

If Windows uses the Python launcher instead, use `py -3 .\run_lab.py` with a
Python 3.10+ installation. On macOS/Linux:

```sh
python3 ./run_lab.py
```

The runner prints a URL such as `http://127.0.0.1:<port>/<session-token>/` and
requests a browser tab. If a tab does not appear, copy the **complete printed
URL**, including its session path, into a current desktop browser. Chrome is a
useful first browser to try. The scene needs WebGL2 support. Use the top-level
browser tab rather than a preview iframe.

To choose the browser yourself:

```powershell
python .\run_lab.py --no-browser
```

Keep the terminal open while using the lab. Press **Ctrl+C in that terminal**
to stop the local server. An inactive session expires after 30 minutes; an
open, active page can keep its session alive through requests and heartbeats.
Restarting creates a new local URL and resets scene state.

Starting the runner does not ask for camera permission. First try the mouse
controls and scene selectors. To try gestures, press **Enable hand control**
in the page and grant the browser's camera prompt. Press **Stop hand control**
to release that page's camera and stop its tracking worker. If a camera
indicator remains after stopping the server, close the lab tab or use the
browser's camera controls; Python does not directly revoke browser permission.

The service binds to `127.0.0.1` on an automatically assigned port. It is not a
LAN server. Another device's address, an HTTP LAN URL, or a bookmarked URL from
an earlier session will not substitute for the current printed address. Camera
access requires a permitted secure context; browsers treat local loopback
origins specially. See the [browser camera API documentation](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia).

## 2. Optional: install the native Mark plugin

Close Mark before applying the pack. Keep your existing Mark environment and
point the installer at the repository folder that contains `main.py`. This is
an addon, not a replacement Mark application or a new operating system.

From the extracted pack folder, first run the read-only preflight:

```powershell
python .\install_pack.py --repo "C:\path\to\Mark-LVI"
```

The JSON plan labels every payload file `new`, `unchanged` or `replace`. Inspect
the paths and any conflicts. **Without `--apply`, the installer changes no
files**, including backup folders or configuration.

If the plan is correct and has no differing existing files:

```powershell
python .\install_pack.py --repo "C:\path\to\Mark-LVI" --apply
```

If the plan reports a conflict, compare that file with the version already
installed. The shared `_workspace.py` and `_lab_common.py` helpers may also be
used by earlier research or workstation packs. Identical copies are left as
they are. Use the following command only when you intend to replace the
reported differing files:

```powershell
python .\install_pack.py --repo "C:\path\to\Mark-LVI" --apply --replace
```

Each changed existing file is backed up beneath
`plugin_pack_backups/spatial-lab-<timestamp>-<id>/`, preserving its relative
path. That folder contains the preflight plan, a receipt, and staging data if
installation stops before completion. Files are replaced individually and
atomically; installation of the whole set is **not one filesystem
transaction**. If interrupted or stopped by a filesystem error, inspect the
receipt's `installed_paths` and the original backups before restoring or
retrying. Do not delete the backup until the installation is checked.

The installer copies only:

- `plugins/virtual_lab.py` and `plugins/_virtual_lab_server.py`;
- the shared `plugins/_workspace.py` and `plugins/_lab_common.py` helpers;
- the files listed in the manifest beneath `plugins/_virtual_lab_assets/`.

It does not delete unlisted files, overwrite core files, edit settings, install
packages, enable plugins or launch Mark. It checks the required internal
`core/outcome.py`, plugin-loader and configuration APIs without importing Mark.
If those APIs are missing, use a compatible Mark checkout; `core` is an internal
folder, not a package to obtain with `pip install core`.

After installation, restart Mark and enable `virtual_lab` in its plugin
manager. Opening and controlling the lab does not require a configured
workspace. For the native `export` action, set the shared `workspace_skills`
Workspace folder to an absolute folder you own. Scene JSON exports are written
beneath `jarvis_outputs/virtual_lab/` inside that folder.

The standalone runner and the plugin each own their own server process state.
Mark cannot control a separate session that was started by `run_lab.py`. Close
the standalone session and use Mark's `open` action when you want Mark to
control the displayed scene.

## 3. Native actions

These are direct tool arguments. Voice or chat tool selection also depends on
your configured Mark model and has not been established by browser testing.

| Action | Result |
| --- | --- |
| `{"action":"open"}` | Starts/reuses Mark's local session and requests a browser tab. Camera remains a separate browser action. |
| `{"action":"status"}` | Reports the server and browser-reported activity; it does not independently verify the webcam. |
| `{"action":"snapshot"}` | Returns scene JSON, not a screenshot or camera frame. |
| `{"action":"export"}` | Saves scene JSON in the configured workspace. |
| `{"action":"stop"}` | Revokes Mark's local server session. Close its browser tab if necessary to release the camera. |

For example, configure the orbit scene with a bounded JSON patch:

```json
{
  "action": "configure",
  "patch_json": "{\"scene\":\"orbit\",\"params\":{\"e\":0.3,\"speed\":0.2},\"paused\":false}"
}
```

See `VIRTUAL_LAB_BACKEND.md` for the complete configuration ranges, scene format
and API behavior. Disabling a plugin does not unload an existing server: use
`stop` before disabling `virtual_lab`, or close Mark and its lab tab.

## 4. Integrity, privacy and practical limits

The installer requires the exact manifest file inventory and SHA-256 for every
payload file, rejects unlisted files, and syntax-checks the four Python files.
It rejects path traversal, linked files/directories, Windows junctions, reserved
Windows names and case-colliding filenames. Recursive payload content is
permitted only beneath the lab asset folder. Its bounds are:

| Checked resource | Installer limit |
| --- | --- |
| Manifest | 64 KiB |
| Payload files | 128 |
| A Python payload file | 1 MiB |
| An individual browser asset | 32 MiB |
| Complete payload | 96 MiB |

The uncompressed payload, staging files and any existing-file backups all need
disk space. SHA-256 checks detect changes relative to the supplied manifest;
the manifest is not a digital signature or an independent publisher identity
check. Use the archive supplied with this conversation and retain its original
notices. The archive includes Three.js and MediaPipe licensing information.

The browser loads included scripts, WASM and model files from the local
service. Its Content Security Policy restricts runtime connections to that
origin, including the inference worker. The backend has no camera-frame upload
route. Camera permission and capture remain in the browser; no microphone
permission is requested. This describes the controls in this prototype, not an
independent promise that the upstream SDK never attempts telemetry. Google's
[MediaPipe terms](https://developers.google.com/edge/mediapipe/legal/tos) describe
the SDK's general metrics behavior.

Tracking quality and responsiveness vary with your laptop, browser, lighting,
camera, hand visibility and other running software. There is no promised frame
rate or calibrated depth measurement. Mouse controls remain useful when hand
tracking is unavailable. The three scenes are educational visualizations; their
parameters do not establish scientific evidence for a hypothesis.

## 5. Troubleshooting and validation scope

| Symptom | Check |
| --- | --- |
| `python` is not found | Use an installed Python 3.10+ interpreter; on Windows try `py -3`. |
| Backend/assets missing | Extract the complete archive together. Keep `payload/` beside `run_lab.py`. |
| Browser did not open | Run with `--no-browser` and copy the complete printed URL. |
| Old URL fails | Restarting generates a new port/session path; use the newly printed URL. |
| 3D view unavailable | Check that the browser can create a WebGL2 context and graphics acceleration is available. |
| Camera prompt is denied or absent | Use the top-level local URL, review browser/OS camera permission and close other camera users if needed. |
| Tracking stops or is slow | Stop hand control and use the mouse; retry with a clearly visible hand and better light. |
| Installer reports differing files | Review the preflight. Replacement requires `--apply --replace` and preserves originals in the backup. |
| Installer reports missing `core/outcome.py` | Select a compatible full Mark source checkout; the standalone lab remains a separate option. |

Read the included validation report for the exact tests run for this archive.
Browser checks with an official sample image or a synthetic camera can verify
the integration path, but do not verify your real webcam or hand gestures.
Windows execution, the user's laptop performance and live Mark voice routing
require checks on the target machine. No installer or launcher test grants
camera permission or contacts a user account.

For developers working from the source checkout, the standalone command is
`python tools/run_virtual_lab.py --no-browser`. The packaged installer is meant
to run beside the generated `payload/` and `manifest.json`, rather than directly
from the repository's `tools/` folder.

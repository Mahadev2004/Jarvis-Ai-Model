# Mark Spatial Lab Camera Fix

This patch targets the original `virtual_lab` browser UI.

It adds:
- camera device selector and refresh button;
- preference for built-in/integrated webcams over Phone Link/mobile cameras when labels are available;
- exact `deviceId` capture after selection;
- remembered camera choice in browser local storage;
- active camera name in the status area;
- existing local camera preview remains visible in the lower-left camera panel.

The installer only applies over the known original Spatial Lab asset hashes, or treats the exact patched version as already installed. It refuses unknown edits.

No Python package is added.

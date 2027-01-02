#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
python3 bundle.py
gradle --no-daemon --console plain assembleRelease
cp build/outputs/apk/release/*-release.apk JARVIS-Link.apk
"$ANDROID_HOME/build-tools/35.0.0/apksigner" verify --verbose JARVIS-Link.apk
sha256sum JARVIS-Link.apk
"$ANDROID_HOME/build-tools/35.0.0/zipalign" -c 4 JARVIS-Link.apk

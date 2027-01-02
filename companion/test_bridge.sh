#!/bin/bash
set -euo pipefail
adb install -t tests.apk
PYTHONPATH=. python3 companion/bridge_test.py &
pid=$!
trap 'kill "$pid" || true' EXIT
for i in {1..30}; do if [[ -s /tmp/bridge.params ]]; then break; fi; sleep 1; done
read -r _ pin _ proof < <(cat /tmp/bridge.params; echo)
sleep 1
adb shell am instrument -w -e pin "$pin" -e proof "$proof" in.jarvis.link.test/in.jarvis.link.BridgeTest | tee /tmp/bridge.out
adb logcat -d -s BridgeTest:E
grep -q BRIDGE_OK /tmp/bridge.out

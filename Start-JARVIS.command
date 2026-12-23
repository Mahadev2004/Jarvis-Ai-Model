#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PATH="${PATH}:/opt/homebrew/bin:/usr/local/bin"
export PYTHONUTF8=1
for interpreter in python3.11 python3.12 python3.13 python3; do
    if command -v "$interpreter" >/dev/null && "$interpreter" -c 'import sys;sys.exit(not (3,11)<=sys.version_info[:2]<=(3,13))' 2>/dev/null; then
        exec "$interpreter" jarvis.py "$@"
    fi
done
echo "Install Python 3.11, 3.12 or 3.13 from python.org, then reopen this launcher." >&2
exit 1

#!/bin/bash
# Double-click this file on macOS to set up and launch DermAI Scanner.
cd "$(dirname "$0")" || exit 1

if command -v python3 >/dev/null 2>&1; then
    python3 setup_and_run.py
else
    echo "Python 3 not found. Install it with: brew install python@3.12"
fi

echo
read -n 1 -s -r -p "Press any key to close this window..."
echo

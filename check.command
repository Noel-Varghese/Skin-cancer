#!/bin/bash
# Double-click on macOS to check the DermAI Scanner setup (changes nothing).
# Add --deep to also test the model end to end:  ./checker.command --deep
cd "$(dirname "$0")" || exit 1

if command -v python3 >/dev/null 2>&1; then
    python3 checker.py "$@"
else
    echo "Python 3 not found. Install it with: brew install python@3.12"
fi

echo
read -n 1 -s -r -p "Press any key to close this window..."
echo

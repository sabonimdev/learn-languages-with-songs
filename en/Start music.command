#!/bin/bash
# Starts the song shelf on a Mac (double-click) or on Linux (bash "Start music.command").
# Does what "Start music.bat" does on Windows.
DIR="$(cd "$(dirname "$0")" && pwd)"
if command -v python3 >/dev/null 2>&1; then
  exec python3 "$DIR/server.py"
fi
echo
echo "  Python 3 is needed and was not found."
echo "  Mac: run  xcode-select --install  in Terminal, or install Python from https://www.python.org/downloads/"
echo "  Then start this file again."
echo
read -r -p "  Press Enter to close. "

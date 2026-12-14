#!/bin/bash
# Запуск полки на Mac (двойной клик) или в Linux (bash "Запустить музыку.command").
# Делает то же, что «Запустить музыку.bat» в Windows.
DIR="$(cd "$(dirname "$0")" && pwd)"
if command -v python3 >/dev/null 2>&1; then
  exec python3 "$DIR/server.py"
fi
echo
echo "  Нужен Python 3, а он не найден."
echo "  Mac: выполните в Терминале  xcode-select --install  или поставьте Python с https://www.python.org/downloads/"
echo "  Потом запустите этот файл ещё раз."
echo
read -r -p "  Нажмите Enter, чтобы закрыть. "

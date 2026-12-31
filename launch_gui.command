#!/bin/sh
APP_DIR=$(CDPATH= cd -- "$(/usr/bin/dirname -- "$0")" && pwd)
PYTHON="$APP_DIR/.venv/bin/python"
if [ ! -x "$PYTHON" ] || ! "$PYTHON" -I -c 'import PySide6.QtWidgets, PySide6.QtSvg' >/dev/null 2>&1; then
    printf 'Не найдено окружение Qt. Выполните в Терминале:\n'
    printf 'cd "%s"\n' "$APP_DIR"
    printf '/opt/homebrew/bin/python3.14 -m venv .venv\n'
    printf './.venv/bin/python -m pip install -r requirements-gui.txt\n'
    printf '\nПрежний интерфейс: launch_legacy_gui.command\n'
    if [ -t 0 ]; then printf 'Нажмите Enter для закрытия.'; read -r answer; fi
    exit 1
fi
"$PYTHON" -I -B "$APP_DIR/launcher.py" --gui "$@"
result=$?
if [ "$result" -ne 0 ]; then
    printf '\nНе удалось запустить ScienceStudio AI. Подробности ошибки приведены выше.\n'
    if [ -t 0 ]; then printf 'Нажмите Enter для закрытия.'; read -r answer; fi
fi
exit "$result"

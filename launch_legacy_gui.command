#!/bin/sh
APP_DIR=$(CDPATH= cd -- "$(/usr/bin/dirname -- "$0")" && pwd)
PYTHON=/opt/homebrew/bin/python3.14
if [ ! -x "$PYTHON" ]; then
    printf 'Не найден Python: %s\n' "$PYTHON"
    printf 'Нажмите Enter для закрытия окна.'
    read -r answer
    exit 1
fi
"$PYTHON" -I -B "$APP_DIR/launcher.py" --legacy-gui
result=$?
if [ "$result" -ne 0 ]; then
    printf '\nНе удалось запустить интерфейс. Проверьте поддержку Tkinter в Python 3.14.\nНажмите Enter для закрытия окна.'
    read -r answer
fi
exit "$result"

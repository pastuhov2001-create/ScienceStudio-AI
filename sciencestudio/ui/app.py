"""Точка входа Qt. Никакой автоматической установки или сетевых обращений."""
import sys


def main():
    try:
        from PySide6.QtWidgets import QApplication
        from .main_window import MainWindow
    except ImportError as exc:
        print('Не удалось загрузить PySide6. Установите зависимости в .venv по инструкции README.md.\n' + str(exc), file=sys.stderr)
        return 1
    app = QApplication(sys.argv)
    app.setApplicationName('ScienceStudio AI')
    app.setApplicationVersion('0.2.1')
    app.setOrganizationName('ScienceStudio')
    app.setStyle('Fusion')
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())

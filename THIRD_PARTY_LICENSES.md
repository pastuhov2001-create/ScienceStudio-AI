# Компоненты и лицензии ScienceStudio AI 0.2.1

Приложение использует локальную динамически подключаемую установку Qt в `.venv`. Компоненты Qt и Python не изменены. Внешние шрифты, наборы изображений и платные API не включены.

| Компонент | Версия окружения | Лицензия / источник |
|---|---|---|
| Python | 3.14.10 | PSF, https://docs.python.org/3/license.html |
| SQLite | 3.54.1 | общественное достояние, https://sqlite.org/copyright.html |
| PySide6 | 6.11.3 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only, https://pypi.org/project/PySide6/6.11.3/ |
| PySide6_Essentials | 6.11.3 | лицензии указаны в метаданных установленного пакета; https://doc.qt.io/qtforpython-6/licenses.html |
| PySide6_Addons | 6.11.3 | лицензии указаны в метаданных установленного пакета; отдельные Qt-модули имеют собственные условия |
| shiboken6 | 6.11.3 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only, https://pypi.org/project/shiboken6/6.11.3/ |
| Qt | 6.11.3 | https://doc.qt.io/qt-6/licensing.html |
| Контурные иконки ScienceStudio | 0.2.1 | собственный набор, MIT; `sciencestudio/ui/icons/LICENSE.txt` |

Применяемая часть Qt: Core, Gui, Widgets, Svg; QtTest применяется в тестах. WebEngine и сетевые модули не импортируются приложением. Наличие других библиотек в дистрибутиве PySide6 не означает, что приложение их использует.

Исходники Qt for Python: https://code.qt.io/cgit/pyside/pyside-setup.git/ . Текст LGPLv3: https://www.gnu.org/licenses/lgpl-3.0.html . Перед отдельным распространением `.app` нужно включить тексты применимых лицензий и уведомления всех реально упакованных компонентов, сохранить возможность замены динамических библиотек и проверить состав пакета. Упаковка и распространение бинарного приложения в этом этапе не выполнялись.

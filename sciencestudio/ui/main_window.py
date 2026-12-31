"""Оболочка приложения: маршрутизация, жизненный цикл проекта и фоновые операции."""
from pathlib import Path
import sqlite3
from PySide6.QtCore import Qt, QThreadPool, QTimer
from PySide6.QtGui import QKeySequence, QShortcut, QFont, QFontDatabase
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFrame,
    QScrollArea, QProgressBar, QFileDialog, QMessageBox, QDialog, QApplication)
from ..core import Project, StudioError, required
from .state import Settings, WORK_LABELS, section_template, catalog, project_summary
from .theme import DARK, LIGHT, stylesheet
from .navigation import Navigation, TITLES, PLANNED
from .components import Page, label, button, row, card, Job
from .dialogs import FormDialog, show_text
from .pages import PAGES, PROJECT_PAGES
from .pages.workspace import Planned


class MainWindow(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        system_font = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)
        if system_font.family() == 'Sans Serif' and '.AppleSystemUIFont' in QFontDatabase.families():
            system_font = QFont('.AppleSystemUIFont', 13)
        QApplication.instance().setFont(system_font)
        self.settings = settings or Settings()
        self.project = None
        self.catalog = []
        self.page = None
        self.page_key = 'overview'
        self.busy = False
        self.jobs = set()
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.setWindowTitle('ScienceStudio AI · 0.2.1')
        self.resize(1440, 900)
        self.setMinimumSize(1050, 700)
        self.root = QWidget()
        self.setCentralWidget(self.root)
        shell = QHBoxLayout(self.root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        self.navigation = Navigation(self)
        shell.addWidget(self.navigation)
        area = QWidget()
        body = QVBoxLayout(area)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        topbar = QFrame()
        topbar.setObjectName('topbar')
        top = QHBoxLayout(topbar)
        top.setContentsMargins(24, 12, 24, 12)
        top.addWidget(button('☰', lambda: self.guard(lambda: self.collapse(not self.settings.data['collapsed']))))
        self.breadcrumb = label('Рабочее пространство / Обзор', 'muted')
        top.addWidget(self.breadcrumb, 1)
        self.saved_label = label('● На этом Mac', 'success')
        top.addWidget(self.saved_label)
        top.addWidget(button('Тема', lambda: self.guard(self.toggle_theme)))
        top.addWidget(button('Настройки', lambda: self.navigate('settings')))
        body.addWidget(topbar)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setMaximumHeight(3)
        self.progress.hide()
        body.addWidget(self.progress)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        body.addWidget(self.scroll, 1)
        shell.addWidget(area, 1)
        self.statusBar().showMessage(self.settings.warning or 'Готово · Все данные хранятся локально · Сетевые модули отключены')
        self.save_shortcut = QShortcut(QKeySequence.StandardKey.Save, self)
        self.save_shortcut.activated.connect(lambda: self.guard(self.save_current))
        QApplication.styleHints().colorSchemeChanged.connect(lambda _: self.apply_theme())
        self.apply_theme()
        self.navigate('overview')
        QTimer.singleShot(0, lambda: self.guard(self.refresh_catalog))

    def guard(self, action):
        try:
            return action()
        except Exception as exc:
            self.error(str(exc))
            return False

    def error(self, text):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle('Операция не выполнена')
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText('Не удалось завершить действие. Проверьте введённые данные и доступ к файлу.')
        box.setInformativeText(text)
        box.addButton('Закрыть', QMessageBox.ButtonRole.AcceptRole)
        box.exec()

    def message(self, title, text):
        show_text(self, title, str(text))

    def confirm(self, title, text):
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(text)
        yes = box.addButton('Продолжить', QMessageBox.ButtonRole.AcceptRole)
        no = box.addButton('Отмена', QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no)
        box.exec()
        return box.clickedButton() == yes

    def require_project(self):
        if not self.project:
            raise StudioError('Сначала создайте или откройте проект.')
        return self.project

    def can_leave(self):
        return not self.busy and (self.page is None or self.page.can_leave())

    def navigate(self, key):
        return self.guard(lambda: self._navigate(key))

    def _navigate(self, key, force=False):
        if not force and not self.can_leave():
            self.navigation.refresh_icons(self.colors, self.page_key)
            return False
        if key in PROJECT_PAGES and not self.project:
            new_page = Page(self, TITLES[key], 'Выберите исследование, чтобы продолжить.')
            new_page.layout.addWidget(card('Проект пока не открыт', 'Откройте проект из каталога или создайте новое исследование.'))
            new_page.layout.addWidget(row(button('Мои проекты', lambda: self.navigate('projects')),
                                         button('Создать исследование', lambda: self.guard(self.create_project), True)))
            new_page.layout.addStretch()
        elif key in PLANNED:
            new_page = Planned(self, TITLES[key])
        else:
            new_page = PAGES[key](self)
        old = self.scroll.takeWidget()
        if old:
            old.deleteLater()
        self.page = new_page
        self.page_key = key
        self.scroll.setWidget(new_page)
        self.breadcrumb.setText((self.project.rows('project')[0]['title'] if self.project else 'Рабочее пространство') + '  /  ' + TITLES[key])
        self.breadcrumb.setToolTip(self.breadcrumb.text())
        self.navigation.refresh_icons(self.colors, key)
        if key != 'editor':
            self.saved_label.setText('✓ Сохранено локально' if self.project else '● На этом Mac')
        return True

    def refresh(self):
        self.update_current_summary()
        self._navigate(self.page_key, force=True)

    def update_current_summary(self):
        if self.project:
            record = project_summary(self.project)
            self.catalog = [record] + [r for r in self.catalog if r['path'] != record['path']]

    def refresh_catalog(self):
        paths = list(self.settings.data['projects'])
        def done(records):
            self.catalog = records
            if self.page_key in ('overview', 'projects'):
                self._navigate(self.page_key, force=True)
        self.run_job('Чтение каталога проектов…', lambda: catalog(paths), done)

    def adopt(self, project):
        previous = self.project
        self.project = project
        if previous:
            previous.close()
        try:
            self.settings.remember(project.path)
        except OSError as exc:
            self.error('Проект открыт, но каталог не сохранён: ' + str(exc))
        self.update_current_summary()
        self.setWindowTitle(project.rows('project')[0]['title'] + ' — ScienceStudio AI')

    def open_project(self, path=None, navigate=True, after_open=None):
        if not self.can_leave():
            return False
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, 'Открыть проект', '', 'Базы SQLite (*.sqlite *.db *.bak);;Все файлы (*)')
        if not path:
            return False
        if Project.schema_version(path) == 1:
            def migrate():
                with Project(path):
                    pass
                return path
            def migrated(result):
                self.adopt(Project(result))
                self._navigate('editor' if navigate else self.page_key, force=True)
                if after_open:
                    after_open()
            self.run_job('Подготовка копии и миграция проекта v0.1…', migrate, migrated)
            return True
        project = Project(path)
        self.adopt(project)
        if navigate:
            self._navigate('editor', force=True)
        if after_open:
            after_open()
        return True

    def project_form(self, values=None):
        return FormDialog(self, 'Научный проект', [
            ('title', 'Название *', ''), ('topic', 'Тема исследования *', 'text'),
            ('work_label', 'Тип работы', list(WORK_LABELS)), ('author', 'Автор *', ''),
            ('organization', 'Организация', ''), ('goals', 'Цель исследования', 'text'),
            ('tasks', 'Задачи исследования', 'text'), ('description', 'Описание', 'text')], values,
            'Выбор типа не подтверждает соответствие требованиям ВАК, РИНЦ или ГОСТ. Поля со звёздочкой обязательны.')

    def create_project(self):
        if not self.can_leave():
            return
        dialog = self.project_form()
        while dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.values()
            if not self.guard(lambda: all(required(data[k]) for k in ('title', 'topic', 'author'))):
                continue
            path, _ = QFileDialog.getSaveFileName(self, 'Сохранить новый проект', 'Исследование.sqlite', 'Проект SQLite (*.sqlite)')
            if not path:
                return
            def create():
                project = Project.create(path, data['title'], data['topic'], WORK_LABELS[data['work_label']], data['author'])
                try:
                    with project.transaction():
                        project.update(goals=data['goals'], tasks=data['tasks'])
                        project.set_metadata('project', project.rows('project')[0]['id'],
                                             {k: data[k] for k in ('work_label', 'organization', 'description')})
                        for title in section_template(WORK_LABELS[data['work_label']]):
                            project.section(title, '')
                except Exception:
                    project.close()
                    raise
                self.adopt(project)
                self._navigate('editor', force=True)
                return True
            if self.guard(create):
                break

    def edit_project(self):
        project = self.require_project()
        values = project.rows('project')[0]
        values.update(project.metadata('project', values['id']))
        if 'work_label' not in values:
            values['work_label'] = next((k for k, v in WORK_LABELS.items() if v == values['work_type']), 'Другой тип')
        dialog = self.project_form(values)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            def save():
                data = dialog.values()
                with project.transaction():
                    project.update(**{k: data[k] for k in ('title', 'topic', 'author', 'goals', 'tasks')}, work_type=WORK_LABELS[data['work_label']])
                    project.set_metadata('project', values['id'], {k: data[k] for k in ('work_label', 'organization', 'description')})
                self.setWindowTitle(data['title'] + ' — ScienceStudio AI')
                self.refresh()
                return True
            if self.guard(save):
                break

    def save_current(self):
        if not self.busy and self.page_key == 'editor' and hasattr(self.page, 'save'):
            self.page.save()

    def run_job(self, title, work, done=None):
        if self.busy:
            raise StudioError('Дождитесь завершения текущей операции.')
        self.busy = True
        self.root.setEnabled(False)
        self.progress.show()
        self.statusBar().showMessage(title)
        job = Job(work)
        self.jobs.add(job)
        def finish():
            self.busy = False
            self.root.setEnabled(True)
            self.progress.hide()
            self.jobs.discard(job)
        def success(result):
            finish()
            self.statusBar().showMessage('Операция завершена · Данные сохранены локально')
            if done:
                self.guard(lambda: done(result))
        def failure(text):
            finish()
            self.statusBar().showMessage('Операция не выполнена')
            self.error(text)
        job.signals.done.connect(success)
        job.signals.failed.connect(failure)
        self.pool.start(job)

    def project_job(self, title, action, refresh=False):
        path = str(self.require_project().path)
        def work():
            with Project(path) as project:
                return action(project)
        def done(result):
            if refresh:
                self.refresh()
            self.message('Результат операции', result or 'Операция завершена. Создана новая версия.')
        self.run_job(title, work, done)

    def verify(self):
        self.project_job('Проверка базы и SHA-256…', lambda p: p.integrity())

    def backup(self):
        project = self.require_project()
        directory = self.settings.data['backup_dir']
        path, _ = QFileDialog.getSaveFileName(self, 'Новая резервная копия', str(Path(directory) / (project.path.stem + '-копия.sqlite')), 'База SQLite (*.sqlite)')
        if path:
            self.project_job('Создание и проверка копии…', lambda p: p.backup(path))

    def verify_backup(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Проверить резервную копию')
        if path:
            self.run_job('Проверка резервной копии…', lambda: Project.verify_file(path),
                         lambda result: self.message('Проверка копии', result))

    def restore_backup(self):
        if not self.can_leave():
            return
        source, _ = QFileDialog.getOpenFileName(self, 'Выберите резервную копию')
        if not source:
            return
        if not self.confirm('Восстановление проекта', 'Копия будет восстановлена в новый файл. Открытый проект будет закрыт после успешного восстановления. Существующие файлы не перезаписываются. Продолжить?'):
            return
        destination, _ = QFileDialog.getSaveFileName(self, 'Новый файл восстановленного проекта', 'Восстановленное исследование.sqlite')
        if destination:
            def restored(path):
                self.adopt(Project(path))
                self._navigate('editor', force=True)
            self.run_job('Восстановление и проверка проекта…', lambda: Project.restore(source, destination),
                         restored)

    def claim_status(self, claim):
        return self.project.review_display(claim)['status']

    def apply_theme(self):
        theme = self.settings.data['theme']
        dark = theme == 'Тёмная' or (theme == 'Системная' and QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark)
        self.colors = DARK if dark else LIGHT
        QApplication.instance().setStyleSheet(stylesheet(self.colors, self.settings.data['font_size']))
        self.navigation.refresh_icons(self.colors, self.page_key)

    def set_theme(self, value):
        self.settings.data['theme'] = value
        self.settings.save()
        self.apply_theme()

    def toggle_theme(self):
        self.set_theme('Светлая' if self.colors == DARK else 'Тёмная')
        if self.page_key == 'settings':
            self.refresh()

    def set_font(self, value):
        self.settings.data['font_size'] = value
        self.settings.save()
        self.apply_theme()

    def collapse(self, value):
        self.settings.data['collapsed'] = value
        self.settings.save()
        self.navigation.set_collapsed(value)

    def show_licenses(self):
        path = Path(__file__).resolve().parents[2] / 'THIRD_PARTY_LICENSES.md'
        show_text(self, 'Лицензии компонентов', path.read_text(encoding='utf-8'))

    def closeEvent(self, event):
        if not self.can_leave():
            event.ignore()
            return
        if self.project:
            self.project.close()
            self.project = None
        event.accept()

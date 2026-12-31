"""Регрессии v0.2.1: совместимость, дополнительные поля, порядок и настройки."""
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from sciencestudio.core import Project, StudioError
from sciencestudio.ui.state import Settings, catalog, section_template, WORK_LABELS

ROOT = Path(__file__).resolve().parents[1]


class RedesignCoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.p = Project.create(self.root / 'Тест с пробелами.sqlite', 'Исследование', 'Тема', 'статья', 'Автор')

    def tearDown(self):
        self.p.close()
        self.temp.cleanup()

    def test_v020_open_preserves_bytes_and_legacy_reads_extension(self):
        spec = importlib.util.spec_from_file_location('v020', ROOT / 'tests/fixtures/legacy_v2.py')
        legacy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(legacy)
        path = self.root / 'Версия 0.2.0.sqlite'
        with legacy.Project.create(path, 'Старый', 'Тема', 'обзор', 'Автор') as old:
            old.section('Введение', 'Текст с абзацами\n\nи символами αβ')
            before = old.draft()
        raw = path.read_bytes()
        with Project(path) as current:
            self.assertEqual(current.draft(), before)
        self.assertEqual(raw, path.read_bytes())
        with Project(path) as current:
            current.set_metadata('project', current.rows('project')[0]['id'], {'organization': 'Организация'})
        with legacy.Project(path) as old:
            self.assertEqual(old.rows('sections'), before['sections'])
            old.section('Введение', 'Правка старым интерфейсом', before['sections'][0]['id'])
            old.integrity()

    def test_metadata_history_backup_restore(self):
        pid = self.p.rows('project')[0]['id']
        self.p.set_metadata('project', pid, {'organization': 'НИИ', 'description': 'Описание'})
        version = self.p.rows('versions')[-1]['id']
        self.p.set_metadata('project', pid, {'organization': 'Другое'})
        count = len(self.p.rows('versions'))
        self.p.restore_version(version)
        self.assertEqual(self.p.metadata('project', pid)['organization'], 'НИИ')
        self.assertEqual(len(self.p.rows('versions')), count + 1)
        backup = self.root / 'Резервная копия.sqlite'
        self.p.backup(backup)
        destination = self.root / 'Восстановлен.sqlite'
        Project.restore(backup, destination)
        with Project(destination) as restored:
            self.assertEqual(restored.draft(), self.p.draft())
        self.p.restore_version(1)
        self.assertEqual(self.p.metadata('project', pid), {})

    def test_reorder_atomic_and_review_retained(self):
        a = self.p.section('А', 'Текст')
        b = self.p.section('Б', '')
        source = self.p.add_source('Источник', ['Автор'])
        c = self.p.add_claim('Тезис', a)
        self.p.link(c, source, 'с. 1')
        self.p.review_detailed(c, 'Подтверждено вручную', 'Проверяющий: Автор')
        self.p.reorder_sections([b, a])
        self.assertEqual([s['id'] for s in self.p.rows('sections')], [b, a])
        self.assertEqual(self.p.review_display(self.p.rows('claims')[0])['status'], 'Подтверждено вручную')
        with self.assertRaises(StudioError):
            self.p.reorder_sections([a, a])
        self.assertEqual([s['id'] for s in self.p.rows('sections')], [b, a])
        self.p.section('А', 'Изменённый текст', a)
        self.assertEqual(self.p.review_display(self.p.rows('claims')[0])['status'], 'Проверка устарела')
        self.assertFalse(self.p.review_state(c)['manual_confirmed'])

    def test_review_statuses_source_and_fragment_changes(self):
        source = self.p.add_source('Источник', ['Автор'])
        c = self.p.add_claim('Тезис')
        self.p.link(c, source, 'с. 1')
        for status in ['Не проверено', 'Требуется уточнение', 'Подтверждено вручную', 'Обнаружен конфликт', 'Проверка устарела']:
            self.p.review_detailed(c, status, 'Комментарий пользователя')
            self.assertEqual(self.p.review_display(self.p.rows('claims')[0])['status'], status)
        self.p.review_detailed(c, 'Подтверждено вручную', 'Комментарий')
        self.p.edit_source(source, 'Правка источника', ['Автор'])
        self.assertEqual(self.p.review_display(self.p.rows('claims')[0])['status'], 'Проверка устарела')
        self.p.review_detailed(c, 'Подтверждено вручную', 'Новая проверка')
        self.p.link(c, source, 'с. 2')
        self.assertEqual(self.p.review_display(self.p.rows('claims')[0])['status'], 'Проверка устарела')

    def test_history_pagination_and_snapshot(self):
        for number in range(102):
            self.p.update(title=f'Редакция {number}')
        first, total = self.p.history_page()
        second, _ = self.p.history_page(100)
        self.assertEqual(total, 103)
        self.assertEqual(len(first), 100)
        self.assertEqual(len(second), 3)
        self.assertFalse({v['id'] for v in first} & {v['id'] for v in second})
        self.assertNotIn('draft', first[0])
        self.assertEqual(json.loads(self.p.version_snapshot(1)['draft'])['project'][0]['title'], 'Исследование')

    def test_nested_transaction_rolls_back_data_and_history(self):
        before = self.p.draft()
        versions = self.p.rows('versions')
        with self.assertRaises(RuntimeError):
            with self.p.transaction():
                sid = self.p.add_source('Источник', ['Автор'])
                self.p.set_metadata('source', sid, {'publisher': 'Журнал'})
                raise RuntimeError('Синтетическая ошибка')
        self.assertEqual(self.p.draft(), before)
        self.assertEqual(self.p.rows('versions'), versions)

    def test_legacy_review_overrides_outdated_detailed_review(self):
        s = self.p.add_source('Источник', ['Автор'])
        c = self.p.add_claim('Тезис')
        self.p.link(c, s, 'с. 1')
        self.p.review_detailed(c, 'Подтверждено вручную', 'Первое решение')
        self.p.set_metadata('source', s, {'publisher': 'Правка журнала'})
        self.assertFalse(self.p.review_state(c)['manual_confirmed'])
        self.assertEqual(self.p.review_display(self.p.rows('claims')[0])['status'], 'Проверка устарела')
        self.p.review(c, True, 'Повторная проверка через CLI')
        self.assertEqual(self.p.review_display(self.p.rows('claims')[0])['status'], 'Подтверждено вручную')

    def test_material_dates_and_readonly_backup_verification(self):
        (self.root / 'Данные.txt').write_text('Тест', encoding='utf-8')
        mid = self.p.add_material(self.root, 'Данные.txt')
        self.assertEqual(self.p.material_dates()[mid], self.p.rows('versions')[-1]['created'])
        original = self.p.path.read_bytes()
        self.assertIn('подтверждена', Project.verify_file(self.p.path))
        self.assertEqual(self.p.path.read_bytes(), original)
        self.p.export_material(mid, self.root, 'Копия.txt')
        self.assertEqual((self.root / 'Копия.txt').read_bytes(), (self.root / 'Данные.txt').read_bytes())

    def test_catalog_real_counts_and_missing_path(self):
        self.p.section('Введение', '')
        self.p.add_source('Источник', ['Автор'])
        records = catalog([str(self.p.path), str(self.root / 'Нет.sqlite')])
        self.assertEqual(records[0]['sources'], 1)
        self.assertEqual(records[0]['drafts'], 1)
        self.assertEqual(records[0]['materials'], 0)
        self.assertEqual(records[1]['status'], 'Недоступен')

    def test_settings_persist_theme_and_unicode_paths(self):
        path = self.root / 'Настройки приложения/settings.json'
        settings = Settings(path)
        self.assertEqual(settings.data['theme'], 'Тёмная')
        settings.data.update(theme='Светлая', collapsed=True, editor_size=20)
        settings.remember(self.p.path)
        loaded = Settings(path)
        self.assertEqual(loaded.data, settings.data)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        path.write_text('{сломано', encoding='utf-8')
        self.assertTrue(Settings(path).warning)

    def test_templates_have_no_generated_content(self):
        self.assertNotEqual(section_template('статья'), section_template('обзор'))
        self.assertEqual(len(WORK_LABELS), 9)

    def test_no_network_libraries_in_application(self):
        forbidden = {'requests', 'httpx', 'urllib', 'socket', 'http', 'webbrowser', 'QtNetwork', 'QtWebEngineWidgets'}
        for path in (ROOT / 'sciencestudio').rglob('*.py'):
            if path.name == 'http_client.py' and path.parent.name == 'research':
                continue
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [n.name for n in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or ''] + [n.name for n in node.names]
                else:
                    continue
                self.assertFalse(any(part in forbidden for name in names for part in name.split('.')), str(path))

    def test_backup_manifest(self):
        base = ROOT / 'backups/v0.2.0'
        if not base.exists():
            self.skipTest('Историческая копия не включается в независимый аудит')
        manifest = json.loads((base / 'MANIFEST.json').read_text())
        for name, sha in manifest.items():
            self.assertEqual(hashlib.sha256((base / name).read_bytes()).hexdigest(), sha, name)
        self.assertFalse(list(base.rglob('*.sqlite')))


QT_AVAILABLE = importlib.util.find_spec('PySide6') is not None


@unittest.skipUnless(QT_AVAILABLE, 'PySide6 не установлен: Qt/offscreen проверки не выполнены')
class QtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from sciencestudio.ui.main_window import MainWindow
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.window = MainWindow(Settings(self.root / 'settings.json'))
        self.window.show()
        self.pump()

    def pump(self):
        from PySide6.QtTest import QTest
        for _ in range(100):
            self.app.processEvents()
            if not self.window.busy:
                return
            QTest.qWait(10)
        self.fail('Фоновая операция не завершилась')

    def tearDown(self):
        if getattr(self.window.page, 'dirty', lambda: False)():
            self.window.page.save()
        self.window.close()
        self.app.processEvents()
        self.temp.cleanup()

    def make_project(self):
        p = Project.create(self.root / 'Русский проект.sqlite', 'Тест Qt', 'Тема', 'статья', 'Автор')
        p.section('Введение', 'Текст')
        p.section('Методы', '')
        self.window.adopt(p)
        self.window.navigate('editor')

    def test_all_pages_themes_resize_settings(self):
        from sciencestudio.ui.navigation import TITLES
        self.make_project()
        for theme in ('Тёмная', 'Светлая', 'Системная'):
            self.window.set_theme(theme)
            for key in TITLES:
                self.assertTrue(self.window.navigate(key), key)
                self.pump()
                self.window.resize(1050, 700)
                self.app.processEvents()
                self.window.resize(1440, 900)
                self.app.processEvents()
        self.window.collapse(True)
        self.assertEqual(self.window.navigation.width(), 64)
        self.assertTrue(Settings(self.root / 'settings.json').data['collapsed'])
        self.assertEqual(Settings(self.root / 'settings.json').data['theme'], 'Системная')

    def test_editor_save_find_reorder_reopen(self):
        self.make_project()
        editor = self.window.page
        editor.text.setPlainText('Новый текст\n\nБез потери абзацев αβ')
        editor.title.setText('Новое введение')
        self.assertTrue(editor.dirty())
        editor.save()
        self.assertFalse(editor.dirty())
        editor.search.setText('абзацев')
        editor.find()
        self.assertEqual(editor.text.textCursor().selectedText(), 'абзацев')
        editor.move(1)
        self.assertEqual(self.window.project.rows('sections')[1]['title'], 'Новое введение')
        self.window.open_project(str(self.window.project.path))
        self.window.page.sections.setCurrentRow(1)
        self.assertIn('αβ', self.window.page.text.toPlainText())

    def test_table_sort_keeps_identity(self):
        from sciencestudio.ui.components import DataTable
        from PySide6.QtCore import Qt
        table = DataTable(['Имя'], [{'id': 1, 'name': 'Б'}, {'id': 2, 'name': 'А'}], lambda r: [r['name']])
        table.table.sortItems(0, Qt.SortOrder.AscendingOrder)
        table.table.selectRow(0)
        self.assertEqual(table.selected()['id'], 2)
        table.search.setText('Б')
        self.assertTrue(table.table.isRowHidden(0))

    def test_create_project_dialog_and_metadata(self):
        from PySide6.QtWidgets import QDialog
        def submit(dialog):
            for key, value in {'title': 'Новое исследование', 'topic': 'Тема', 'author': 'Автор',
                               'organization': 'Институт', 'description': 'Описание', 'goals': 'Цель', 'tasks': 'Задача'}.items():
                widget = dialog.inputs[key]
                if hasattr(widget, 'setPlainText'):
                    widget.setPlainText(value)
                else:
                    widget.setText(value)
            dialog.inputs['work_label'].setCurrentText('Научный обзор')
            return QDialog.DialogCode.Accepted
        path = str(self.root / 'Создан через форму.sqlite')
        with patch('sciencestudio.ui.dialogs.FormDialog.exec', submit), patch('sciencestudio.ui.main_window.QFileDialog.getSaveFileName', return_value=(path, '')):
            self.window.create_project()
        p = self.window.project
        self.assertEqual(p.rows('project')[0]['title'], 'Новое исследование')
        self.assertEqual(p.metadata('project', p.rows('project')[0]['id'])['organization'], 'Институт')
        self.assertEqual([s['title'] for s in p.rows('sections')], section_template('обзор'))
        self.assertTrue(all(s['body'] == '' for s in p.rows('sections')))

    def test_sources_claims_evidence_and_manual_decision_forms(self):
        from PySide6.QtWidgets import QDialog, QPlainTextEdit, QComboBox
        self.make_project()
        def submit(values):
            def exec_dialog(dialog):
                for key, value in values.items():
                    widget = dialog.inputs[key]
                    if isinstance(widget, QPlainTextEdit):
                        widget.setPlainText(value)
                    elif isinstance(widget, QComboBox):
                        widget.setCurrentText(value)
                    else:
                        widget.setText(value)
                return QDialog.DialogCode.Accepted
            return exec_dialog
        self.window.navigate('sources')
        with patch('sciencestudio.ui.dialogs.FormDialog.exec', submit({'title': 'Синтетический источник', 'authors': 'Автор А; Автор Б', 'year': '2026', 'doi': '10.9999/qt', 'publisher': 'Тестовый журнал', 'notes': 'Не реальная публикация'})):
            self.window.page.edit()
        self.assertEqual(len(self.window.project.rows('sources')), 1)
        self.window.navigate('claims')
        with patch('sciencestudio.ui.dialogs.FormDialog.exec', submit({'text': 'Синтетический тезис', 'section_id': 'Введение'})):
            self.window.page.add()
        self.window.page.table.table.selectRow(0)
        with patch('sciencestudio.ui.dialogs.FormDialog.exec', submit({'locator': 'Тестовый фрагмент, с. 1'})):
            self.window.page.link()
        self.window.page.table.table.selectRow(0)
        with patch('sciencestudio.ui.dialogs.FormDialog.exec', submit({'status': 'Подтверждено вручную', 'note': 'Автор: проверка интерфейса'})):
            self.window.page.review()
        self.assertEqual(self.window.claim_status(self.window.project.rows('claims')[0]), 'Подтверждено вручную')
        self.window.navigate('sources')
        source = self.window.project.rows('sources')[0]
        with patch('sciencestudio.ui.dialogs.FormDialog.exec', submit({'title': 'Изменённый источник'})):
            self.window.page.edit(source)
        self.assertEqual(self.window.claim_status(self.window.project.rows('claims')[0]), 'Проверка устарела')

    def test_background_import_export_backup_restore(self):
        self.make_project()
        path = self.root / 'Материал.txt'
        path.write_text('Тест SHA-256', encoding='utf-8')
        self.window.navigate('materials')
        self.pump()
        with patch.object(self.window, 'message'):
            self.window.page.import_files([str(path)])
            self.pump()
        self.assertEqual(len(self.window.project.rows('materials')), 1)
        self.window.page.table.table.selectRow(0)
        exported = self.root / 'Выгруженный оригинал.txt'
        with patch('sciencestudio.ui.pages.research.QFileDialog.getSaveFileName', return_value=(str(exported), '')), patch.object(self.window, 'message'):
            self.window.page.export()
            self.pump()
        self.assertEqual(exported.read_bytes(), path.read_bytes())
        backup = self.root / 'Копия проекта.sqlite'
        self.window.navigate('backup')
        with patch('sciencestudio.ui.main_window.QFileDialog.getSaveFileName', return_value=(str(backup), '')), patch.object(self.window, 'message'):
            self.window.backup()
            self.pump()
        restored = self.root / 'Восстановленный проект.sqlite'
        with patch('sciencestudio.ui.main_window.QFileDialog.getOpenFileName', return_value=(str(backup), '')), patch('sciencestudio.ui.main_window.QFileDialog.getSaveFileName', return_value=(str(restored), '')), patch.object(self.window, 'confirm', return_value=True):
            self.window.restore_backup()
            self.pump()
        self.assertEqual(self.window.project.path, restored)
        self.assertEqual(self.window.project.rows('materials')[0]['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())

    def test_unsaved_navigation_cancel_and_save(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication, QMessageBox
        self.make_project()
        self.window.page.text.setPlainText('Несохранённый текст')
        def click_button(text):
            box = QApplication.activeModalWidget()
            self.assertIsInstance(box, QMessageBox)
            next(b for b in box.buttons() if b.text() == text).click()
        QTimer.singleShot(0, lambda: click_button('Остаться'))
        self.assertFalse(self.window.navigate('sources'))
        self.assertEqual(self.window.page_key, 'editor')
        QTimer.singleShot(0, lambda: click_button('Сохранить'))
        self.assertTrue(self.window.navigate('sources'))
        self.assertEqual(self.window.project.rows('sections')[0]['body'], 'Несохранённый текст')

    def test_drag_drop_local_file_and_reject_remote_url(self):
        from PySide6.QtCore import QMimeData, QUrl, QPoint, QPointF, Qt
        from PySide6.QtGui import QDragEnterEvent, QDropEvent
        self.make_project()
        self.window.navigate('materials')
        self.pump()
        mime = QMimeData()
        mime.setUrls([QUrl('https://example.invalid/document.pdf')])
        remote = QDragEnterEvent(QPoint(20, 20), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        self.window.page.dragEnterEvent(remote)
        self.assertFalse(remote.isAccepted())
        material = self.root / 'Перетаскивание.txt'
        material.write_text('Синтетический материал', encoding='utf-8')
        mime.setUrls([QUrl.fromLocalFile(str(material))])
        event = QDragEnterEvent(QPoint(20, 20), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        self.window.page.dragEnterEvent(event)
        self.assertTrue(event.isAccepted())
        drop = QDropEvent(QPointF(20, 20), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        with patch.object(self.window, 'message'):
            self.window.page.dropEvent(drop)
            self.pump()
        self.assertEqual(self.window.project.rows('materials')[0]['name'], material.name)

    def test_background_history_preview_and_restore(self):
        self.make_project()
        self.window.navigate('history')
        self.pump()
        table = self.window.page.table.table
        table.selectRow(table.rowCount() - 1)
        with patch('sciencestudio.ui.pages.history.show_text') as show:
            self.window.page.show()
            self.pump()
            self.assertIn('Тест Qt', show.call_args.args[2])
        count = len(self.window.project.rows('versions'))
        with patch.object(self.window, 'confirm', return_value=True), patch.object(self.window, 'message'):
            self.window.page.restore()
            self.pump()
        self.assertEqual(self.window.project.rows('sections'), [])
        self.assertEqual(len(self.window.project.rows('versions')), count + 1)

    def test_v01_migration_runs_as_job_and_then_calls_action(self):
        spec = importlib.util.spec_from_file_location('old_for_qt', ROOT / 'tests/fixtures/legacy_v1.py')
        legacy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(legacy)
        path = self.root / 'Проект v01.sqlite'
        with legacy.Project.create(path, 'Старый проект', 'Тема', 'статья', 'Автор') as project:
            project.section('Введение', 'Сохранённый текст')
        called = []
        self.window.open_project(str(path), after_open=lambda: called.append(self.window.project.path))
        self.assertTrue(self.window.busy)
        self.pump()
        self.assertEqual(called, [path])
        self.assertEqual(self.window.project.rows('sections')[0]['body'], 'Сохранённый текст')
        self.assertEqual(Project.schema_version(path), 2)
        self.assertEqual(len(list(self.root.glob('*.bak'))), 1)

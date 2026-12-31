"""Регрессии v0.2; все данные синтетические, файлы создаются во временном каталоге."""
from contextlib import closing
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from sciencestudio.core import Project, StudioError
from sciencestudio.gui import App, Session

ROOT = Path(__file__).resolve().parents[1]
import sys
PYTHON = sys.executable


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.p = Project.create(self.root / 'Научная работа.sqlite', 'Тест', 'Тема', 'статья', 'Синтетический Автор')

    def tearDown(self):
        self.p.close()
        self.temp.cleanup()

    def material(self):
        (self.root / 'Русский файл.txt').write_text('Синтетические данные', encoding='utf-8')
        return self.p.add_material(self.root, 'Русский файл.txt')

    def claim(self):
        source = self.p.add_source('Источник', ['Автор'], 2026, '10.9999/test')
        claim = self.p.add_claim('Утверждение')
        self.p.link(claim, source, 'стр. 1')
        self.p.review(claim, True, 'Автор: прочитан фрагмент')
        return source, claim

    def legacy(self):
        spec = importlib.util.spec_from_file_location('legacy_core', ROOT / 'tests/fixtures/legacy_v1.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        path = self.root / 'Старая база.sqlite'
        with module.Project.create(path, 'Старый проект', 'Тема', 'обзор', 'Автор') as old:
            section = old.section('Введение', 'Старый текст', position=7)
            source = old.add_source('Источник', ['Автор'])
            claim = old.add_claim('Утверждение', section)
            old.link(claim, source, 'стр. 1')
            old.review(claim, True, 'Ручная проверка')
            (self.root / 'Исходник').write_bytes(b'SYNTHETIC')
            old.add_material(self.root, 'Исходник')
            versions = old.rows('versions')
        return path, versions

    def test_launcher_untrusted_directory_and_relative_paths(self):
        (self.root / 'sciencestudio').mkdir()
        (self.root / 'sciencestudio/__init__.py').write_text('raise RuntimeError("ПОДМЕНА")')
        (self.root / 'sciencestudio/__main__.py').write_text('raise RuntimeError("ПОДМЕНА")')
        (self.root / 'sitecustomize.py').write_text('raise RuntimeError("ПОДМЕНА")')
        result = subprocess.run([str(ROOT / 'studio'), 'create', 'Относительный.sqlite', '--title','Тест', '--topic','Тема','--author','Автор'], cwd=self.root, env={**os.environ, 'PYTHONPATH':str(self.root)}, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.root / 'Относительный.sqlite').is_file())

    def test_section_position_preserved_and_explicit(self):
        sid = self.p.section('Раздел', 'Текст', position=9)
        self.p.section('Раздел', 'Правка', sid)
        self.assertEqual(self.p.rows('sections')[0]['position'], 9)
        self.p.section('Раздел', 'Правка', sid, 2)
        self.assertEqual(self.p.rows('sections')[0]['position'], 2)
        with self.assertRaises(StudioError):
            self.p.section('Раздел', 'Текст', sid, 'bad')

    def test_cli_position_preserved(self):
        sid = self.p.section('Раздел', 'Текст', position=12)
        result = subprocess.run([str(ROOT / 'studio'), 'section-save', str(self.p.path), '--id',sid,'--title','Раздел','--text','Правка'], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.p.rows('sections')[0]['position'], 12)

    def test_multiple_fragments(self):
        source, claim = self.claim()
        self.p.link(claim, source, 'стр. 2')
        self.p.link(claim, source, 'стр. 2')
        self.assertEqual([r['locator'] for r in self.p.rows('evidence')], ['стр. 1', 'стр. 2'])
        self.assertFalse(self.p.review_state(claim)['manual_confirmed'])

    def test_material_snapshot_without_blob(self):
        self.material()
        snapshot = json.loads(self.p.rows('versions')[-1]['draft'])
        self.assertEqual(snapshot['materials'], self.p.rows('materials'))
        self.assertNotIn('data', snapshot['materials'][0])
        self.assertEqual(len(self.p.rows('versions')), 2)

    def test_restore_version_keeps_history_and_material_archive(self):
        sid = self.p.section('Раздел', 'До правки')
        mid = self.material()
        old = self.p.rows('versions')[-1]['id']
        expected = self.p.draft()
        self.p.section('Раздел', 'После правки', sid)
        history = self.p.rows('versions')
        self.p.restore_version(1)
        self.assertEqual(self.p.rows('materials'), [])
        self.assertEqual(self.p.rows('sections'), [])
        self.assertEqual(self.p.db.execute('SELECT count(*) FROM materials').fetchone()[0], 1)
        self.p.restore_version(old)
        self.assertEqual(self.p.draft(), expected)
        self.assertEqual(self.p.rows('versions')[:len(history)], history)
        self.assertEqual(len(self.p.rows('versions')), len(history) + 2)
        self.p.export_material(mid, self.root, 'Восстановлен.txt')
        self.assertEqual((self.root / 'Восстановлен.txt').read_bytes(), (self.root / 'Русский файл.txt').read_bytes())

    def test_bad_restore_atomic(self):
        self.claim()
        expected = self.p.draft()
        count = len(self.p.rows('versions'))
        with self.assertRaises(StudioError):
            self.p.restore_version(9999)
        with self.p.db:
            self.p.db.execute("UPDATE versions SET draft=? WHERE id=1", (json.dumps({'project':expected['project'], 'sections':[{'id':'x'}]}),))
        with self.assertRaises(StudioError):
            self.p.restore_version(1)
        self.assertEqual(expected, self.p.draft())
        self.assertEqual(count, len(self.p.rows('versions')))

    def test_edit_source_validation_conflicts_and_reset(self):
        source, claim = self.claim()
        other = self.p.add_source('Другой', ['Автор'], doi='10.9999/other')
        unrelated = self.p.add_claim('Независимое утверждение')
        self.p.link(unrelated, other, 'стр. 3')
        self.p.review(unrelated, True, 'Автор: прочитано')
        before = self.p.draft()
        for change in ({'doi':'10.9999/OTHER'}, {'year':-1}, {'authors':[]}, {'title':' '}, {'doi':'не DOI'}):
            data = {'title':'Источник', 'authors':['Автор'], 'year':2026, 'doi':'10.9999/test', **change}
            with self.assertRaises(StudioError):
                self.p.edit_source(source, **data)
            self.assertEqual(before, self.p.draft())
        self.p.edit_source(source, 'Источник', ['Автор'], 2026, '10.9999/test')
        self.assertTrue(self.p.review_state(claim)['manual_confirmed'])
        self.p.edit_source(source, 'Новое название', ['Автор'], 2026, '10.9999/test')
        self.assertFalse(self.p.review_state(claim)['manual_confirmed'])
        self.assertEqual(self.p.review_state(claim)['manual_note'], '')
        self.assertTrue(self.p.review_state(unrelated)['manual_confirmed'])
        self.assertEqual(len(self.p.rows('sources')), 2)

    def test_manual_is_not_automatic(self):
        _, claim = self.claim()
        self.assertTrue(self.p.review_state(claim)['manual_confirmed'])
        self.assertEqual(self.p.review_state(claim)['automatic_source_check'], 'недоступна')

    def test_export_safe_paths(self):
        mid = self.material()
        (self.root / 'Ссылка').symlink_to(self.root, target_is_directory=True)
        (self.root / 'Файл-ссылка').symlink_to(self.root / 'Русский файл.txt')
        for relative in ('../вне.txt', str(self.root / 'абсолютный.txt'), 'Ссылка/выход.txt', 'Файл-ссылка', 'Русский файл.txt'):
            with self.subTest(relative=relative), self.assertRaises(StudioError):
                self.p.export_material(mid, self.root, relative)
        self.p.export_material(mid, self.root, 'Копия.txt')
        self.assertEqual((self.root / 'Копия.txt').read_bytes(), (self.root / 'Русский файл.txt').read_bytes())
        self.assertEqual((self.root / 'Копия.txt').stat().st_mode & 0o777, 0o600)

    def test_export_corruption_writes_nothing(self):
        mid = self.material()
        with self.p.db:
            self.p.db.execute("UPDATE materials SET sha256='bad'")
        with self.assertRaises(StudioError):
            self.p.export_material(mid, self.root, 'Не создавать')
        self.assertFalse((self.root / 'Не создавать').exists())

    def test_migration_backup_and_data(self):
        path, versions = self.legacy()
        with closing(sqlite3.connect(path)) as original:
            original_dump = list(original.iterdump())
        with Project(path) as migrated:
            self.assertEqual(migrated.db.execute('PRAGMA user_version').fetchone()[0], 2)
            backup = Path(migrated.migration_backup)
            with closing(sqlite3.connect(backup)) as saved:
                self.assertEqual(list(saved.iterdump()), original_dump)
                self.assertEqual(saved.execute('PRAGMA user_version').fetchone()[0], 1)
            self.assertEqual(migrated.rows('versions')[:len(versions)], versions)
            self.assertEqual(len(migrated.rows('materials')), 1)
            evidence = migrated.rows('evidence')[0]
            migrated.link(evidence['claim_id'], evidence['source_id'], 'стр. 2')
            self.assertEqual(len(migrated.rows('evidence')), 2)
            migrated.restore_version(1)
            self.assertEqual(len(migrated.rows('materials')), 1)
            migrated.integrity()
        with Project(path):
            pass
        self.assertEqual(len(list(self.root.glob('*.bak'))), 1)

    def test_migration_failure_rolls_back(self):
        path, versions = self.legacy()
        real_integrity = Project.integrity
        count = 0
        def fail_second(project):
            nonlocal count
            count += 1
            if count == 2:
                raise StudioError('Искусственный сбой проверки после DDL')
            return real_integrity(project)
        with patch.object(Project, 'integrity', fail_second), self.assertRaises(StudioError):
            Project(path)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT count(*) FROM versions').fetchone()[0], len(versions))
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='active_materials'").fetchone())
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        self.assertEqual(len(list(self.root.glob('*.bak'))), 1)

    def test_restore_legacy_backup_does_not_modify_original(self):
        path, _ = self.legacy()
        data = path.read_bytes()
        destination = self.root / 'Из копии.sqlite'
        Project.restore(path, destination)
        self.assertEqual(path.read_bytes(), data)
        with Project(destination) as restored:
            restored.integrity()
            self.assertEqual(len(restored.rows('materials')), 1)

    def test_backup_retains_old_material_versions(self):
        self.material()
        version = self.p.rows('versions')[-1]['id']
        self.p.restore_version(1)
        backup = self.root / 'Резерв.sqlite'
        self.p.backup(backup)
        with Project(backup) as p:
            self.assertEqual(p.rows('materials'), [])
            p.restore_version(version)
            self.assertEqual(len(p.rows('materials')), 1)
            p.integrity()

    def test_new_cli_commands(self):
        source, claim = self.claim()
        material = self.material()
        old_version = self.p.rows('versions')[-1]['id']
        def call(*args):
            result = subprocess.run([str(ROOT / 'studio'), *args], cwd=self.root, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        db = str(self.p.path)
        call('source-edit', db, '--id', source, '--title', 'Правка', '--author', 'Автор', '--doi', '10.9999/test')
        state = call('claim-state', db, '--claim', claim)
        self.assertFalse(state['manual_confirmed'])
        self.assertEqual(state['automatic_source_check'], 'недоступна')
        call('material-export', db, '--id', material, '--root', str(self.root), '--file', 'Выгрузка CLI.txt')
        self.assertTrue((self.root / 'Выгрузка CLI.txt').exists())
        call('version-restore', db, str(old_version))
        self.assertEqual(self.p.rows('sources')[0]['title'], 'Источник')

    def test_gui_session_create_open_and_failed_switch(self):
        session = Session()
        try:
            path = self.root / 'Проект интерфейса.sqlite'
            session.create(path, title='Название', topic='Тема', work_type='отчёт', author='Автор')
            session.project.update(goals='Цель', tasks='Задача')
            session.open(path)
            self.assertEqual(session.project.rows('project')[0]['goals'], 'Цель')
            with self.assertRaises(StudioError):
                session.open(self.root / 'Нет.sqlite')
            self.assertEqual(session.project.path, path)
            self.assertEqual(session.recent, [str(path)])
        finally:
            session.close()

    def test_gui_unsaved_cancel_discard_save(self):
        app = App.__new__(App)
        app.root = None
        app.get_form = lambda: {'body':'Новый текст'}
        app.saved_form = {'body':'Старый текст'}
        with patch('sciencestudio.gui.messagebox.askyesnocancel', return_value=None):
            self.assertFalse(app.leave())
        with patch('sciencestudio.gui.messagebox.askyesnocancel', return_value=False):
            self.assertTrue(app.leave())
        with patch('sciencestudio.gui.messagebox.askyesnocancel', return_value=True), patch.object(app, 'save_current', return_value=False):
            self.assertFalse(app.leave())
        with patch('sciencestudio.gui.messagebox.askyesnocancel', return_value=True), patch.object(app, 'save_current', return_value=True):
            self.assertTrue(app.leave())


@unittest.skipUnless(os.environ.get('SCIENCESTUDIO_GUI_TEST') == '1', 'Оконный тест запускается вручную вне песочницы: SCIENCESTUDIO_GUI_TEST=1')
class WindowTests(unittest.TestCase):
    def test_real_widgets_create_open_theme_and_pages(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        app = App(root)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp).resolve() / 'Проект окна.sqlite'
                app.page = app.pages[1]
                app.render()
                def fill(parent):
                    entries = []
                    for child in parent.winfo_children():
                        if isinstance(child, __import__('tkinter.ttk', fromlist=['Entry']).Entry):
                            entries.append(child)
                        entries.extend(fill(child))
                    return entries
                entries = fill(app.content)
                # Тип работы — Combobox (наследник Entry), его значение уже задано.
                for entry, value in zip(entries, ('Название','Тема','статья','Автор','Цель','Задача')):
                    if entry.winfo_class() != 'TCombobox':
                        entry.insert(0, value)
                with patch('sciencestudio.gui.filedialog.asksaveasfilename', return_value=str(path)):
                    self.assertTrue(app.save_current())
                app.open_project(str(path))
                self.assertEqual(app.project.rows('project')[0]['title'], 'Название')
                for theme in ('Светлая','Тёмная'):
                    app.theme.set(theme)
                    app.apply_theme()
                    for page in app.pages:
                        app.page = page
                        app.render()
                        root.update_idletasks()
                app.page = app.pages[2]
                app.edit_section(None)
                root.update_idletasks()
        finally:
            app.session.close()
            root.destroy()

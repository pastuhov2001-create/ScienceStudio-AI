"""Все названия, авторы, DOI и утверждения здесь — СИНТЕТИЧЕСКИЕ тестовые данные."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from uuid import UUID

from sciencestudio.core import Project, StudioError, normalize
from sciencestudio.interfaces import MODULES, get_adapter


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        # macOS /var — системный symlink, тест выбирает реальный разрешённый корень.
        self.root = Path(self.tmp.name).resolve()
        self.path = self.root / 'Проект.sqlite'
        self.p = Project.create(self.path, 'СИНТЕТИЧЕСКИЙ проект', 'Тестовая тема', 'статья', 'Тестовый Автор')

    def tearDown(self):
        self.p.close()
        self.tmp.cleanup()

    def source(self, **kwargs):
        return self.p.add_source(kwargs.get('title', 'СИНТЕТИЧЕСКИЙ источник'), ['Тестовый Автор'],
                                 kwargs.get('year', 2026), kwargs.get('doi', '10.9999/synthetic-test'))

    def test_create(self):
        row = self.p.rows('project')[0]
        UUID(row['id'])
        self.assertEqual(row['topic'], 'Тестовая тема')
        with self.assertRaises(StudioError):
            Project.create(self.path, 'x', 'y', 'статья', 'z')
        with Project.create(self.root / 'second.sqlite', 'x', 'y', 'обзор', 'z') as second:
            self.assertNotEqual(row['id'], second.rows('project')[0]['id'])

    def test_reopen(self):
        self.p.update(goals='Цель', tasks='Задача 1\nЗадача 2', structure='Введение → Выводы', author='Автор, организация')
        self.p.section('Введение', 'Тестовый текст')
        expected = self.p.draft()
        with Project(self.path) as reopened:
            self.assertEqual(reopened.draft(), expected)

    def test_source(self):
        sid = self.source()
        self.assertEqual(self.p.rows('sources')[0]['id'], sid)
        self.assertEqual(json.loads(self.p.rows('sources')[0]['authors']), ['Тестовый Автор'])
        self.p.add_source('СИНТЕТИЧЕСКИЙ без DOI', ['Автор'], url='https://example.invalid/test')
        self.assertEqual(len(self.p.rows('sources')), 2)

    def test_unicode(self):
        original = 'Е\u0308лка и исследование'
        self.p.add_source(original, ['Синтетический Автор'])
        row = self.p.rows('sources')[0]
        self.assertEqual(row['title'], original)
        self.assertEqual(row['title_key'], 'ёлка и исследование')
        self.assertNotEqual(normalize('ёлка'), normalize('елка'))
        self.assertNotEqual(normalize('Наука'), normalize('Физика'))

    def test_doi_conflict(self):
        self.source()
        count = len(self.p.rows('versions'))
        with self.assertRaisesRegex(StudioError, 'Конфликт DOI'):
            self.source(title='ДРУГОЙ СИНТЕТИЧЕСКИЙ источник', doi='https://doi.org/10.9999/SYNTHETIC-TEST')
        with self.assertRaisesRegex(StudioError, 'Конфликт DOI'):
            self.source(year=2025)
        with self.assertRaisesRegex(StudioError, 'уже существует'):
            self.source()
        self.assertEqual(len(self.p.rows('sources')), 1)
        self.assertEqual(len(self.p.rows('versions')), count)

    def test_material_integrity(self):
        data = 'СИНТЕТИЧЕСКИЙ файл; $(touch NEVER_EXECUTE)'.encode()
        (self.root / 'данные.txt').write_bytes(data)
        self.p.add_material(self.root, 'данные.txt')
        (self.root / 'данные.txt').unlink()
        self.assertIn('подтверждена', self.p.integrity())
        self.assertEqual(self.p.rows('materials')[0]['sha256'], hashlib.sha256(data).hexdigest())
        with self.p.db:
            self.p.db.execute("UPDATE materials SET data=x'00'")
        with self.assertRaisesRegex(StudioError, 'целостность материала'):
            self.p.integrity()

    def test_scope(self):
        (self.root / 'allowed').mkdir()
        (self.root / 'outside.txt').write_text('СИНТЕТИЧЕСКИЙ секрет')
        (self.root / 'allowed' / 'escape').symlink_to(self.root / 'outside.txt')
        (self.root / 'allowed' / 'dir').symlink_to(self.root, target_is_directory=True)
        for relative in ('../outside.txt', str(self.root / 'outside.txt'), 'escape', 'dir/outside.txt'):
            with self.subTest(relative=relative), self.assertRaises(StudioError):
                self.p.add_material(self.root / 'allowed', relative)
        self.assertEqual(self.p.rows('materials'), [])

    def test_claim_link_and_review(self):
        section = self.p.section('Синтетический раздел', 'Синтетическое содержание')
        claim = self.p.add_claim('СИНТЕТИЧЕСКОЕ утверждение, не научный результат', section)
        with self.assertRaises(StudioError): self.p.review(claim, True, 'Тестовая проверка')
        self.p.link(claim, self.source(), 'СИНТЕТИЧЕСКАЯ страница 1')
        self.assertEqual(self.p.rows('claims')[0]['status'], 'не проверено')
        self.p.review(claim, True, 'Тестовый Автор: синтетическая ручная проверка')
        self.assertEqual(self.p.rows('claims')[0]['status'], 'проверено')
        self.p.section('Раздел', 'Изменённый текст', section)
        self.assertEqual(self.p.rows('claims')[0]['status'], 'не проверено')

    def test_missing_links(self):
        claim = self.p.add_claim('Синтетический тезис')
        with self.assertRaises(StudioError): self.p.link(claim, 'missing', 'стр. 1')
        self.assertEqual(self.p.rows('evidence'), [])

    def test_versions(self):
        section = self.p.section('Раздел', 'Первая версия')
        self.p.section('Раздел', 'Вторая версия', section)
        versions = self.p.rows('versions')
        self.assertEqual(len(versions), 3)
        self.assertEqual(json.loads(versions[1]['draft'])['sections'][0]['body'], 'Первая версия')
        self.assertEqual(json.loads(versions[2]['draft'])['sections'][0]['body'], 'Вторая версия')

    def test_backup_restore(self):
        self.source()
        self.p.section('Раздел', 'Синтетический текст')
        (self.root / 'материал').write_bytes(b'SYNTHETIC')
        self.p.add_material(self.root, 'материал')
        backup = self.root / 'backup.sqlite'
        restored = self.root / 'restored.sqlite'
        self.p.backup(backup)
        self.p.update(title='После резервирования')
        Project.restore(backup, restored)
        with Project(restored) as p:
            self.assertEqual(p.rows('project')[0]['title'], 'СИНТЕТИЧЕСКИЙ проект')
            self.assertEqual(p.rows('materials'), self.p.rows('materials'))
            self.assertEqual(len(p.rows('versions')), len(self.p.rows('versions')) - 1)
            p.integrity()
        with self.assertRaises(StudioError): self.p.backup(backup)
        with self.assertRaises(StudioError): Project.restore(backup, self.path)

    def test_corrupt_backup(self):
        (self.root / 'file').write_bytes(b'SYNTHETIC')
        self.p.add_material(self.root, 'file')
        self.p.db.execute("UPDATE materials SET sha256='bad'")
        self.p.db.commit()
        target = self.root / 'bad.sqlite'
        with self.assertRaises(StudioError): self.p.backup(target)
        self.assertFalse(target.exists())

    def test_validation(self):
        with self.assertRaises(StudioError): self.p.update(title=' ')
        with self.assertRaises(StudioError): self.source(doi='bad')
        with self.assertRaises(StudioError): self.source(year=-1)
        with self.assertRaises(StudioError): self.p.add_source('x', [])
        self.assertEqual(self.p.rows('sources'), [])

    def test_future_modules(self):
        for name in MODULES:
            with self.assertRaisesRegex(StudioError, 'не реализован'): get_adapter(name)


class CLITests(unittest.TestCase):
    def test_cli_flow(self):
        launcher = str(Path(__file__).resolve().parents[1] / 'studio')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            db = str(root / 'CLI проект.sqlite')
            def call(*args, success=True):
                result = subprocess.run([launcher, *args], cwd=root, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
                return json.loads(result.stdout) if success else result.stderr
            call('create', db, '--title', 'СИНТЕТИЧЕСКИЙ CLI', '--topic', 'Тест', '--author', 'Тестовый Автор')
            call('update', db, '--goals', 'Цель', '--work-type', 'обзор')
            sec = call('section-save', db, '--title', 'Введение', '--text', 'Черновик')['id']
            call('section-save', db, '--id', sec, '--title', 'Введение', '--text', 'Правка')
            source = call('source-add', db, '--title', 'СИНТЕТИЧЕСКИЙ источник', '--author', 'Автор')['id']
            claim = call('claim-add', db, '--text', 'СИНТЕТИЧЕСКИЙ тезис', '--section', sec)['id']
            call('claim-link', db, '--claim', claim, '--source', source, '--locator', 'Тестовый фрагмент')
            call('claim-review', db, '--claim', claim, '--status', 'проверено', '--note', 'Синтетическая проверка')
            (root / 'вход.txt').write_text('СИНТЕТИЧЕСКИЙ материал')
            call('material-add', db, '--root', str(root), '--file', 'вход.txt')
            call('verify', db)
            self.assertEqual(call('show', db)['project'][0]['goals'], 'Цель')
            self.assertEqual(len(call('list', db, 'materials')), 1)
            self.assertEqual(call('version-show', db, '1')['sections'], [])
            call('backup', db, str(root / 'backup.sqlite'))
            call('restore', str(root / 'backup.sqlite'), str(root / 'restored.sqlite'))
            self.assertEqual(call('show', db), call('show', str(root / 'restored.sqlite')))
            self.assertIn('Ошибка:', call('create', success=False))
            self.assertIn('Ошибка:', call('show', str(root / 'missing.sqlite'), success=False))
            self.assertFalse((root / 'missing.sqlite').exists())
            self.assertTrue(all(v == 'не реализовано' for v in call('modules').values()))


if __name__ == '__main__':
    unittest.main()

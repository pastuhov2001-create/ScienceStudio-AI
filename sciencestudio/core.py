"""Локальное транзакционное ядро. Только стандартная библиотека."""
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import unicodedata
from uuid import uuid4
from datetime import datetime, timezone
from contextlib import contextmanager


class StudioError(Exception):
    """Ошибка, пригодная для показа пользователю."""


def normalize(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


def required(value):
    if not isinstance(value, str) or not value.strip():
        raise StudioError('Обязательное текстовое поле не может быть пустым.')
    return value


def uid():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc).isoformat()


def canonical_doi(value):
    value = normalize(value)
    value = re.sub(r'^(https?://(dx\.)?doi\.org/|doi:\s*)', '', value)
    if not re.fullmatch(r'10\.\d{4,9}/\S+', value):
        raise StudioError('Некорректный формат DOI.')
    return value


SCHEMA = '''
PRAGMA user_version=2;
CREATE TABLE project(id TEXT PRIMARY KEY, title TEXT NOT NULL, topic TEXT NOT NULL,
 work_type TEXT NOT NULL, author TEXT NOT NULL, goals TEXT NOT NULL, tasks TEXT NOT NULL,
 structure TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE sections(id TEXT PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL, position INTEGER NOT NULL);
CREATE TABLE versions(id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT NOT NULL, note TEXT NOT NULL, draft TEXT NOT NULL);
CREATE TABLE sources(id TEXT PRIMARY KEY, doi TEXT UNIQUE, title TEXT NOT NULL, title_key TEXT NOT NULL,
 authors TEXT NOT NULL, year INTEGER, url TEXT NOT NULL);
CREATE TABLE materials(id TEXT PRIMARY KEY, name TEXT NOT NULL, sha256 TEXT NOT NULL, size INTEGER NOT NULL, data BLOB NOT NULL);
CREATE TABLE claims(id TEXT PRIMARY KEY, section_id TEXT REFERENCES sections(id), text TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('не проверено','проверено')), review TEXT NOT NULL);
CREATE TABLE evidence(claim_id TEXT REFERENCES claims(id), source_id TEXT REFERENCES sources(id),
 locator TEXT NOT NULL, PRIMARY KEY(claim_id, source_id, locator));
CREATE TABLE active_materials(id TEXT PRIMARY KEY REFERENCES materials(id));
'''
WORK_TYPES = ('статья', 'обзор', 'диссертация', 'отчёт', 'другое')


class Project:
    def __init__(self, path, readonly=False):
        self.path = Path(path).absolute()
        if self.path.is_symlink() or not self.path.is_file():
            raise StudioError('Файл проекта не найден или является символической ссылкой.')
        self.readonly = readonly
        self.db = sqlite3.connect(self.path.as_uri() + ('?mode=ro' if readonly else '?mode=rw'), uri=True)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.execute('PRAGMA trusted_schema=OFF')
        try:
            if self.db.execute('SELECT count(*) FROM project').fetchone()[0] != 1:
                raise StudioError('База не содержит единственный проект.')
            version = self.db.execute('PRAGMA user_version').fetchone()[0]
            if version == 1 and not readonly:
                self._migrate()
            elif version not in (1, 2):
                raise StudioError('Неподдерживаемая версия базы данных.')
            if self.db.execute('SELECT count(*) FROM project').fetchone()[0] != 1:
                raise StudioError('База не содержит единственный проект.')
        except Exception:
            self.db.close()
            raise

    @classmethod
    def create(cls, path, title, topic, work_type, author):
        required(title); required(topic); required(author)
        if work_type not in WORK_TYPES:
            raise StudioError('Неизвестный тип научной работы.')
        path = Path(path).absolute()
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            raise StudioError('Файл уже существует; перезапись запрещена.') from None
        os.close(fd)
        db = sqlite3.connect(path)
        try:
            db.executescript(SCHEMA)
            with db:
                db.execute('INSERT INTO project VALUES(?,?,?,?,?,?,?,?,?)',
                           (uid(), title, topic, work_type, author, '', '', '', now()))
            db.close()
            project = cls(path)
            with project.db:
                project._version('Создание проекта')
            return project
        except Exception:
            db.close()
            path.unlink(missing_ok=True)
            raise

    def close(self):
        self.db.close()

    @contextmanager
    def transaction(self):
        """Вложенная атомарная операция, включая данные и снимки истории."""
        name = 'studio_' + uuid4().hex
        self.db.execute('SAVEPOINT ' + name)
        try:
            yield
            self.db.execute('RELEASE SAVEPOINT ' + name)
        except BaseException:
            self.db.execute('ROLLBACK TO SAVEPOINT ' + name)
            self.db.execute('RELEASE SAVEPOINT ' + name)
            raise

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def rows(self, table):
        if table not in ('project', 'sections', 'versions', 'sources', 'claims', 'evidence', 'materials'):
            raise StudioError('Неизвестная таблица.')
        columns = 'id,name,sha256,size' if table == 'materials' else '*'
        has_active = self.db.execute("SELECT 1 FROM sqlite_master WHERE name='active_materials'").fetchone()
        where = ' WHERE id IN (SELECT id FROM active_materials)' if table == 'materials' and has_active else ''
        order = 'position,rowid' if table == 'sections' else 'rowid'
        return [dict(r) for r in self.db.execute(f'SELECT {columns} FROM {table}{where} ORDER BY {order}')]

    def draft(self):
        draft = {t: self.rows(t) for t in ('project', 'sections', 'sources', 'claims', 'evidence', 'materials')}
        if self._has_metadata():
            draft['metadata'] = [dict(r) for r in self.db.execute('SELECT * FROM metadata')]
        return draft

    def last_change(self):
        row = self.db.execute('SELECT created FROM versions ORDER BY id DESC LIMIT 1').fetchone()
        return row[0] if row else self.rows('project')[0]['created']

    def history_page(self, offset=0, limit=100):
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
            raise StudioError('Некорректные параметры страницы истории.')
        total = self.db.execute('SELECT count(*) FROM versions').fetchone()[0]
        records = []
        for row in self.db.execute('SELECT id,created,note,draft FROM versions ORDER BY id DESC LIMIT ? OFFSET ?', (limit, offset)):
            record = dict(row)
            record['sections'] = ', '.join(s['title'] for s in json.loads(record.pop('draft'))['sections'])
            records.append(record)
        return records, total

    def version_snapshot(self, number):
        row = self.db.execute('SELECT * FROM versions WHERE id=?', (number,)).fetchone()
        if not row:
            raise StudioError('Версия не найдена.')
        return dict(row)

    @classmethod
    def schema_version(cls, path):
        path = Path(path).absolute()
        if path.is_symlink() or not path.is_file():
            raise StudioError('Файл проекта не найден или является символической ссылкой.')
        db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
        try:
            return db.execute('PRAGMA user_version').fetchone()[0]
        finally:
            db.close()

    def _has_metadata(self):
        return bool(self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='metadata'").fetchone())

    def metadata(self, kind, item_id):
        """Необязательное совместимое расширение v2; чтение не меняет старую базу."""
        if not self._has_metadata():
            return {}
        row = self.db.execute('SELECT payload FROM metadata WHERE kind=? AND item_id=?', (kind, item_id)).fetchone()
        return json.loads(row[0]) if row else {}

    def set_metadata(self, kind, item_id, values):
        if kind not in ('project', 'source', 'claim', 'material') or not isinstance(values, dict):
            raise StudioError('Некорректные дополнительные сведения.')
        table = {'project': 'project', 'source': 'sources', 'claim': 'claims', 'material': 'materials'}[kind]
        if not self.db.execute(f'SELECT 1 FROM {table} WHERE id=?', (item_id,)).fetchone():
            raise StudioError('Запись не найдена.')
        if self.metadata(kind, item_id) == values:
            return
        with self.transaction():
            self.db.execute('CREATE TABLE IF NOT EXISTS metadata(kind TEXT NOT NULL,item_id TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(kind,item_id))')
            self.db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?,?)', (kind, item_id, json.dumps(values, ensure_ascii=False)))
            if kind == 'source':
                self.db.execute("UPDATE claims SET status='не проверено',review='' WHERE id IN (SELECT claim_id FROM evidence WHERE source_id=?)", (item_id,))
            self._version('Изменение дополнительных сведений')

    def reorder_sections(self, ids):
        """Атомарная перестановка без сброса проверки неизменённого текста."""
        if len(ids) != len(set(ids)) or set(ids) != {s['id'] for s in self.rows('sections')}:
            raise StudioError('Список разделов изменился. Обновите страницу.')
        with self.transaction():
            self.db.executemany('UPDATE sections SET position=? WHERE id=?', enumerate(ids))
            self._version('Изменение порядка разделов')

    def _version(self, note):
        self.db.execute('INSERT INTO versions(created,note,draft) VALUES(?,?,?)',
                        (now(), note, json.dumps(self.draft(), ensure_ascii=False)))

    def update(self, **fields):
        allowed = {'title', 'topic', 'work_type', 'author', 'goals', 'tasks', 'structure'}
        if not fields or not fields.keys() <= allowed:
            raise StudioError('Неизвестные или отсутствующие поля проекта.')
        for key in ('title', 'topic', 'author'):
            if key in fields:
                required(fields[key])
        if 'work_type' in fields and fields['work_type'] not in WORK_TYPES:
            raise StudioError('Неизвестный тип научной работы.')
        with self.transaction():
            self.db.execute('UPDATE project SET ' + ','.join(f'{k}=?' for k in fields), tuple(fields.values()))
            self._version('Изменение сведений о проекте')

    def section(self, title, body, section_id=None, position=None):
        required(title)
        if position is not None and type(position) is not int:
            raise StudioError('Позиция должна быть целым числом.')
        with self.transaction():
            if section_id:
                if not self.db.execute('SELECT 1 FROM sections WHERE id=?', (section_id,)).fetchone():
                    raise StudioError('Раздел не найден.')
                if position is None:
                    position = self.db.execute('SELECT position FROM sections WHERE id=?', (section_id,)).fetchone()[0]
                self.db.execute('UPDATE sections SET title=?,body=?,position=? WHERE id=?', (title, body, position, section_id))
                self.db.execute("UPDATE claims SET status='не проверено',review='' WHERE section_id=?", (section_id,))
            else:
                if position is None:
                    position = self.db.execute('SELECT COALESCE(MAX(position),-1)+1 FROM sections').fetchone()[0]
                section_id = uid()
                self.db.execute('INSERT INTO sections VALUES(?,?,?,?)', (section_id, title, body, position))
            self._version('Сохранение раздела')
        return section_id

    def add_source(self, title, authors, year=None, doi=None, url=''):
        return self._save_source(title, authors, year, doi, url)

    def edit_source(self, source_id, title, authors, year=None, doi=None, url=''):
        return self._save_source(title, authors, year, doi, url, source_id)

    def _save_source(self, title, authors, year, doi, url, source_id=None):
        required(title)
        if not isinstance(authors, list) or not authors:
            raise StudioError('Укажите список авторов.')
        for author in authors:
            required(author)
        if year is not None and (type(year) is not int or not 1 <= year <= 9999):
            raise StudioError('Год должен быть целым числом от 1 до 9999.')
        doi = canonical_doi(doi) if doi else None
        with self.transaction():
            if source_id and not self.db.execute('SELECT 1 FROM sources WHERE id=?', (source_id,)).fetchone():
                raise StudioError('Источник не найден.')
            if doi:
                old = self.db.execute('SELECT * FROM sources WHERE doi=?', (doi,)).fetchone()
                if old and old['id'] != source_id:
                    same = (old['title_key'] == normalize(title) and
                            [normalize(a) for a in json.loads(old['authors'])] == [normalize(a) for a in authors]
                            and old['year'] == year)
                    raise StudioError('Источник с таким DOI уже существует.' if same else
                                      'Конфликт DOI: название, авторы или год отличаются от локальной записи.')
            values = (doi, title, normalize(title), json.dumps(authors, ensure_ascii=False), year, url)
            if source_id:
                old = self.db.execute('SELECT * FROM sources WHERE id=?', (source_id,)).fetchone()
                if tuple(old[k] for k in ('doi','title','title_key','authors','year','url')) == values:
                    return source_id
                self.db.execute('UPDATE sources SET doi=?,title=?,title_key=?,authors=?,year=?,url=? WHERE id=?', (*values, source_id))
                self.db.execute("UPDATE claims SET status='не проверено',review='' WHERE id IN (SELECT claim_id FROM evidence WHERE source_id=?)", (source_id,))
                self._version('Изменение источника; ручные подтверждения сброшены')
            else:
                source_id = uid()
                self.db.execute('INSERT INTO sources VALUES(?,?,?,?,?,?,?)', (source_id, *values))
                self._version('Добавление источника')
        return source_id

    def add_claim(self, text, section_id=None):
        required(text)
        claim_id = uid()
        with self.transaction():
            if section_id and not self.db.execute('SELECT 1 FROM sections WHERE id=?', (section_id,)).fetchone():
                raise StudioError('Раздел не найден.')
            self.db.execute('INSERT INTO claims VALUES(?,?,?,?,?)', (claim_id, section_id, text, 'не проверено', ''))
            self._version('Добавление утверждения')
        return claim_id

    def link(self, claim_id, source_id, locator):
        required(locator)
        with self.transaction():
            for table, value in (('claims', claim_id), ('sources', source_id)):
                if not self.db.execute(f'SELECT 1 FROM {table} WHERE id=?', (value,)).fetchone():
                    raise StudioError('Утверждение или источник не найден.')
            self.db.execute('INSERT OR IGNORE INTO evidence VALUES(?,?,?)', (claim_id, source_id, locator))
            self.db.execute("UPDATE claims SET status='не проверено',review='' WHERE id=?", (claim_id,))
            self._version('Связь утверждения с источником')

    def review(self, claim_id, verified, note):
        required(note)
        with self.transaction():
            if not self.db.execute('SELECT 1 FROM claims WHERE id=?', (claim_id,)).fetchone():
                raise StudioError('Утверждение не найдено.')
            if verified and not self.db.execute('SELECT 1 FROM evidence WHERE claim_id=?', (claim_id,)).fetchone():
                raise StudioError('Для проверки необходима связь с источником и указание фрагмента.')
            self.db.execute('UPDATE claims SET status=?,review=? WHERE id=?',
                            ('проверено' if verified else 'не проверено', note, claim_id))
            if self._has_metadata():
                self.db.execute("DELETE FROM metadata WHERE kind='claim' AND item_id=?", (claim_id,))
            self._version('Ручная проверка утверждения')

    def add_material(self, root, relative):
        # Открытие каждого компонента через dir_fd исключает выход через symlink,
        # включая замену ссылки между проверкой и чтением.
        root = Path(root).absolute()
        rel = Path(relative)
        if rel.is_absolute() or not rel.parts or any(p == '..' for p in rel.parts):
            raise StudioError('Укажите относительный путь внутри выбранной области без «..».')
        fd = os.open(root.anchor, os.O_RDONLY | os.O_DIRECTORY)
        try:
            for part in (*root.parts[1:], *rel.parts[:-1]):
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(fd)
                fd = child
            file_fd = os.open(rel.parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            with os.fdopen(file_fd, 'rb') as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size > 32 * 1024 * 1024:
                    raise StudioError('Разрешены только обычные файлы размером до 32 МиБ.')
                data = stream.read(32 * 1024 * 1024 + 1)
                if len(data) > 32 * 1024 * 1024:
                    raise StudioError('Файл превышает 32 МиБ.')
        except OSError as exc:
            raise StudioError('Не удалось прочитать материал: проверьте область доступа; символические ссылки запрещены.') from exc
        finally:
            os.close(fd)
        material_id = uid()
        with self.transaction():
            self.db.execute('INSERT INTO materials VALUES(?,?,?,?,?)',
                            (material_id, str(rel), hashlib.sha256(data).hexdigest(), len(data), data))
            self.db.execute('INSERT INTO active_materials VALUES(?)', (material_id,))
            self._version('Добавление исходного материала')
        return material_id

    def integrity(self):
        if self.db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or self.db.execute('PRAGMA foreign_key_check').fetchall():
            raise StudioError('Нарушена целостность базы данных.')
        for r in self.db.execute('SELECT * FROM materials'):
            if len(r['data']) != r['size'] or hashlib.sha256(r['data']).hexdigest() != r['sha256']:
                raise StudioError('Нарушена целостность материала: ' + r['name'])
        return 'Целостность базы и сохранённых материалов подтверждена.'

    def backup(self, destination):
        destination = Path(destination).absolute()
        try:
            fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            raise StudioError('Файл назначения уже существует; перезапись запрещена.') from None
        os.close(fd)
        try:
            with sqlite3.connect(destination) as target:
                self.db.backup(target)
            target.close()
            with Project(destination) as copied:
                copied.integrity()
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        return str(destination)

    @classmethod
    def verify_file(cls, path):
        """Проверка копии только для чтения, без миграции и изменения оригинала."""
        path = Path(path).absolute()
        if path.is_symlink() or not path.is_file():
            raise StudioError('Файл не найден или является символической ссылкой.')
        project = cls.__new__(cls)
        project.path = path
        project.db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
        project.db.row_factory = sqlite3.Row
        try:
            project.db.execute('PRAGMA trusted_schema=OFF')
            if project.db.execute('PRAGMA user_version').fetchone()[0] not in (1, 2):
                raise StudioError('Неподдерживаемая версия базы данных.')
            if project.db.execute('SELECT count(*) FROM project').fetchone()[0] != 1:
                raise StudioError('База не содержит единственный проект.')
            return project.integrity()
        finally:
            project.close()

    @classmethod
    def restore(cls, backup, destination):
        # Оригинал копии открывается только для чтения, включая старую схему v1.
        source = Path(backup).absolute()
        destination = Path(destination).absolute()
        if source.is_symlink() or not source.is_file():
            raise StudioError('Резервная копия не найдена или является ссылкой.')
        try:
            fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            raise StudioError('Файл назначения уже существует; перезапись запрещена.') from None
        os.close(fd)
        try:
            reader = sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)
            target = sqlite3.connect(destination)
            try:
                reader.backup(target)
            finally:
                reader.close()
                target.close()
            with cls(destination) as copied:
                copied.integrity()
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        return str(destination)

    def _migrate(self):
        """Резервная копия v1 под блокировкой записи; DDL и данные — одна транзакция."""
        self.db.execute('BEGIN IMMEDIATE')
        destination = self.path.with_name(self.path.name + '.v1-' + uid() + '.bak')
        try:
            self.integrity()
            fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
            reader = sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)
            target = sqlite3.connect(destination)
            try:
                reader.backup(target)
                if target.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise StudioError('Не удалось проверить копию перед миграцией.')
            finally:
                target.close()
                reader.close()
            self.db.execute('ALTER TABLE evidence RENAME TO evidence_v1')
            self.db.execute('CREATE TABLE evidence(claim_id TEXT REFERENCES claims(id), source_id TEXT REFERENCES sources(id), locator TEXT NOT NULL, PRIMARY KEY(claim_id,source_id,locator))')
            self.db.execute('INSERT INTO evidence SELECT * FROM evidence_v1')
            self.db.execute('DROP TABLE evidence_v1')
            self.db.execute('CREATE TABLE active_materials(id TEXT PRIMARY KEY REFERENCES materials(id))')
            self.db.execute('INSERT INTO active_materials SELECT id FROM materials')
            self.db.execute('PRAGMA user_version=2')
            self._version('Миграция v0.1: исходные материалы учтены с этой версии')
            self.integrity()
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.migration_backup = str(destination)

    def review_state(self, claim_id):
        row = self.db.execute('SELECT status,review FROM claims WHERE id=?', (claim_id,)).fetchone()
        if not row:
            raise StudioError('Утверждение не найдено.')
        # Старое поле status сохраняется для совместимости, относится только к человеку.
        return {'manual_confirmed': row['status'] == 'проверено', 'manual_note': row['review'],
                'automatic_source_check': 'недоступна'}

    def _claim_fingerprint(self, claim):
        evidence = [e for e in self.rows('evidence') if e['claim_id'] == claim['id']]
        source_ids = {e['source_id'] for e in evidence}
        related = {'text': claim['text'], 'section': [s for s in self.rows('sections') if s['id'] == claim['section_id']],
                   'sources': [s for s in self.rows('sources') if s['id'] in source_ids], 'evidence': evidence,
                   'source_metadata': {s: self.metadata('source', s) for s in sorted(source_ids)}}
        # Положение раздела не изменяет доказательства.
        for section in related['section']:
            section.pop('position', None)
        return hashlib.sha256(json.dumps(related, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def review_display(self, claim):
        extra = self.metadata('claim', claim['id'])
        base = {'status': 'Подтверждено вручную' if claim['status'] == 'проверено' else 'Не проверено', 'note': claim['review']}
        if not extra:
            return base
        if extra.get('fingerprint') != self._claim_fingerprint(claim):
            return {'status': 'Проверка устарела', 'note': extra.get('note', '')}
        if claim['review'] != extra.get('note'):
            return base if claim['review'] else {'status': 'Проверка устарела', 'note': extra.get('note', '')}
        return {'status': extra.get('status', base['status']), 'note': extra.get('note', '')}

    def review_detailed(self, claim_id, status, note):
        if status not in ('Не проверено', 'Требуется уточнение', 'Подтверждено вручную', 'Обнаружен конфликт', 'Проверка устарела'):
            raise StudioError('Неизвестный статус проверки.')
        with self.transaction():
            self.review(claim_id, status == 'Подтверждено вручную', note)
            claim = next(c for c in self.rows('claims') if c['id'] == claim_id)
            self.set_metadata('claim', claim_id, {'status': status, 'note': note, 'fingerprint': self._claim_fingerprint(claim)})

    def material_dates(self):
        """Дата первого появления материала в истории, без вымышленных дат."""
        dates = {}
        for version in self.db.execute('SELECT created,note,draft FROM versions ORDER BY id'):
            for item in json.loads(version['draft']).get('materials', []):
                date = 'Неизвестно (v0.1)' if version['note'].startswith('Миграция v0.1') else version['created']
                dates.setdefault(item['id'], date)
        return dates

    def restore_version(self, number):
        row = self.db.execute('SELECT draft FROM versions WHERE id=?', (number,)).fetchone()
        if not row:
            raise StudioError('Версия не найдена.')
        try:
            snapshot = json.loads(row['draft'])
            columns = {
                'project': ('id','title','topic','work_type','author','goals','tasks','structure','created'),
                'sections': ('id','title','body','position'),
                'sources': ('id','doi','title','title_key','authors','year','url'),
                'claims': ('id','section_id','text','status','review'),
                'evidence': ('claim_id','source_id','locator'),
            }
            if len(snapshot['project']) != 1 or snapshot['project'][0]['id'] != self.rows('project')[0]['id']:
                raise StudioError('Снимок принадлежит другому проекту.')
            with self.transaction():
                for table in ('evidence','claims','sections','sources','project'):
                    self.db.execute('DELETE FROM ' + table)
                for table, names in columns.items():
                    for item in snapshot[table]:
                        self.db.execute('INSERT INTO ' + table + '(' + ','.join(names) + ') VALUES(' + ','.join('?' for _ in names) + ')', tuple(item[n] for n in names))
                if 'materials' in snapshot:
                    self.db.execute('DELETE FROM active_materials')
                    for item in snapshot['materials']:
                        material = self.db.execute('SELECT id,name,sha256,size FROM materials WHERE id=?', (item['id'],)).fetchone()
                        if material is None or dict(material) != item:
                            raise StudioError('Материал снимка отсутствует или повреждён.')
                        self.db.execute('INSERT INTO active_materials VALUES(?)', (item['id'],))
                if self._has_metadata():
                    self.db.execute('DELETE FROM metadata')
                if snapshot.get('metadata'):
                    self.db.execute('CREATE TABLE IF NOT EXISTS metadata(kind TEXT NOT NULL,item_id TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(kind,item_id))')
                    for item in snapshot['metadata']:
                        self.db.execute('INSERT INTO metadata VALUES(?,?,?)', (item['kind'], item['item_id'], item['payload']))
                self.integrity()
                suffix = ' (снимок v0.1: текущий набор материалов сохранён)' if 'materials' not in snapshot else ''
                self._version('Восстановление версии ' + str(number) + suffix)
        except (KeyError, TypeError, ValueError, sqlite3.Error) as exc:
            raise StudioError('Некорректный снимок версии; изменения отменены.') from exc

    def export_material(self, material_id, root, relative):
        """Новый файл внутри выбранного каталога, без перезаписи и переходов по ссылкам."""
        row = self.db.execute('SELECT * FROM materials WHERE id=? AND id IN (SELECT id FROM active_materials)', (material_id,)).fetchone()
        if not row:
            raise StudioError('Материал не найден в текущем черновике.')
        if len(row['data']) != row['size'] or hashlib.sha256(row['data']).hexdigest() != row['sha256']:
            raise StudioError('Нарушена целостность материала.')
        root = Path(root).absolute()
        rel = Path(relative)
        if rel.is_absolute() or not rel.parts or '..' in rel.parts:
            raise StudioError('Укажите относительный путь без «..».')
        fd = os.open(root.anchor, os.O_RDONLY | os.O_DIRECTORY)
        created = False
        try:
            for part in (*root.parts[1:], *rel.parts[:-1]):
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(fd)
                fd = child
            out = os.open(rel.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
            created = True
            with os.fdopen(out, 'wb') as stream:
                stream.write(row['data'])
                stream.flush()
                os.fsync(stream.fileno())
        except OSError as exc:
            if created:
                os.unlink(rel.name, dir_fd=fd)
            raise StudioError('Выгрузка не выполнена: файл уже существует, путь недоступен или содержит ссылку.') from exc
        finally:
            os.close(fd)
        return str(root / rel)

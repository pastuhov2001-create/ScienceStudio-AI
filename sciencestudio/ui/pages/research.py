"""Библиография, доказательства и исходные материалы."""
import json
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFileDialog
from ..components import Page, label, button, row, DataTable
from ..dialogs import FormDialog, show_text
from ...core import Project, StudioError


class Sources(Page):
    def __init__(self, window):
        super().__init__(window, 'Библиография', 'Локальные источники. DOI проверяется на формат и конфликты, но не через научные базы.')
        self.project = window.project
        self.layout.addWidget(row(button('＋ Добавить источник', self.act(lambda: self.edit()), True),
                                  button('Изменить', self.act(lambda: self.edit(self.table.selected()))),
                                  button('Утверждения и фрагменты', self.act(self.evidence))))
        self.table = DataTable(['Публикация', 'Авторы', 'Год', 'DOI'], self.project.rows('sources'),
            lambda s: [s['title'], '; '.join(json.loads(s['authors'])), s['year'], s['doi']],
            lambda s: window.guard(lambda: self.edit(s)))
        self.layout.addWidget(self.table, 1)

    def edit(self, source=None):
        values = dict(source or {})
        if source:
            values['authors'] = '; '.join(json.loads(source['authors']))
            values.update(self.project.metadata('source', source['id']))
        dialog = FormDialog(self, 'Источник', [('title', 'Название *', ''), ('authors', 'Авторы через ; *', ''),
            ('year', 'Год', ''), ('doi', 'DOI', ''), ('url', 'URL', ''), ('publisher', 'Журнал / издательство', ''),
            ('notes', 'Примечания', 'text')], values, 'Запись и подтверждение пользователя не означают автоматическую проверку публикации.')
        while dialog.exec() == QDialog.DialogCode.Accepted:
            def save():
                data = dialog.values()
                try:
                    year = int(data['year']) if data['year'].strip() else None
                except ValueError:
                    raise StudioError('Год должен быть целым числом.') from None
                args = dict(title=data['title'], authors=[s.strip() for s in data['authors'].split(';') if s.strip()],
                            year=year, doi=data['doi'], url=data['url'])
                with self.project.transaction():
                    sid = self.project.edit_source(source['id'], **args) if source else self.project.add_source(**args)
                    self.project.set_metadata('source', sid, {k: data[k] for k in ('publisher', 'notes')})
                self.window.refresh()
                return True
            if self.window.guard(save):
                break

    def evidence(self):
        source = self.table.selected()
        claims = {c['id']: c for c in self.project.rows('claims')}
        extra = self.project.metadata('source', source['id'])
        lines = [source['title'], extra.get('publisher', ''), extra.get('notes', ''), '']
        for e in self.project.rows('evidence'):
            if e['source_id'] == source['id']:
                c = claims[e['claim_id']]
                lines.extend([c['text'], self.window.claim_status(c), e['locator'], ''])
        if len(lines) == 4:
            lines.append('Связанных утверждений пока нет.')
        show_text(self, 'Утверждения и доказательные фрагменты', '\n'.join(lines))


class Claims(Page):
    def __init__(self, window):
        super().__init__(window, 'Проверка утверждений', 'Ручные решения исследователя. Автоматическая научная экспертиза недоступна.')
        self.project = window.project
        self.layout.addWidget(row(button('＋ Утверждение', self.act(self.add), True),
                                  button('Связать источник', self.act(self.link)),
                                  button('Ручное решение', self.act(self.review)),
                                  button('Подробности', self.act(self.details))))
        sections = {s['id']: s['title'] for s in self.project.rows('sections')}
        self.table = DataTable(['Утверждение', 'Раздел', 'Статус', 'Комментарий'], self.project.rows('claims'),
            lambda c: [c['text'], sections.get(c['section_id'], 'Без раздела'), window.claim_status(c), self.project.review_display(c)['note']],
            lambda c: window.guard(self.details))
        self.layout.addWidget(self.table, 1)

    def add(self):
        options = [('Без раздела', None)] + [(s['title'], s['id']) for s in self.project.rows('sections')]
        dialog = FormDialog(self, 'Новое утверждение', [('text', 'Текст *', 'text'), ('section_id', 'Раздел', options)])
        while dialog.exec() == QDialog.DialogCode.Accepted:
            def save():
                self.project.add_claim(**dialog.values())
                self.window.refresh()
                return True
            if self.window.guard(save):
                break

    def link(self):
        claim = self.table.selected()
        sources = self.project.rows('sources')
        if not sources:
            raise StudioError('Сначала добавьте источник в библиографию.')
        dialog = FormDialog(self, 'Доказательный фрагмент', [
            ('source_id', 'Источник', [(s['title'], s['id']) for s in sources]),
            ('locator', 'Страница / фрагмент *', 'text')], hint='Можно добавить несколько разных фрагментов одного источника.')
        while dialog.exec() == QDialog.DialogCode.Accepted:
            def save():
                self.project.link(claim['id'], **dialog.values())
                self.window.refresh()
                return True
            if self.window.guard(save):
                break

    def review(self):
        claim = self.table.selected()
        states = ['Не проверено', 'Требуется уточнение', 'Подтверждено вручную', 'Обнаружен конфликт', 'Проверка устарела']
        display = self.project.review_display(claim)
        dialog = FormDialog(self, 'Ручное решение', [('status', 'Статус', states),
            ('note', 'Проверяющий и основание *', 'text')], display,
            'Подтверждение принадлежит пользователю. Существование источника автоматически не проверяется.')
        while dialog.exec() == QDialog.DialogCode.Accepted:
            def save():
                self.project.review_detailed(claim['id'], **dialog.values())
                self.window.refresh()
                return True
            if self.window.guard(save):
                break

    def details(self):
        c = self.table.selected()
        sources = {s['id']: s for s in self.project.rows('sources')}
        lines = [c['text'], self.window.claim_status(c), self.project.review_display(c)['note'], '', 'ДОКАЗАТЕЛЬСТВА']
        for e in self.project.rows('evidence'):
            if e['claim_id'] == c['id']:
                lines.extend(['', sources[e['source_id']]['title'], e['locator']])
        show_text(self, 'Утверждение и источники', '\n'.join(lines))


class Materials(Page):
    def __init__(self, window):
        super().__init__(window, 'Исходные материалы', 'Перетащите файлы сюда или выберите их через диалог. До 32 МиБ на файл.')
        self.project = window.project
        self.setAcceptDrops(True)
        self.layout.addWidget(row(button('＋ Добавить файлы', self.act(self.import_files), True),
                                  button('Выгрузить оригинал', self.act(self.export)),
                                  button('Проверить SHA-256', self.act(window.verify))))
        self.table = DataTable(['Название', 'Тип', 'Размер', 'Добавлен', 'SHA-256'], [], lambda m: [])
        self.layout.addWidget(self.table, 1)
        path = str(self.project.path)
        def work():
            with Project(path) as project:
                return project.rows('materials'), project.material_dates()
        def done(result):
            records, dates = result
            self.layout.removeWidget(self.table)
            self.table.deleteLater()
            self.table = DataTable(['Название', 'Тип', 'Размер', 'Добавлен', 'SHA-256'], records,
                lambda m: [m['name'], Path(m['name']).suffix.upper().lstrip('.') or 'Файл',
                           f"{m['size']:,} байт", dates.get(m['id'], 'Неизвестно')[:16].replace('T', ' '), m['sha256']])
            self.layout.insertWidget(3, self.table, 1)
        self.window.run_job('Чтение библиотеки материалов…', work, done)
        self.layout.addWidget(label('Сохраняются оригинальные байты. Извлечение PDF, DOCX, XLSX и других форматов пока недоступно. Код и инструкции из документов не исполняются.', 'muted'))

    def import_files(self, paths=None):
        if paths is None:
            paths, _ = QFileDialog.getOpenFileNames(self, 'Добавить исходные материалы')
        if not paths:
            return
        project_path = str(self.project.path)
        def work():
            results = []
            with Project(project_path) as project:
                for name in paths:
                    path = Path(name)
                    try:
                        project.add_material(path.parent.resolve(), path.name)
                        results.append('Добавлен: ' + path.name)
                    except Exception as exc:
                        results.append('Не добавлен: ' + path.name + ' — ' + str(exc))
            return '\n'.join(results)
        self.window.run_job('Импорт материалов…', work, lambda result: (self.window.refresh(), self.window.message('Импорт материалов', result)))

    def export(self):
        item = self.table.selected()
        path, _ = QFileDialog.getSaveFileName(self, 'Выгрузить оригинал в новый файл', Path(item['name']).name)
        if path:
            target = Path(path)
            self.window.project_job('Выгрузка оригинала…',
                lambda project: project.export_material(item['id'], target.parent.resolve(), target.name))

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and all(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.window.guard(lambda: self.import_files(paths))

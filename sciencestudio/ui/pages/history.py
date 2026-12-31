import json
from PySide6.QtWidgets import QFileDialog
from ..components import Page, button, row, DataTable, card, label
from ..dialogs import show_text
from ...core import Project


class History(Page):
    def __init__(self, window):
        super().__init__(window, 'История версий', 'Каждое сохранение оставляет снимок. Восстановление добавляет новую версию.')
        self.project = window.project
        self.offset = 0
        self.table = None
        self.layout.addWidget(row(button('Просмотреть снимок', self.act(self.show)),
                                  button('Восстановить выбранную версию', self.act(self.restore))))
        self.pagination = label('Загрузка истории…', 'muted')
        self.newer = button('← Новее', self.act(lambda: self.load(self.offset - 100)))
        self.older = button('Старее →', self.act(lambda: self.load(self.offset + 100)))
        self.layout.addWidget(row(self.newer, self.pagination, self.older))
        self.load(0)

    def load(self, offset):
        path = str(self.project.path)
        self.offset = max(0, offset)
        def work():
            with Project(path) as project:
                return project.history_page(self.offset)
        def done(result):
            records, total = result
            if self.table:
                self.layout.removeWidget(self.table)
                self.table.deleteLater()
            self.table = DataTable(['Версия', 'Дата (UTC)', 'Изменение', 'Разделы снимка'], records,
                lambda v: [f"{v['id']:06d}", v['created'][:19].replace('T', ' '), v['note'], v['sections']],
                lambda v: self.window.guard(self.show))
            self.layout.addWidget(self.table, 1)
            self.pagination.setText(f'{self.offset + 1 if total else 0}–{self.offset + len(records)} из {total} · Поиск на странице')
            self.newer.setEnabled(self.offset > 0)
            self.older.setEnabled(self.offset + len(records) < total)
        self.window.run_job('Загрузка страницы истории…', work, done)

    def show(self):
        number = self.table.selected()['id']
        path = str(self.project.path)
        def work():
            with Project(path) as project:
                v = project.version_snapshot(number)
            data = json.loads(v['draft'])
            lines = [data['project'][0]['title'], v['created'], v['note'], '']
            for section in sorted(data['sections'], key=lambda item: item['position']):
                lines.extend([section['title'], section['body'], ''])
            lines.extend(['Библиография:'] + [source['title'] for source in data['sources']])
            lines.extend(['', 'Исходные материалы:'] + [m['name'] for m in data.get('materials', [])])
            lines.extend(['', 'Утверждения:'] + [c['text'] + ' — ' + ('Подтверждено вручную' if c['status'] == 'проверено' else 'Не проверено') for c in data['claims']])
            return '\n'.join(lines)
        self.window.run_job('Загрузка снимка…', work, lambda text: show_text(self, 'Версия ' + str(number), text))

    def restore(self):
        number = self.table.selected()['id']
        if self.window.confirm('Восстановление версии',
            f'Текущий текст и связанные записи будут заменены снимком № {number}. Будет создана новая версия; последующая история сохранится. Продолжить?'):
            self.window.project_job('Восстановление версии…', lambda p: p.restore_version(number), refresh=True)


class Backups(Page):
    def __init__(self, window):
        super().__init__(window, 'Резервное копирование', 'Сохраните исследование целиком: текст, источники, оригиналы материалов и историю.')
        self.layout.addWidget(card('Копия под вашим контролем',
            'Вы выбираете место сохранения. Файлы назначения никогда не перезаписываются. Целостность базы и SHA-256 материалов проверяются ядром.'))
        self.layout.addWidget(row(button('Создать резервную копию', self.act(window.backup), True),
                                  button('Проверить текущий проект', self.act(window.verify))))
        self.layout.addWidget(row(button('Проверить файл копии', self.act(window.verify_backup)),
                                  button('Восстановить в новый проект', self.act(window.restore_backup))))
        self.layout.addWidget(label('Восстановление доступно и без открытого проекта. Оригинал резервной копии остаётся неизменным.', 'muted'))
        self.layout.addStretch()

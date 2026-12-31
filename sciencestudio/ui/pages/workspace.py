"""Обзор, каталог проектов и настройки."""
import sqlite3
from PySide6.QtWidgets import QGridLayout, QComboBox, QSpinBox, QCheckBox, QFileDialog
from ..components import Page, label, button, row, card, DataTable
from ..navigation import PLANNED
from ...interfaces import MODULES


class Overview(Page):
    def __init__(self, window):
        super().__init__(window, 'Научная мастерская', 'Управляйте исследованиями, источниками и публикациями в одном месте.')
        hero = button('＋  Новое исследование\n     Создать научный проект', self.act(window.create_project))
        hero.setObjectName('hero')
        hero.setMinimumHeight(108)
        self.layout.addWidget(hero)
        records = window.catalog
        available = [r for r in records if r['status'] != 'Недоступен']
        self.layout.addWidget(label('ВАШЕ РАБОЧЕЕ ПРОСТРАНСТВО', 'eyebrow'))
        self.layout.addWidget(row(card('Проекты', number=len(available)),
                                  card('Научные источники', number=sum(r['sources'] for r in available)),
                                  card('Черновики', number=sum(r['drafts'] for r in available)),
                                  card('Исходные материалы', number=sum(r['materials'] for r in available))))
        self.layout.addWidget(label('Счётчики по доступным проектам каталога. Черновик — проект с разделами.', 'muted'))
        all_projects = button('Все проекты →', lambda: window.navigate('projects'))
        all_projects.setMaximumWidth(160)
        self.layout.addWidget(row(label('Последние проекты', 'heading'), all_projects))
        if records:
            recent = sorted(records, key=lambda r: r['modified'], reverse=True)[:5]
            table = DataTable(['Исследование', 'Тип', 'Изменён', 'Статус'], recent,
                              lambda r: [r['title'], r['work_type'], r['modified'][:16].replace('T', ' '), r['status']],
                              lambda r: window.guard(lambda: window.open_project(r['path'])))
            table.search.hide()
            table.setMinimumHeight(170)
            self.layout.addWidget(table, 1)
            self.layout.addWidget(button('Открыть выбранный проект', self.act(lambda: window.open_project(table.selected()['path']))))
        else:
            self.layout.addWidget(card('Начните с исследовательского вопроса', 'Создайте первый проект или откройте существующую базу в разделе «Мои проекты».'), 1)
        self.layout.addWidget(label('Инструменты исследователя', 'heading'))
        grid = QGridLayout()
        for i, (title, key) in enumerate([('Поиск научной литературы', 'search'), ('ИИ-ассистент', 'assistant'),
                                          ('Проверка источников', 'claims'), ('Экспорт статьи', 'export')]):
            suffix = 'Скоро' if key in PLANNED else 'Ручная проверка'
            grid.addWidget(button(title + '\n' + suffix, lambda k=key: window.navigate(k)), i // 2, i % 2)
        self.layout.addLayout(grid)


class Projects(Page):
    def __init__(self, window):
        super().__init__(window, 'Мои проекты', 'Ваши исследования на этом Mac. Для сортировки нажмите на заголовок столбца.')
        self.layout.addWidget(row(button('＋ Новое исследование', self.act(window.create_project), True),
                                  button('Открыть существующую базу', self.act(window.open_project)),
                                  button('Обновить', self.act(window.refresh_catalog))))
        self.table = DataTable(['Название', 'Тип работы', 'Изменён', 'Статус'], window.catalog,
                               lambda r: [r['title'], r['work_type'], r['modified'][:16].replace('T', ' '), r['status']],
                               lambda r: window.guard(lambda: window.open_project(r['path'])))
        self.layout.addWidget(self.table, 1)
        self.layout.addWidget(row(button('Открыть', self.act(lambda: window.open_project(self.table.selected()['path']))),
                                  button('Сведения / переименовать', self.act(self.edit)),
                                  button('Восстановить из копии', self.act(window.restore_backup))))
        self.layout.addWidget(label('Архивирование и удаление проектов ядром не поддерживаются. Файлы не удаляются.', 'muted'))

    def edit(self):
        self.window.open_project(self.table.selected()['path'], navigate=False, after_open=self.window.edit_project)


class Planned(Page):
    def __init__(self, window, title):
        super().__init__(window, title, 'Запланировано для следующего этапа')
        self.layout.addWidget(card('Этот модуль пока недоступен',
            'Сетевые запросы, ИИ-генерация и автоматическая научная экспертиза не выполняются. Подключение предусмотрено через контракты расширений.'))
        self.layout.addStretch()


class SettingsPage(Page):
    def __init__(self, window):
        super().__init__(window, 'Настройки', 'Рабочее пространство, которое подходит вам.')
        self.layout.addWidget(label('Внешний вид', 'heading'))
        theme = QComboBox()
        theme.addItems(['Тёмная', 'Светлая', 'Системная'])
        theme.setCurrentText(window.settings.data['theme'])
        theme.currentTextChanged.connect(lambda value: window.guard(lambda: window.set_theme(value)))
        size = QSpinBox()
        size.setRange(12, 20)
        size.setValue(window.settings.data['font_size'])
        size.valueChanged.connect(lambda value: window.guard(lambda: window.set_font(value)))
        collapsed = QCheckBox('Свёрнутая боковая панель')
        collapsed.setChecked(window.settings.data['collapsed'])
        collapsed.toggled.connect(lambda value: window.guard(lambda: window.collapse(value)))
        self.layout.addWidget(row(label('Тема'), theme, label('Размер текста'), size))
        self.layout.addWidget(collapsed)
        self.layout.addWidget(label('Хранилище', 'heading'))
        path = str(window.project.path) if window.project else 'Проект не открыт'
        self.layout.addWidget(card('Локальная база', path))
        self.backup_label = label('Каталог резервных копий: ' + (window.settings.data['backup_dir'] or 'выбирается при сохранении'), 'muted')
        self.layout.addWidget(self.backup_label)
        self.layout.addWidget(button('Выбрать каталог резервных копий', self.act(self.backup_dir)))
        self.layout.addWidget(label('SQLite ' + sqlite3.sqlite_version + ' · Настройки: ' + str(window.settings.path), 'muted'))
        self.layout.addWidget(label('Искусственный интеллект и научные базы', 'heading'))
        self.layout.addWidget(card('Недоступно · интеграции запланированы',
            'Codex · Claude Code · Ollama · PaperOrchestra\nCrossref · OpenAlex · Semantic Scholar · arXiv · PubMed\nРИНЦ/eLIBRARY — только при разрешённом доступе.\nКлючи не запрашиваются, документы не отправляются.'))
        self.layout.addWidget(label('О программе', 'heading'))
        self.layout.addWidget(card('ScienceStudio AI · 0.2.1',
            'Локальная научная мастерская. Python · PySide6 / Qt Widgets · SQLite.\nРеализованы: проекты, текст, библиография, ручные проверки, материалы, версии и копии.\nЗапланированы: ИИ, научные базы, анализ документов, графики, ГОСТ и экспорт статьи.'))
        self.layout.addWidget(button('Лицензии компонентов', self.act(window.show_licenses)))
        self.layout.addStretch()

    def backup_dir(self):
        path = QFileDialog.getExistingDirectory(self, 'Каталог резервных копий')
        if path:
            self.window.settings.data['backup_dir'] = path
            self.window.settings.save()
            self.backup_label.setText('Каталог резервных копий: ' + path)

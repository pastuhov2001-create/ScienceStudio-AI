from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QButtonGroup, QScrollArea
from .components import label, button, row
from .icons import icon

GROUPS = [
 ('РАБОЧЕЕ ПРОСТРАНСТВО', [('overview', 'Обзор'), ('projects', 'Мои проекты'), ('editor', 'Редактор статьи'), ('materials', 'Исходные материалы')]),
 ('ИССЛЕДОВАНИЕ', [('search', 'Научный поиск'), ('sources', 'Библиография'), ('analysis', 'Анализ данных'), ('claims', 'Проверка утверждений'), ('assistant', 'ИИ-ассистент')]),
 ('УПРАВЛЕНИЕ', [('history', 'История версий'), ('export', 'Экспорт'), ('backup', 'Резервное копирование')]),
]
PLANNED = {'search', 'analysis', 'assistant', 'export'}
TITLES = dict(item for _, items in GROUPS for item in items) | {'settings': 'Настройки'}


class Navigation(QWidget):
    def __init__(self, window):
        super().__init__()
        self.setObjectName('sidebar')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.window = window
        self.buttons = {}
        self.group_labels = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 20, 12, 12)
        layout.setSpacing(12)
        self.brand = label('ScienceStudio AI', 'heading')
        self.brand_symbol = label('')
        self.brand_symbol.setFixedSize(28, 28)
        layout.addWidget(row(self.brand_symbol, self.brand))
        self.tagline = label('ПРОСТРАНСТВО ИССЛЕДОВАНИЙ', 'eyebrow')
        layout.addWidget(self.tagline)
        scroll = QScrollArea()
        scroll.setObjectName('navscroll')
        scroll.viewport().setObjectName('navviewport')
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName('navbody')
        nav = QVBoxLayout(body)
        nav.setContentsMargins(0, 0, 0, 0)
        nav.setSpacing(4)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for heading, items in GROUPS:
            title = label(heading, 'eyebrow')
            title.setContentsMargins(10, 16, 0, 5)
            nav.addWidget(title)
            self.group_labels.append(title)
            for key, title in items:
                item = button(title, lambda k=key: window.navigate(k))
                item.setObjectName('nav')
                item.setCheckable(True)
                item.setIconSize(QSize(20, 20))
                item.setToolTip(title + (' · Скоро' if key in PLANNED else ''))
                self.group.addButton(item)
                self.buttons[key] = item
                nav.addWidget(item)
        nav.addStretch()
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        settings = button('Настройки', lambda: window.navigate('settings'))
        settings.setObjectName('nav')
        settings.setCheckable(True)
        self.group.addButton(settings)
        self.buttons['settings'] = settings
        layout.addWidget(settings)
        self.footer = label('● Локальное хранилище\nv0.2.1', 'muted')
        layout.addWidget(self.footer)
        self.set_collapsed(window.settings.data['collapsed'])

    def set_collapsed(self, value):
        self.setFixedWidth(64 if value else 244)
        self.brand.setVisible(not value)
        self.tagline.setVisible(not value)
        self.footer.setVisible(not value)
        for item in self.group_labels:
            item.setVisible(not value)
        for key, item in self.buttons.items():
            title = TITLES[key] + (' · Скоро' if key in PLANNED else '')
            item.setText('' if value else title)

    def refresh_icons(self, colors, active):
        self.brand_symbol.setPixmap(icon('assistant', colors['icon']).pixmap(QSize(28, 28)))
        for key, item in self.buttons.items():
            item.setIcon(icon(key, colors['icon'] if key == active else colors['inactive']))
            item.setChecked(key == active)

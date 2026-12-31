"""Трёхпанельный редактор обычного текста без скрытого форматирования."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QListWidget, QPlainTextEdit,
    QLineEdit, QSplitter, QSpinBox, QMessageBox, QInputDialog)
from ..components import Page, label, button, row
from ..dialogs import show_text
from ...core import StudioError


class Editor(Page):
    def __init__(self, window):
        super().__init__(window, 'Редактор статьи', 'Обычный текст · версия создаётся при каждом сохранении')
        self.project = window.project
        self.current_id = None
        self.saved = ('', '')
        self.loading = False
        self.layout.addWidget(row(button('Структура', lambda: self.left.setVisible(not self.left.isVisible())),
                                  button('Контекст', lambda: self.right.setVisible(not self.right.isVisible())),
                                  button('История', lambda: window.navigate('history')),
                                  button('Сохранить ⌘S', self.act(self.save), True)))
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.left = QWidget()
        left = QVBoxLayout(self.left)
        left.setContentsMargins(0, 0, 12, 0)
        left.addWidget(label('СТРУКТУРА РАБОТЫ', 'eyebrow'))
        self.sections = QListWidget()
        left.addWidget(self.sections, 1)
        left.addWidget(button('＋ Раздел', self.act(self.add_section)))
        left.addWidget(row(button('↑', self.act(lambda: self.move(-1))), button('↓', self.act(lambda: self.move(1)))))
        self.splitter.addWidget(self.left)
        center = QWidget()
        main = QVBoxLayout(center)
        main.setContentsMargins(12, 0, 12, 0)
        self.title = QLineEdit()
        self.title.setPlaceholderText('Название раздела')
        main.addWidget(self.title)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Найти в разделе…')
        self.search.returnPressed.connect(self.find)
        main.addWidget(row(self.search, button('Найти', self.find)))
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText('Ваш текст начинается здесь…')
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        main.addWidget(self.text, 1)
        self.counts = label('', 'muted')
        size = QSpinBox()
        size.setRange(12, 28)
        size.setValue(window.settings.data['editor_size'])
        size.setToolTip('Размер текста редактора')
        size.valueChanged.connect(lambda value: window.guard(lambda: self.set_size(value)))
        main.addWidget(row(button('Отмена', self.text.undo), button('Повтор', self.text.redo), self.counts, size))
        self.splitter.addWidget(center)
        self.right = QWidget()
        right = QVBoxLayout(self.right)
        right.setContentsMargins(12, 0, 0, 0)
        right.addWidget(label('КОНТЕКСТ ИССЛЕДОВАНИЯ', 'eyebrow'))
        self.context = QPlainTextEdit()
        self.context.setReadOnly(True)
        right.addWidget(self.context, 1)
        right.addWidget(button('Утверждения →', lambda: window.navigate('claims')))
        right.addWidget(button('Библиография →', lambda: window.navigate('sources')))
        self.splitter.addWidget(self.right)
        self.splitter.setSizes([205, 650, 240])
        self.splitter.setCollapsible(1, False)
        self.left.setMinimumWidth(150)
        self.right.setMinimumWidth(180)
        center.setMinimumWidth(280)
        self.layout.addWidget(self.splitter, 1)
        self.text.textChanged.connect(self.changed)
        self.title.textChanged.connect(self.changed)
        self.sections.currentRowChanged.connect(self.select)
        self.set_size(size.value(), persist=False)
        self.populate()
        self.find_shortcut = QShortcut(QKeySequence.StandardKey.Find, self)
        self.find_shortcut.activated.connect(self.search.setFocus)

    def set_size(self, value, persist=True):
        font = QFont(self.window.font())
        font.setPixelSize(value)
        self.text.setFont(font)
        self.text.setStyleSheet(f'QPlainTextEdit {{ font-size: {value}px; }}')
        if persist:
            self.window.settings.data['editor_size'] = value
            self.window.settings.save()

    def populate(self, selected=None):
        self.loading = True
        self.rows = self.project.rows('sections')
        self.sections.clear()
        self.sections.addItems([s['title'] for s in self.rows])
        self.loading = False
        index = next((i for i, s in enumerate(self.rows) if s['id'] == selected), 0)
        if self.rows:
            self.sections.setCurrentRow(index)
        else:
            self.title.setEnabled(False)
            self.text.setEnabled(False)
            self.context.setPlainText('Добавьте первый раздел. Содержимое исследования автоматически не создаётся.')

    def values(self):
        return self.title.text(), self.text.toPlainText()

    def dirty(self):
        return self.current_id is not None and self.values() != self.saved

    def changed(self):
        text = self.text.toPlainText()
        self.counts.setText(f'{len(text.split())} слов · {len(text)} знаков')
        self.window.saved_label.setText('● Не сохранено' if self.dirty() else '✓ Сохранено локально')

    def can_leave(self):
        if not self.dirty():
            return True
        box = QMessageBox(self)
        box.setWindowTitle('Несохранённый текст')
        box.setText('Сохранить изменения перед переходом?')
        save = box.addButton('Сохранить', QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton('Не сохранять', QMessageBox.ButtonRole.DestructiveRole)
        box.addButton('Остаться', QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() == save:
            return bool(self.window.guard(self.save))
        return box.clickedButton() == discard

    def select(self, index):
        if self.loading or index < 0:
            return
        if not self.can_leave():
            old = next((i for i, s in enumerate(self.rows) if s['id'] == self.current_id), -1)
            self.loading = True
            self.sections.setCurrentRow(old)
            self.loading = False
            return
        item = self.rows[index]
        self.current_id = item['id']
        self.saved = (item['title'], item['body'])
        self.title.setEnabled(True)
        self.text.setEnabled(True)
        self.title.setText(item['title'])
        self.text.setPlainText(item['body'])
        self.context_refresh()
        self.changed()

    def context_refresh(self):
        claims = [c for c in self.project.rows('claims') if c['section_id'] == self.current_id]
        sources = {s['id']: s for s in self.project.rows('sources')}
        evidence = self.project.rows('evidence')
        lines = ['Раздел: ' + self.title.text(), 'Формат: обычный текст', '', 'УТВЕРЖДЕНИЯ И ДОКАЗАТЕЛЬСТВА']
        for claim in claims:
            lines.extend(['', claim['text'], self.window.claim_status(claim), claim['review']])
            for e in evidence:
                if e['claim_id'] == claim['id']:
                    lines.extend([sources[e['source_id']]['title'], e['locator']])
        if not claims:
            lines.append('Связанных утверждений пока нет.')
        lines.extend(['', 'Автоматическая научная проверка недоступна.'])
        self.context.setPlainText('\n'.join(lines))

    def save(self):
        if self.current_id is None:
            return True
        title, body = self.values()
        if self.dirty():
            self.project.section(title, body, self.current_id)
            self.saved = (title, body)
            for i, item in enumerate(self.rows):
                if item['id'] == self.current_id:
                    item.update(title=title, body=body)
                    self.sections.item(i).setText(title)
            self.window.update_current_summary()
        self.changed()
        self.context_refresh()
        return True

    def add_section(self):
        if not self.can_leave():
            return
        title, ok = QInputDialog.getText(self, 'Новый раздел', 'Название раздела')
        if ok:
            sid = self.project.section(title, '')
            self.current_id = None
            self.populate(sid)
            self.window.update_current_summary()

    def move(self, delta):
        if not self.can_leave():
            return
        i = self.sections.currentRow()
        j = i + delta
        if i < 0 or not 0 <= j < len(self.rows):
            return
        ids = [s['id'] for s in self.rows]
        ids[i], ids[j] = ids[j], ids[i]
        self.project.reorder_sections(ids)
        selected = self.current_id
        self.current_id = None
        self.populate(selected)

    def find(self):
        if self.search.text() and not self.text.find(self.search.text()):
            cursor = self.text.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            self.text.setTextCursor(cursor)
            if not self.text.find(self.search.text()):
                self.window.statusBar().showMessage('Текст не найден', 4000)

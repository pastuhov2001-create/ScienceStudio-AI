"""Общие элементы интерфейса."""
from PySide6.QtCore import Qt, Signal, QObject, QRunnable
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QLineEdit,
    QComboBox, QPlainTextEdit)


def label(text, role=None):
    obj = QLabel(str(text))
    obj.setTextFormat(Qt.TextFormat.PlainText)
    obj.setWordWrap(True)
    if role:
        obj.setObjectName(role)
    return obj


def button(text, callback, primary=False):
    obj = QPushButton(text)
    obj.setCursor(Qt.CursorShape.PointingHandCursor)
    obj.setToolTip(text)
    if primary:
        obj.setObjectName('primary')
    obj.clicked.connect(lambda checked=False: callback())
    return obj


def row(*widgets):
    container = QWidget()
    container.setObjectName('row')
    layout = QHBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    for widget in widgets:
        layout.addWidget(widget)
    return container


def card(title, detail='', number=None):
    widget = QFrame()
    widget.setObjectName('card')
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(20, 16, 20, 16)
    layout.setSpacing(8)
    layout.addWidget(label(title, 'muted'))
    if number is not None:
        layout.addWidget(label(number, 'number'))
    if detail:
        layout.addWidget(label(detail))
    return widget


class Page(QWidget):
    def __init__(self, window, title, subtitle=''):
        super().__init__()
        self.window = window
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(32, 24, 32, 24)
        self.layout.setSpacing(16)
        self.layout.addWidget(label(title, 'title'))
        if subtitle:
            self.layout.addWidget(label(subtitle, 'muted'))

    def act(self, fn):
        return lambda: self.window.guard(fn)

    def can_leave(self):
        return True


class DataTable(QWidget):
    def __init__(self, headers, records, values, action=None):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Поиск в списке…')
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)
        self.table = QTableWidget(0, len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(48)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)
        self.records = records
        self.table.setRowCount(len(records))
        for i, record in enumerate(records):
            for j, value in enumerate(values(record)):
                item = QTableWidgetItem(str(value if value is not None else '—'))
                item.setToolTip(item.text())
                item.setData(Qt.ItemDataRole.UserRole, i)
                self.table.setItem(i, j, item)
        self.table.setSortingEnabled(True)
        self.search.textChanged.connect(self.filter)
        if action:
            self.table.cellDoubleClicked.connect(lambda *_: action(self.selected()))
        if not records:
            layout.addWidget(label('Здесь пока пусто. Добавьте первую запись.', 'muted'))

    def filter(self, text):
        for i in range(self.table.rowCount()):
            self.table.setRowHidden(i, not any(text.casefold() in self.table.item(i, j).text().casefold()
                                            for j in range(self.table.columnCount())))

    def selected(self):
        i = self.table.currentRow()
        if i < 0:
            from ...core import StudioError
            raise StudioError('Выберите запись в списке.')
        return self.records[self.table.item(i, 0).data(Qt.ItemDataRole.UserRole)]


class JobSignals(QObject):
    done = Signal(object)
    failed = Signal(str)


class Job(QRunnable):
    def __init__(self, action):
        super().__init__()
        self.action = action
        self.signals = JobSignals()

    def run(self):
        try:
            self.signals.done.emit(self.action())
        except Exception as exc:
            self.signals.failed.emit(str(exc))

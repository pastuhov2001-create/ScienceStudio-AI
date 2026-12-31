"""Формы с русскими подписями, прокруткой и явным сохранением."""
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QLineEdit, QPlainTextEdit,
    QComboBox, QDialogButtonBox, QScrollArea, QWidget)
from ..components import label


class FormDialog(QDialog):
    def __init__(self, parent, title, fields, values=None, hint=''):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(620, min(780, 180 + len(fields) * 64))
        self.layout = QVBoxLayout(self)
        if hint:
            self.layout.addWidget(label(hint, 'muted'))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        form = QFormLayout(body)
        form.setSpacing(12)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.inputs = {}
        values = values or {}
        for key, title, kind in fields:
            if isinstance(kind, (list, tuple)):
                widget = QComboBox()
                for option in kind:
                    if isinstance(option, tuple):
                        widget.addItem(str(option[0]), option[1])
                    else:
                        widget.addItem(str(option), option)
                index = widget.findData(values.get(key))
                if index >= 0:
                    widget.setCurrentIndex(index)
            elif kind == 'text':
                widget = QPlainTextEdit(str(values.get(key, '') or ''))
                widget.setMinimumHeight(90)
                widget.setMaximumHeight(150)
            else:
                widget = QLineEdit(str(values.get(key, '') or ''))
            form.addRow(title, widget)
            self.inputs[key] = widget
        scroll.setWidget(body)
        self.layout.addWidget(scroll)
        buttons = QDialogButtonBox()
        buttons.addButton('Сохранить', QDialogButtonBox.ButtonRole.AcceptRole).setObjectName('primary')
        buttons.addButton('Отмена', QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.layout.addWidget(buttons)

    def values(self):
        result = {}
        for key, widget in self.inputs.items():
            if isinstance(widget, QComboBox):
                result[key] = widget.currentData()
            elif isinstance(widget, QPlainTextEdit):
                result[key] = widget.toPlainText()
            else:
                result[key] = widget.text()
        return result


def show_text(parent, title, text):
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.resize(800, 620)
    layout = QVBoxLayout(dialog)
    editor = QPlainTextEdit()
    editor.setPlainText(text)
    editor.setReadOnly(True)
    layout.addWidget(editor)
    buttons = QDialogButtonBox()
    buttons.addButton('Закрыть', QDialogButtonBox.ButtonRole.RejectRole)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.exec()

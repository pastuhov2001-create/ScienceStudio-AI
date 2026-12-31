"""Локальные настройки и каталог проектов. Не импортирует Qt и не выполняет сеть."""
import json
import os
from pathlib import Path
import tempfile
from ..core import Project

WORK_LABELS = {
    'Научная статья ВАК': 'статья', 'Научная статья РИНЦ': 'статья',
    'Научный обзор': 'обзор', 'Материалы конференции': 'статья',
    'Учебная исследовательская работа': 'другое', 'Отчёт о НИР': 'отчёт',
    'Диссертация': 'диссертация', 'Методические материалы': 'другое', 'Другой тип': 'другое',
}
DEFAULT_SECTIONS = ['Аннотация', 'Ключевые слова', 'Введение', 'Обзор литературы',
                    'Материалы и методы', 'Результаты', 'Обсуждение', 'Заключение',
                    'Список литературы', 'Приложения']


def section_template(work_type):
    if work_type == 'обзор':
        return [x for x in DEFAULT_SECTIONS if x not in ('Результаты', 'Материалы и методы')]
    if work_type == 'диссертация':
        return ['Общая характеристика работы'] + DEFAULT_SECTIONS
    return DEFAULT_SECTIONS.copy()


class Settings:
    def __init__(self, path=None):
        self.path = Path(path) if path else Path.home() / 'Library/Application Support/ScienceStudio AI/settings.json'
        self.data = {'theme': 'Тёмная', 'font_size': 14, 'editor_size': 16, 'collapsed': False, 'projects': [], 'backup_dir': ''}
        self.warning = ''
        try:
            saved = json.loads(self.path.read_text(encoding='utf-8'))
            if not isinstance(saved, dict):
                raise ValueError('Неверный формат')
            for key in self.data:
                if key in saved and type(saved[key]) is type(self.data[key]):
                    self.data[key] = saved[key]
            self.data['projects'] = [p for p in self.data['projects'] if isinstance(p, str)]
            if self.data['theme'] not in ('Тёмная', 'Светлая', 'Системная'):
                self.data['theme'] = 'Тёмная'
            for key, maximum in (('font_size', 20), ('editor_size', 28)):
                self.data[key] = max(12, min(maximum, self.data[key]))
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            self.warning = 'Настройки не прочитаны. Использованы стандартные значения.'

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix='.settings-', dir=self.path.parent)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                json.dump(self.data, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
        finally:
            Path(name).unlink(missing_ok=True)

    def remember(self, path):
        value = str(Path(path).absolute())
        self.data['projects'] = [value] + [p for p in self.data['projects'] if p != value]
        self.save()


def project_summary(project):
    row = project.rows('project')[0]
    extra = project.metadata('project', row['id'])
    return dict(path=str(project.path), title=row['title'], work_type=extra.get('work_label', row['work_type']),
                modified=project.last_change(), status='Черновик',
                sources=len(project.rows('sources')), drafts=int(bool(project.rows('sections'))),
                materials=len(project.rows('materials')))


def catalog(paths):
    result = []
    for path in paths:
        try:
            with Project(path, readonly=True) as project:
                result.append(project_summary(project))
        except Exception:
            result.append(dict(path=path, title=Path(path).stem, work_type='—', modified='',
                               status='Недоступен', sources=0, drafts=0, materials=0))
    return result

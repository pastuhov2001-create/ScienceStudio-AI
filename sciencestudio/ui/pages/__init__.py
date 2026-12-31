"""Реестр страниц: новые модули подключаются без изменения навигационной логики."""
from .workspace import Overview, Projects, SettingsPage
from .editor import Editor
from .research import Sources, Claims, Materials
from .history import History, Backups

PAGES = dict(overview=Overview, projects=Projects, settings=SettingsPage, editor=Editor,
             sources=Sources, claims=Claims, materials=Materials, history=History, backup=Backups)
PROJECT_PAGES = {'editor', 'sources', 'claims', 'materials', 'history'}

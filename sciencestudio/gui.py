"""Локальный интерфейс ttk. Все изменения данных выполняет Project."""
import json
from pathlib import Path
import sqlite3
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from .core import Project, StudioError, WORK_TYPES


class Session:
    """Смена проекта только после успешного открытия нового файла."""
    def __init__(self):
        self.project = None
        self.recent = []

    def adopt(self, project):
        previous = self.project
        self.project = project
        path = str(project.path)
        self.recent = [path] + [p for p in self.recent if p != path]
        if previous:
            previous.close()
        return project

    def open(self, path):
        return self.adopt(Project(path))

    def create(self, path, **fields):
        return self.adopt(Project.create(path, **fields))

    def close(self):
        if self.project:
            self.project.close()
            self.project = None


class App:
    pages = ('Главная страница', 'Мои проекты', 'Редактор научной статьи', 'Исходные материалы',
             'Научные источники', 'Научные утверждения', 'История версий', 'Резервное копирование', 'Настройки')

    def __init__(self, root):
        self.root = root
        self.session = Session()
        self.get_form = None
        self.saved_form = None
        self.save_form = None
        self.page = self.pages[0]
        self.theme = tk.StringVar(value='Светлая')
        self.status = tk.StringVar(value='Готово. Данные хранятся только на вашем Mac.')
        root.title('ScienceStudio AI · 0.2')
        root.geometry('1180x820')
        root.minsize(940, 700)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.report_callback_exception = self.callback_error
        self.style = ttk.Style(root)
        self.style.theme_use('clam')
        self.apply_theme()
        shell = ttk.Frame(root, padding=16)
        shell.pack(fill='both', expand=True)
        sidebar = ttk.Frame(shell, width=240)
        sidebar.pack(side='left', fill='y', padx=(0, 20))
        ttk.Label(sidebar, text='ScienceStudio AI', style='Title.TLabel').pack(anchor='w', pady=(8, 4))
        ttk.Label(sidebar, text='Локальная научная мастерская').pack(anchor='w', pady=(0, 24))
        for page in self.pages:
            ttk.Button(sidebar, text=page, command=lambda p=page: self.navigate(p)).pack(fill='x', pady=4)
        ttk.Label(sidebar, text='ИИ и научный поиск\nпока недоступны', wraplength=210).pack(side='bottom', anchor='w', pady=16)
        self.content = ttk.Frame(shell)
        self.content.pack(side='left', fill='both', expand=True)
        ttk.Label(root, textvariable=self.status, padding=(16, 10), wraplength=1000).pack(fill='x')
        self.render()
        root.bind('<Command-s>', lambda e: self.save_current())
        root.bind('<Control-s>', lambda e: self.save_current())

    @property
    def project(self):
        if not self.session.project:
            raise StudioError('Сначала создайте или откройте проект.')
        return self.session.project

    def apply_theme(self):
        dark = self.theme.get() == 'Тёмная'
        bg, fg, surface = ('#202733', '#edf2f7', '#303b4a') if dark else ('#f2f5fa', '#182b42', '#ffffff')
        self.colors = (bg, fg, surface)
        self.root.configure(background=bg)
        self.style.configure('.', background=bg, foreground=fg, font=('Helvetica', 13))
        self.style.configure('TButton', padding=(12, 9), background=surface)
        self.style.map('TButton', background=[('active', '#426b96')], foreground=[('disabled', '#8793a2')])
        self.style.configure('TEntry', fieldbackground=surface, foreground=fg, insertcolor=fg)
        self.style.configure('TCombobox', fieldbackground=surface, foreground=fg, arrowcolor=fg)
        self.style.map('TCombobox', fieldbackground=[('readonly', surface)], foreground=[('readonly', fg)])
        self.style.configure('Treeview', background=surface, fieldbackground=surface, foreground=fg, rowheight=30)
        self.style.map('Treeview', background=[('selected', '#345e8e')], foreground=[('selected', '#ffffff')])
        self.style.configure('Title.TLabel', font=('Helvetica', 21, 'bold'))
        self.style.configure('Heading.TLabel', font=('Helvetica', 16, 'bold'))

    def callback_error(self, kind, error, trace):
        self.error(error)

    def error(self, error):
        text = str(error) if isinstance(error, (StudioError, ValueError)) else 'Операция не выполнена. Проверьте путь, права доступа и формат данных.'
        messagebox.showerror('Не удалось выполнить действие', text, parent=self.root)
        self.status.set('Изменения не сохранены. Исправьте ошибку и повторите действие.')

    def guard(self, action):
        try:
            action()
            return True
        except (StudioError, OSError, sqlite3.Error, ValueError) as exc:
            self.error(exc)
            return False

    def dirty(self):
        return self.get_form is not None and self.get_form() != self.saved_form

    def leave(self):
        if not self.dirty():
            return True
        answer = messagebox.askyesnocancel('Несохранённые изменения', 'Сохранить изменения перед переходом?', parent=self.root)
        if answer is None:
            return False
        return self.save_current() if answer else True

    def save_current(self):
        if self.save_form is None:
            return True
        if not self.guard(self.save_form):
            return False
        self.saved_form = self.get_form()
        self.status.set('Сохранено. Создана запись в истории версий.')
        return True

    def track(self, getter, saver):
        self.get_form, self.save_form = getter, saver
        self.saved_form = getter()

    def navigate(self, page):
        if self.leave():
            self.page = page
            self.render()

    def render(self):
        self.get_form = self.save_form = None
        for child in self.content.winfo_children():
            child.destroy()
        ttk.Label(self.content, text=self.page, style='Title.TLabel').pack(anchor='w', pady=(8, 16))
        if self.session.project:
            ttk.Label(self.content, text=str(self.project.path), wraplength=700).pack(anchor='w', pady=(0, 12))
        handlers = (self.home, self.projects, self.editor, self.materials, self.sources, self.claims,
                    self.history, self.backups, self.settings)
        if self.page not in (self.pages[0], self.pages[1], self.pages[7], self.pages[8]) and not self.session.project:
            ttk.Label(self.content, text='Создайте новый проект или откройте существующую базу SQLite.').pack(anchor='w')
            self.button('Открыть проект…', self.open_project)
            self.button('Создать проект', lambda: self.navigate(self.pages[1]))
        else:
            handlers[self.pages.index(self.page)]()

    def button(self, text, command, parent=None):
        button = ttk.Button(parent or self.content, text=text, command=command)
        button.pack(anchor='w', pady=5)
        return button

    def fields(self, definitions, values=None):
        values = values or {}
        form = ttk.Frame(self.content)
        form.pack(fill='x')
        form.columnconfigure(1, weight=1)
        variables = {}
        for index, (key, label, choices) in enumerate(definitions):
            ttk.Label(form, text=label).grid(row=index, column=0, sticky='w', padx=(0, 12), pady=5)
            variable = tk.StringVar(value=values.get(key, ''))
            variables[key] = variable
            widget = ttk.Combobox(form, textvariable=variable, values=choices, state='readonly') if choices else ttk.Entry(form, textvariable=variable)
            widget.grid(row=index, column=1, sticky='ew', pady=5)
        return lambda: {key: variable.get() for key, variable in variables.items()}

    def text_area(self, value='', height=8, readonly=False):
        frame = ttk.Frame(self.content)
        frame.pack(fill='both', expand=True, pady=8)
        bg, fg, surface = self.colors
        widget = tk.Text(frame, height=height, wrap='word', undo=True, background=surface, foreground=fg,
                         insertbackground=fg, relief='flat', padx=12, pady=12, font=('Helvetica', 14))
        scroll = ttk.Scrollbar(frame, orient='vertical', command=widget.yview)
        widget.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        widget.pack(side='left', fill='both', expand=True)
        widget.insert('1.0', value)
        if readonly:
            widget.configure(state='disabled')
        return widget

    def table(self, columns, rows, selected=None):
        frame = ttk.Frame(self.content)
        frame.pack(fill='both', pady=8)
        tree = ttk.Treeview(frame, columns=[key for key, label in columns], show='headings', height=5, selectmode='browse')
        for key, label in columns:
            tree.heading(key, text=label)
            tree.column(key, width=180, minwidth=80)
        scroll = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        horizontal = ttk.Scrollbar(frame, orient='horizontal', command=tree.xview)
        tree.configure(xscrollcommand=horizontal.set)
        horizontal.pack(side='bottom', fill='x')
        tree.pack(fill='both', expand=True)
        mapping = {}
        for index, row in enumerate(rows):
            iid = str(index)
            mapping[iid] = row
            tree.insert('', 'end', iid=iid, values=[row.get(key, '') for key, _ in columns])
        def choice():
            selection = tree.selection()
            if not selection:
                raise StudioError('Выберите строку в списке.')
            return mapping[selection[0]]
        if selected:
            tree.bind('<Double-1>', lambda event: selected(choice()))
        return choice

    def home(self):
        ttk.Label(self.content, text='От замысла до проверяемого черновика', style='Heading.TLabel').pack(anchor='w', pady=12)
        ttk.Label(self.content, text='Разделы статьи, исходные файлы, библиография и история — в одной локальной базе.', wraplength=650).pack(anchor='w', pady=8)
        self.button('Создать новый проект', lambda: self.navigate(self.pages[1]))
        self.button('Открыть базу SQLite…', self.open_project)
        if self.session.project:
            p = self.project
            ttk.Label(self.content, text=p.rows('project')[0]['title'], style='Heading.TLabel').pack(anchor='w', pady=14)
            ttk.Label(self.content, text=f"Разделов: {len(p.rows('sections'))} · Источников: {len(p.rows('sources'))} · Материалов: {len(p.rows('materials'))}").pack(anchor='w')
        ttk.Label(self.content, text='Будущие возможности', style='Heading.TLabel').pack(anchor='w', pady=(24, 8))
        for label in ('Научный поиск', 'ИИ-генерация', 'Оформление по ГОСТ', 'Экспорт статьи в DOCX / PDF / LaTeX'):
            self.button(label + ' — недоступно', lambda: None).configure(state='disabled')

    project_fields = (('title','Название',None), ('topic','Тема',None), ('work_type','Тип научной работы',WORK_TYPES),
                      ('author','Автор и организация',None), ('goals','Цели',None), ('tasks','Задачи',None))

    def projects(self):
        self.button('Открыть существующую базу…', self.open_project)
        self.button('Восстановить резервную копию…', self.restore_backup)
        ttk.Label(self.content, text='Новый проект', style='Heading.TLabel').pack(anchor='w', pady=8)
        get = self.fields(self.project_fields, {'work_type': 'статья'})
        def create():
            data = get()
            path = filedialog.asksaveasfilename(parent=self.root, title='Новый файл проекта', defaultextension='.sqlite', filetypes=[('База SQLite','*.sqlite')])
            if not path:
                raise StudioError('Создание проекта отменено. Данные формы сохранены на экране.')
            goals, tasks = data.pop('goals'), data.pop('tasks')
            self.session.create(path, **data)
            self.project.update(goals=goals, tasks=tasks)
        self.track(get, create)
        def create_and_open():
            if self.save_current():
                self.page = self.pages[2]
                self.render()
        self.button('Создать и перейти к статье', create_and_open)
        if self.session.recent:
            ttk.Label(self.content, text='Открытые в этом сеансе', style='Heading.TLabel').pack(anchor='w', pady=8)
            for path in self.session.recent[:4]:
                self.button(path, lambda p=path: self.open_project(p))

    def open_project(self, path=None):
        if not self.leave():
            return
        path = path or filedialog.askopenfilename(parent=self.root, title='Открыть проект', filetypes=[('Базы SQLite','*.sqlite *.db *.bak'), ('Все файлы','*')])
        if path and self.guard(lambda: self.session.open(path)):
            backup = getattr(self.project, 'migration_backup', None)
            self.status.set('База обновлена до схемы 2. Копия v1: ' + backup if backup else 'Проект открыт.')
            self.page = self.pages[2]
            self.render()

    def editor(self):
        self.button('Сведения о проекте: тема, автор, цели и задачи', self.project_details)
        sections = self.project.rows('sections')
        choose = self.table((('position','Порядок'), ('title','Раздел')), sections)
        self.button('Редактировать выбранный раздел', lambda: self.edit_section(choose()))
        self.button('Добавить раздел', lambda: self.edit_section(None))
        ttk.Label(self.content, text='Выберите раздел. Позиция задаёт порядок: меньшие числа отображаются выше.', wraplength=650).pack(anchor='w', pady=8)

    def project_details(self):
        if not self.leave():
            return
        self.render_empty('Сведения о проекте')
        get = self.fields(self.project_fields, self.project.rows('project')[0])
        self.track(get, lambda: self.project.update(**get()))
        self.button('Сохранить сведения', self.save_current)

    def render_empty(self, title):
        self.get_form = self.save_form = None
        for child in self.content.winfo_children():
            child.destroy()
        ttk.Label(self.content, text=title, style='Title.TLabel').pack(anchor='w', pady=12)
        self.button('← Назад к списку', lambda: self.navigate(self.page))

    def edit_section(self, row):
        if not self.leave():
            return
        self.render_empty('Редактор раздела')
        row = row or {'title':'', 'body':'', 'position':''}
        get = self.fields((('title','Заголовок',None), ('position','Позиция (целое число)',None)), row)
        # Кнопка остаётся видимой при изменении размеров окна.
        self.button('Сохранить раздел · ⌘S', self.save_current)
        body = self.text_area(row['body'])
        def values():
            return {**get(), 'body': body.get('1.0','end-1c')}
        def save():
            data = values()
            try:
                position = int(data['position']) if data['position'].strip() else None
            except ValueError:
                raise StudioError('Позиция должна быть целым числом.') from None
            row['id'] = self.project.section(data['title'], data['body'], row.get('id'), position)
        self.track(values, save)

    def materials(self):
        self.button('Загрузить исходный файл…', self.import_material)
        choose = self.table((('name','Файл'), ('size','Размер, байт'), ('sha256','SHA-256')), self.project.rows('materials'))
        self.button('Выгрузить выбранный материал…', lambda: self.export_material(choose()))
        self.button('Показать SHA-256 целиком', lambda: messagebox.showinfo('SHA-256', choose()['sha256'], parent=self.root))
        ttk.Label(self.content, text='Файлы сохраняются без исполнения и разбора, до 32 МиБ. Выгрузка создаёт новый файл и не перезаписывает существующий.', wraplength=650).pack(anchor='w', pady=12)

    def import_material(self):
        path = filedialog.askopenfilename(parent=self.root, title='Выберите исходный материал')
        if path:
            path = Path(path)
            if self.guard(lambda: self.project.add_material(path.parent.resolve(), path.name)):
                self.render()
                self.status.set('Материал сохранён, SHA-256 рассчитан, версия создана.')

    def export_material(self, row):
        path = filedialog.asksaveasfilename(parent=self.root, title='Выгрузить в новый файл', initialfile=Path(row['name']).name)
        if path:
            path = Path(path)
            if self.guard(lambda: self.project.export_material(row['id'], path.parent.resolve(), path.name)):
                self.status.set('Материал выгружен: ' + str(path))

    def sources(self):
        choose = self.table((('title','Название'), ('authors','Авторы'), ('year','Год'), ('doi','DOI')), self.project.rows('sources'))
        self.button('Добавить источник', lambda: self.edit_source(None))
        self.button('Редактировать выбранный источник', lambda: self.edit_source(choose()))
        ttk.Label(self.content, text='Библиография вводится вручную. Формат DOI проверяется локально; существование и научная достоверность источника автоматически не проверяются.', wraplength=650).pack(anchor='w', pady=12)

    def edit_source(self, row):
        self.render_empty('Библиографическая запись')
        record = dict(row) if row else {}
        values = dict(record)
        values['authors'] = '; '.join(json.loads(record['authors'])) if row else ''
        values['year'] = record.get('year') or ''
        values['doi'] = record.get('doi') or ''
        get = self.fields((('title','Название',None), ('authors','Авторы через «;»',None), ('year','Год',None), ('doi','DOI',None), ('url','URL',None)), values)
        def save():
            data = get()
            data['authors'] = [a.strip() for a in data['authors'].split(';')]
            try:
                data['year'] = int(data['year']) if data['year'].strip() else None
            except ValueError:
                raise StudioError('Год должен быть целым числом.') from None
            if record.get('id'):
                self.project.edit_source(record['id'], **data)
            else:
                record['id'] = self.project.add_source(**data)
        self.track(get, save)
        self.button('Сохранить источник', self.save_current)
        ttk.Label(self.content, text='Изменение источника сбросит ручные подтверждения связанных утверждений.', wraplength=650).pack(anchor='w', pady=12)

    def claims(self):
        rows = self.project.rows('claims')
        for row in rows:
            row['manual'] = 'Подтверждено вручную' if row['status'] == 'проверено' else 'Не подтверждено'
        choose = self.table((('text','Утверждение'), ('manual','Ручное решение')), rows)
        self.button('Добавить утверждение', self.new_claim)
        self.button('Фрагменты и ручное подтверждение', lambda: self.claim_details(choose()))
        ttk.Label(self.content, text='Автоматическая проверка научных источников недоступна. Ручное подтверждение отражает только решение пользователя.', wraplength=650).pack(anchor='w', pady=12)

    def new_claim(self):
        self.render_empty('Новое научное утверждение')
        sections = {'Без раздела': None, **{r['title'] + ' · ' + r['id'][:8]: r['id'] for r in self.project.rows('sections')}}
        get = self.fields((('section','Раздел',tuple(sections)),), {'section':'Без раздела'})
        self.button('Сохранить утверждение', self.save_current)
        text = self.text_area()
        record = {}
        def values():
            return {**get(), 'text': text.get('1.0','end-1c')}
        def save():
            if record:
                raise StudioError('Утверждение уже создано. Вернитесь к списку для добавления нового.')
            data = values()
            record['id'] = self.project.add_claim(data['text'], sections[data['section']])
            text.configure(state='disabled')
        self.track(values, save)

    def claim_details(self, row):
        self.render_empty('Фрагменты и ручная проверка')
        ttk.Label(self.content, text=row['text'], wraplength=700).pack(anchor='w', pady=8)
        sources = {r['id']: r['title'] for r in self.project.rows('sources')}
        evidence = [{**e, 'title':sources[e['source_id']]} for e in self.project.rows('evidence') if e['claim_id'] == row['id']]
        self.table((('title','Источник'), ('locator','Фрагмент / страница')), evidence)
        options = {title + ' · ' + key[:8]: key for key, title in sources.items()}
        get = self.fields((('source','Источник',tuple(options)), ('locator','Фрагмент / страница',None)), {'source':next(iter(options), '')})
        def save_link():
            data = get()
            if not options:
                raise StudioError('Сначала добавьте научный источник.')
            self.project.link(row['id'], options[data['source']], data['locator'])
        self.track(get, save_link)
        def link():
            if self.save_current():
                fresh = next(r for r in self.project.rows('claims') if r['id'] == row['id'])
                self.claim_details(fresh)
        self.button('Добавить фрагмент', link)
        self.button('Ручное решение…', lambda: self.review_claim(row))
        ttk.Label(self.content, text='Текущее ручное решение: ' + ('подтверждено' if row['status'] == 'проверено' else 'не подтверждено') + '\n' + row['review'] + '\nАвтоматическая проверка: недоступна.', wraplength=700).pack(anchor='w', pady=8)

    def review_claim(self, row):
        if not self.leave():
            return
        self.render_empty('Ручное решение пользователя')
        get = self.fields((('status','Решение',('Не подтверждено','Подтверждено вручную')), ('note','Кто проверил и на каком основании',None)), {'status':'Подтверждено вручную' if row['status'] == 'проверено' else 'Не подтверждено', 'note':row['review']})
        self.track(get, lambda: self.project.review(row['id'], get()['status'] == 'Подтверждено вручную', get()['note']))
        self.button('Сохранить ручное решение', self.save_current)

    def history(self):
        choose = self.table((('id','Версия'), ('created','Дата UTC'), ('note','Изменение')), self.project.rows('versions'))
        self.button('Просмотреть выбранную версию', lambda: self.show_version(choose()))
        def restore():
            row = choose()
            if messagebox.askyesno('Восстановление черновика', 'Восстановить версию ' + str(row['id']) + '? Текущий черновик останется в истории. Для снимков v0.1 без сведений о материалах текущий набор файлов сохраняется.', parent=self.root):
                if self.guard(lambda: self.project.restore_version(row['id'])):
                    self.render()
                    self.status.set('Черновик восстановлен новой версией. Полная история сохранена.')
        self.button('Восстановить выбранную версию', restore)

    def show_version(self, row):
        self.render_empty('Версия ' + str(row['id']))
        draft = json.loads(row['draft'])
        lines = [row['note'], row['created'], '', draft['project'][0]['title']]
        for section in draft['sections']:
            lines.extend(['', section['title'], section['body']])
        project = draft['project'][0]
        lines.extend(['', 'Тема: ' + project['topic'], 'Автор: ' + project['author'], 'Тип: ' + project['work_type'], 'Цели: ' + project['goals'], 'Задачи: ' + project['tasks'], '', 'Научные источники:'])
        for source in draft['sources']:
            lines.append(source['title'] + ' — ' + '; '.join(json.loads(source['authors'])) + ' · ' + str(source['year'] or '') + ' · DOI: ' + (source['doi'] or '—'))
        lines.append('\nНаучные утверждения и ручные решения:')
        for claim in draft['claims']:
            lines.extend([claim['text'], 'Ручное решение: ' + ('подтверждено' if claim['status'] == 'проверено' else 'не подтверждено'), claim['review']])
            for evidence in draft['evidence']:
                if evidence['claim_id'] == claim['id']:
                    title = next((s['title'] for s in draft['sources'] if s['id'] == evidence['source_id']), evidence['source_id'])
                    lines.append(title + ': ' + evidence['locator'])
        for material in draft.get('materials', []):
            lines.extend(['Материал: ' + material['name'], 'SHA-256: ' + material['sha256']])
        self.text_area('\n'.join(lines), readonly=True)

    def backups(self):
        self.button('Проверить целостность базы и материалов', lambda: self.guard(lambda: messagebox.showinfo('Проверка', self.project.integrity(), parent=self.root)))
        self.button('Создать полную резервную копию…', self.backup)
        self.button('Восстановить копию в новый проект…', self.restore_backup)
        ttk.Label(self.content, text='Копия включает всю историю и сохранённые файлы, в том числе материалы прежних версий. Существующие файлы не перезаписываются.', wraplength=650).pack(anchor='w', pady=12)

    def backup(self):
        path = filedialog.asksaveasfilename(parent=self.root, title='Новый файл резервной копии', defaultextension='.sqlite')
        if path and self.guard(lambda: self.project.backup(path)):
            self.status.set('Резервная копия проверена и сохранена: ' + path)

    def restore_backup(self):
        if not self.leave():
            return
        source = filedialog.askopenfilename(parent=self.root, title='Выберите резервную копию')
        if not source:
            return
        target = filedialog.asksaveasfilename(parent=self.root, title='Восстановить в новый файл', defaultextension='.sqlite')
        if target and self.guard(lambda: Project.restore(source, target)):
            self.open_project(target)

    def settings(self):
        ttk.Label(self.content, text='Оформление', style='Heading.TLabel').pack(anchor='w', pady=12)
        box = ttk.Combobox(self.content, textvariable=self.theme, values=('Светлая','Тёмная'), state='readonly')
        box.pack(anchor='w')
        box.bind('<<ComboboxSelected>>', lambda e: self.change_theme())
        ttk.Label(self.content, text='Тема и список открытых проектов действуют в текущем сеансе.\n\nВсе данные сохраняются локально в выбранной базе SQLite.\nСетевые запросы и платные API не используются.\n\nScienceStudio AI 0.2.0', wraplength=650).pack(anchor='w', pady=20)

    def change_theme(self):
        self.apply_theme()
        self.render()

    def close(self):
        if self.leave():
            self.session.close()
            self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

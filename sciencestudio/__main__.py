"""Русскоязычный CLI. Вывод данных — JSON с сохранением кириллицы."""
import argparse
import json
import sqlite3
import sys
from .core import Project, StudioError, WORK_TYPES
from .interfaces import MODULES


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs['add_help'] = False
        super().__init__(*args, **kwargs)
        self.add_argument('-h', '--help', action='help', help='показать справку')
        self._positionals.title = 'Команды и аргументы'
        self._optionals.title = 'Параметры'

    def error(self, message):
        self.print_usage(sys.stderr)
        raise StudioError('Неверные аргументы команды. Проверьте обязательные параметры и допустимые значения через --help.')

    def format_usage(self):
        return super().format_usage().replace('usage:', 'Использование:')

    def format_help(self):
        return super().format_help().replace('usage:', 'Использование:')


def parser():
    p = Parser(prog='studio', description='ScienceStudio AI 0.2 — локальные научные проекты, без сети.')
    sub = p.add_subparsers(dest='command', required=True, title='Команды')
    def command(name, help_text, db=True):
        s = sub.add_parser(name, help=help_text, description=help_text)
        if db:
            s.add_argument('db', help='путь к файлу проекта SQLite')
        return s
    def arg(s, name, text, **kwargs):
        s.add_argument('--' + name, help=text, **kwargs)
    s = command('create', 'Создать проект')
    arg(s, 'title', 'название', required=True); arg(s, 'topic', 'тема', required=True)
    arg(s, 'type', 'тип работы', choices=WORK_TYPES, default='статья')
    arg(s, 'author', 'ФИО, организация, контакты автора', required=True)
    command('show', 'Открыть проект и показать черновик')
    s = command('update', 'Изменить сведения о проекте')
    for name, label in [('title','название'), ('topic','тема'), ('author','сведения об авторе'),
                        ('goals','цели'), ('tasks','задачи'), ('structure','структура')]:
        arg(s, name, label)
    arg(s, 'work-type', 'тип работы', choices=WORK_TYPES)
    s = command('section-save', 'Создать или изменить раздел; каждая запись создаёт версию')
    arg(s, 'id', 'UUID существующего раздела, иначе создаётся новый')
    arg(s, 'title', 'заголовок', required=True); arg(s, 'text', 'текст раздела', required=True)
    arg(s, 'position', 'позиция раздела', type=int)
    s = command('source-add', 'Добавить научный источник вручную')
    arg(s, 'title', 'оригинальное название', required=True)
    arg(s, 'author', 'автор; повторите параметр для нескольких авторов', action='append', required=True)
    arg(s, 'year', 'год', type=int); arg(s, 'doi', 'DOI или ссылка doi.org'); arg(s, 'url', 'ссылка', default='')
    s = command('source-edit', 'Изменить библиографическую запись и сбросить связанные ручные подтверждения')
    arg(s, 'id', 'UUID источника', required=True)
    arg(s, 'title', 'название', required=True)
    arg(s, 'author', 'автор; параметр можно повторять', action='append', required=True)
    arg(s, 'year', 'год', type=int); arg(s, 'doi', 'DOI'); arg(s, 'url', 'URL', default='')
    s = command('material-export', 'Выгрузить материал в новый файл без перезаписи')
    arg(s, 'id', 'UUID материала', required=True)
    arg(s, 'root', 'каталог назначения без ссылок', required=True)
    arg(s, 'file', 'относительный путь назначения', required=True)
    s = command('version-restore', 'Восстановить черновик новой версией с сохранением истории')
    s.add_argument('number', type=int, help='номер версии')
    s = command('claim-state', 'Показать ручное решение отдельно от автоматической проверки')
    arg(s, 'claim', 'UUID утверждения', required=True)
    s = command('claim-add', 'Добавить непроверенное утверждение')
    arg(s, 'text', 'текст', required=True); arg(s, 'section', 'UUID раздела')
    s = command('claim-link', 'Связать утверждение с источником')
    arg(s, 'claim', 'UUID утверждения', required=True); arg(s, 'source', 'UUID источника', required=True)
    arg(s, 'locator', 'страница, фрагмент или пояснение', required=True)
    s = command('claim-review', 'Сохранить ручное решение; это не автоматическая научная проверка')
    arg(s, 'claim', 'UUID утверждения', required=True)
    arg(s, 'status', 'статус', choices=('проверено', 'не проверено'), required=True)
    arg(s, 'note', 'кто проверил и на каком основании', required=True)
    s = command('material-add', 'Сохранить исходный файл без разбора и исполнения')
    arg(s, 'root', 'явно разрешённый каталог без символических ссылок', required=True)
    arg(s, 'file', 'относительный путь внутри каталога', required=True)
    s = command('list', 'Показать записи')
    s.add_argument('entity', choices=('sections','sources','claims','evidence','materials','versions'), help='вид записей')
    s = command('version-show', 'Показать сохранённый снимок черновика')
    s.add_argument('number', type=int, help='номер версии')
    command('verify', 'Проверить базу и SHA-256 сохранённых материалов')
    s = command('backup', 'Создать полную резервную копию SQLite')
    s.add_argument('destination', help='новый файл резервной копии')
    s = command('restore', 'Восстановить резервную копию в новый файл', db=False)
    s.add_argument('backup', help='файл резервной копии'); s.add_argument('destination', help='новый файл проекта')
    command('modules', 'Показать ещё не реализованные модули', db=False)
    return p


def run(args):
    c = args.command
    if c == 'modules':
        return {name: 'не реализовано' for name in MODULES}
    if c == 'restore':
        return {'восстановлено': Project.restore(args.backup, args.destination)}
    if c == 'create':
        with Project.create(args.db, args.title, args.topic, args.type, args.author) as p:
            return p.rows('project')[0]
    with Project(args.db) as p:
        if c == 'show': return p.draft()
        if c == 'update':
            p.update(**{k:v for k,v in vars(args).items() if k not in ('command','db') and v is not None})
        elif c == 'section-save': return {'id': p.section(args.title, args.text, args.id, args.position)}
        elif c == 'source-add': return {'id': p.add_source(args.title, args.author, args.year, args.doi, args.url)}
        elif c == 'source-edit': return {'id': p.edit_source(args.id, args.title, args.author, args.year, args.doi, args.url)}
        elif c == 'material-export': return {'выгружено': p.export_material(args.id, args.root, args.file)}
        elif c == 'version-restore': p.restore_version(args.number)
        elif c == 'claim-state': return p.review_state(args.claim)
        elif c == 'claim-add': return {'id': p.add_claim(args.text, args.section)}
        elif c == 'claim-link': p.link(args.claim, args.source, args.locator)
        elif c == 'claim-review': p.review(args.claim, args.status == 'проверено', args.note)
        elif c == 'material-add': return {'id': p.add_material(args.root, args.file)}
        elif c == 'list':
            rows = p.rows(args.entity)
            if args.entity == 'versions':
                return [{k:v for k,v in r.items() if k != 'draft'} for r in rows]
            return rows
        elif c == 'version-show':
            row = p.db.execute('SELECT draft FROM versions WHERE id=?', (args.number,)).fetchone()
            if not row: raise StudioError('Версия не найдена.')
            return json.loads(row[0])
        elif c == 'verify': return p.integrity()
        elif c == 'backup': return {'резервная копия': p.backup(args.destination)}
        return 'Изменения сохранены.'


def main():
    try:
        result = run(parser().parse_args())
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except StudioError as exc:
        print('Ошибка: ' + str(exc), file=sys.stderr)
    except (sqlite3.Error, OSError) as exc:
        print('Ошибка: операция с файлом или базой не выполнена. Проверьте путь, права доступа и формат базы. '
              'Код: ' + type(exc).__name__, file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())

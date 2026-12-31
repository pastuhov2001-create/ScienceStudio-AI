"""Контракты будущих модулей. Реализаций и сетевых вызовов в v0.2 нет."""
from typing import Protocol
from .core import StudioError


class ResearchEngine(Protocol):
    def run(self, draft: dict, task: str) -> dict: ...


class ModelProvider(Protocol):
    def generate(self, prompt: str) -> str: ...


class SourceProvider(Protocol):
    def search(self, query: str) -> list[dict]: ...
    def lookup(self, identifier: str) -> dict: ...


class DocumentImporter(Protocol):
    def parse(self, data: bytes) -> dict: ...


class DocumentExporter(Protocol):
    def render(self, draft: dict) -> bytes: ...


class PublicationProfile(Protocol):
    def validate(self, draft: dict) -> list[str]: ...


MODULES = {
    'PaperOrchestra': ResearchEngine,
    'Codex': ModelProvider, 'Claude Code': ModelProvider, 'Ollama': ModelProvider,
    'Crossref': SourceProvider, 'OpenAlex': SourceProvider,
    'Semantic Scholar': SourceProvider, 'arXiv': SourceProvider, 'PubMed': SourceProvider,
    'Импорт PDF': DocumentImporter, 'Импорт DOCX': DocumentImporter, 'Импорт XLSX': DocumentImporter,
    'Экспорт DOCX': DocumentExporter, 'Экспорт PDF': DocumentExporter, 'Экспорт LaTeX': DocumentExporter,
    'ГОСТ': PublicationProfile, 'Научные журналы': PublicationProfile,
}


def get_adapter(name):
    if name not in MODULES:
        raise StudioError('Неизвестный модуль: ' + name)
    raise StudioError('Модуль «' + name + '» не реализован в версии 0.2.')

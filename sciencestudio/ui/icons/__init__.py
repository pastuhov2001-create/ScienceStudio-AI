"""Оригинальные контурные SVG-иконки ScienceStudio, лицензия MIT."""
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer

PATHS = {
 'overview': '<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
 'projects': '<path d="M3 7V5a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
 'editor': '<path d="M14 3H5v18h14V10M14 3v7h5M8 14h8M8 17h6"/>',
 'materials': '<path d="m8 12 7-7a4 4 0 0 1 6 6L10 21a6 6 0 0 1-8-8L13 2M6 15l9-9"/>',
 'search': '<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
 'sources': '<path d="M12 5C8 2 4 3 2 4v15c4-2 7-1 10 1 3-2 6-3 10-1V4c-2-1-6-2-10 1Zm0 0v15"/>',
 'analysis': '<path d="M3 3v18h18M7 16v-4m5 4V7m5 9v-6"/>',
 'claims': '<path d="m12 2 9 4v6c0 5-5 8-9 10-4-2-9-5-9-10V6ZM8 12l3 3 5-6"/>',
 'assistant': '<path d="m12 2 3 7 7 3-7 3-3 7-3-7-7-3 7-3Z"/>',
 'history': '<path d="M3 11a9 9 0 1 1 2 7M3 4v7h7m2-5v6l4 3"/>',
 'export': '<path d="M12 16V2m-5 5 5-5 5 5M3 14v7h18v-7"/>',
 'backup': '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14c0 4 18 4 18 0V5M3 12c0 4 18 4 18 0"/>',
 'settings': '<circle cx="12" cy="12" r="4"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/>',
 'menu': '<path d="M4 5h16M4 12h16M4 19h16"/>',
 'theme': '<path d="M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10Z"/>',
 'plus': '<path d="M12 4v16M4 12h16"/>',
}


def icon(name, color='#9699A7'):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"><g fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{PATHS[name]}</g></svg>'
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    pix = QPixmap(48, 48)
    pix.fill(__import__('PySide6.QtCore', fromlist=['Qt']).Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    renderer.render(painter)
    painter.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)

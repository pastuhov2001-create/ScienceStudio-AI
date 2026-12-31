"""Единые токены и QSS для всех экранов."""
DARK = dict(sidebar='#191A1F', background='#24252B', card='#2E3038', accent='#7060DC',
            active='#323047', icon='#B4A5FF', text='#FFFFFF', muted='#A7A9B6',
            border='#3B3D47', inactive='#9699A7', success='#6CBF93', warning='#EAB308', error='#EF4444')
LIGHT = dict(sidebar='#F4F5F8', background='#FFFFFF', card='#F7F8FC', accent='#7060DC',
             active='#EAE6FF', icon='#6652C8', text='#202126', muted='#626876',
             border='#E2E4EB', inactive='#697080', success='#28764B', warning='#876300', error='#C52D2D')


def stylesheet(colors, size=14):
    c = colors
    return f'''
    QWidget {{ background: {c['background']}; color: {c['text']}; font-size: {size}px; }}
    QWidget#sidebar {{ background: {c['sidebar']}; border-right: 1px solid {c['border']}; }}
    QWidget#sidebar QLabel {{ background: transparent; }}
    QWidget#navbody {{ background: {c['sidebar']}; }}
    QWidget#navviewport, QScrollArea#navscroll {{ background: {c['sidebar']}; }}
    QWidget#row {{ background: transparent; }}
    QFrame#topbar {{ border-bottom: 1px solid {c['border']}; }}
    QLabel {{ background: transparent; border: none; }}
    QLabel#title {{ font-size: 28px; font-weight: 650; }}
    QLabel#heading {{ font-size: 18px; font-weight: 600; }}
    QLabel#muted {{ color: {c['muted']}; }}
    QLabel#eyebrow {{ color: {c['muted']}; font-size: 11px; font-weight: 600; }}
    QLabel#number {{ font-size: 30px; font-weight: 600; }}
    QLabel#success {{ color: {c['success']}; }}
    QFrame#card {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 14px; }}
    QFrame#card QWidget {{ background: transparent; }}
    QPushButton {{ border: 1px solid {c['border']}; border-radius: 9px; padding: 9px 12px; background: {c['card']}; }}
    QPushButton:hover {{ background: {c['active']}; border-color: {c['accent']}; }}
    QPushButton:pressed {{ background: {c['active']}; }}
    QPushButton:focus {{ border: 1px solid {c['accent']}; }}
    QPushButton:disabled {{ color: {c['muted']}; background: {c['background']}; }}
    QPushButton#primary {{ background: {c['accent']}; color: white; border: none; font-weight: 600; }}
    QPushButton#primary:hover {{ background: #8070EC; }}
    QPushButton#hero {{ background: {c['active']}; border: 1px solid {c['accent']}; text-align: left; padding: 22px; font-size: 19px; font-weight: 600; }}
    QPushButton#nav {{ text-align: left; border: none; background: transparent; padding: 9px 10px; font-size: 13px; }}
    QPushButton#nav:checked {{ background: {c['active']}; color: {c['icon']}; font-weight: 600; }}
    QPushButton#nav:hover {{ background: {c['card']}; }}
    QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox {{ border: 1px solid {c['border']}; border-radius: 8px; padding: 8px; background: {c['card']}; selection-background-color: {c['accent']}; selection-color: white; }}
    QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border-color: {c['accent']}; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox QAbstractItemView {{ background: {c['card']}; selection-background-color: {c['active']}; }}
    QListWidget, QTableWidget {{ background: {c['background']}; border: 1px solid {c['border']}; border-radius: 10px; outline: none; selection-background-color: {c['active']}; selection-color: {c['text']}; }}
    QListWidget::item {{ padding: 10px; border-radius: 6px; }}
    QListWidget::item:selected {{ background: {c['active']}; color: {c['icon']}; }}
    QTableWidget::item {{ padding: 8px; border-bottom: 1px solid {c['border']}; }}
    QHeaderView::section {{ background: {c['card']}; color: {c['muted']}; border: none; padding: 10px; font-size: 12px; }}
    QScrollArea {{ border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 9px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 4px; min-height: 24px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QSplitter::handle {{ background: {c['border']}; width: 1px; }}
    QStatusBar {{ background: {c['sidebar']}; color: {c['muted']}; border-top: 1px solid {c['border']}; font-size: 12px; }}
    QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 6px; }}
    QProgressBar {{ border: none; background: {c['card']}; height: 3px; }}
    QProgressBar::chunk {{ background: {c['accent']}; }}
    '''

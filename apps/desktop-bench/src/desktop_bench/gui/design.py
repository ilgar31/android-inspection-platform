"""Reusable semantic tokens and styled Widgets; no diagnostic behavior."""

from PySide6.QtCore import QByteArray, QSize
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

PRIMARY = "#15803D"
PATHS = {
    "phone": '<rect x="7" y="2" width="10" height="20" rx="3"/><path d="M10 5h4m-3 14h2"/>',
    "check": '<path d="m5 12 4 4L19 6"/>',
    "grid": (
        '<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y='
        '"3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" '
        'height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx'
        '="2"/>'
    ),
    "settings": (
        '<circle cx="12" cy="12" r="4"/><path d="M12 2v3m0 14v3M2 12h3m'
        '14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/>'
    ),
    "help": ('<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 0 1 6 0c0 2-3 2-3 5m0 3h.01"/>'),
    "refresh": ('<path d="M20 7v5h-5M4 17v-5h5m-4-4a8 8 0 0 1 13-3l2 3M4 16l2 3a8 8 0 0 0 13-3"/>'),
    "arrow": '<path d="M5 12h14m-5-5 5 5-5 5"/>',
}


def icon(name, color=PRIMARY, size=22):
    raw = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
        'viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.7" stroke-linecap="round" '
        f'stroke-linejoin="round">{PATHS.get(name, PATHS["grid"])}</svg>'
    )
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill()
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPainter

    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(raw.encode())).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


STYLE = """
QWidget { font-family: 'Inter','Noto Sans','Segoe UI';
    font-size:14px;
    color:#172C23;
    }
QMainWindow, #canvas { background:#F2F7F4;
    }
#sidebar { background:#FFFFFF;
    border-right:1px solid #E1EAE4;
    }
QLabel { background:transparent;
    }
QLabel[role='title'] { font-size:27px;
    font-weight:700;
    }
QLabel[role='heading'] { font-size:18px;
    font-weight:650;
    }
QLabel[role='muted'] { color:#64776C;
    }
QLabel[role='eyebrow'] { color:#15803D;
    font-size:11px;
    font-weight:700;
    }
QLabel[role='notice'] { background:#E8F4EC;
    color:#23643B;
    border:1px solid #D4E7DA;
    border-radius:9px;
    padding:12px;
    }
QLabel[role='error'] { background:#FFF1EC;
    color:#9B3429;
    border:1px solid #F0D8D0;
    border-radius:9px;
    padding:12px;
    }
QFrame[role='card'] { background:#FFFFFF;
    border:1px solid #E0EAE3;
    border-radius:14px;
    }
QPushButton { background:#FFFFFF;
    border:1px solid #D4E0D8;
    border-radius:8px;
    padding:10px 16px;
    font-weight:600;
    }
QPushButton:hover { background:#EDF6F0;
    border-color:#8EB99D;
    }
QPushButton:pressed { background:#DCEEE2;
    }
QPushButton:focus, QComboBox:focus, QLineEdit:focus { border:2px solid #15803D;
    }
QPushButton[role='primary'] { background:#15803D;
    border-color:#15803D;
    color:white;
    }
QPushButton[role='primary']:hover { background:#166534;
    }
QPushButton[role='danger'] { color:#A32D27;
    border-color:#E4C3BC;
    }
QPushButton[role='nav'] { border:none;
    background:transparent;
    text-align:left;
    padding:14px;
    color:#52665A;
    }
QPushButton[role='nav']:checked { background:#DCFCE7;
    color:#15803D;
    }
QPushButton:disabled { background:#F2F5F3;
    border-color:#E6ECE8;
    color:#96A39B;
    }
QLineEdit,QComboBox { background:white;
    border:1px solid #D4E0D8;
    border-radius:8px;
    padding:9px;
    min-height:20px;
    }
QComboBox::drop-down { border:none;
    width:24px;
    }
QProgressBar { background:#E7EEE9;
    border:none;
    border-radius:4px;
    max-height:7px;
    color:transparent;
    }
QProgressBar::chunk { background:#15803D;
    border-radius:4px;
    }
QTableWidget { background:white;
    border:none;
    gridline-color:#EDF1EE;
    selection-background-color:#E8F5EC;
    selection-color:#172C23;
    }
QHeaderView::section { background:#F6F9F7;
    color:#64776C;
    border:none;
    padding:9px;
    font-size:12px;
    }
QScrollArea { border:none;
    background:transparent;
    }
QScrollBar:vertical { width:8px;
    background:transparent;
    }
QScrollBar::handle:vertical { background:#C8D6CD;
    border-radius:4px;
    min-height:30px;
    }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0;
    }
QCheckBox { spacing:9px;
    }
"""


def label(text, role=None):
    widget = QLabel(text)
    if role:
        widget.setProperty("role", role)
    widget.setWordWrap(True)
    return widget


def button(text, role=None, symbol=None):
    widget = QPushButton(text)
    widget.setCursor(
        __import__("PySide6.QtCore", fromlist=["Qt"]).Qt.CursorShape.PointingHandCursor
    )
    if role:
        widget.setProperty("role", role)
    if symbol:
        widget.setIcon(icon(symbol, "white" if role == "primary" else PRIMARY))
        widget.setIconSize(QSize(20, 20))
    return widget


def card(title=None, subtitle=None):
    frame = QFrame()
    frame.setProperty("role", "card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(22, 20, 22, 20)
    layout.setSpacing(14)
    if title:
        layout.addWidget(label(title, "heading"))
    if subtitle:
        layout.addWidget(label(subtitle, "muted"))
    return frame, layout


def row(*widgets):
    layout = QHBoxLayout()
    layout.setSpacing(12)
    for w in widgets:
        layout.addWidget(w)
    return layout

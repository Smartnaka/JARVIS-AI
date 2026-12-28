"""Minimal obsidian black, deep navy, and subtle blue QSS design system for PySide6."""

COLORS = {
    "canvas": "#06090F",
    "sidebar": "#080D17",
    "surface": "#0B111E",
    "surface_alt": "#0F172A",
    "hairline": "#1A2438",
    "hairline_strong": "#25344F",
    "text": "#E6EDF7",
    "text_muted": "#93A4BE",
    "text_dim": "#64748B",
    "accent": "#3B82F6",
    "accent_soft": "#60A5FA",
    "accent_hover": "#2563EB",
    "success": "#22C55E",
    "warning": "#F59E0B",
    "danger": "#EF4444",
}

STYLESHEET = f"""
* {{
    font-family: "Segoe UI", "Inter", system-ui, sans-serif;
    color: {COLORS["text"]};
}}

QMainWindow, QWidget#rootWindow {{
    background-color: {COLORS["canvas"]};
}}

QWidget#sidebar {{
    background-color: {COLORS["sidebar"]};
    border-right: 1px solid {COLORS["hairline"]};
}}

QLabel#brandTitle {{
    font-size: 17px;
    font-weight: 700;
    letter-spacing: 1.5px;
    color: {COLORS["text"]};
}}

QLabel#pageTitle {{
    font-size: 22px;
    font-weight: 600;
    color: {COLORS["text"]};
}}

QLabel#muted {{
    color: {COLORS["text_muted"]};
    font-size: 12px;
}}

QLabel#sectionLabel {{
    color: {COLORS["text_muted"]};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.6px;
}}

QPushButton#navButton {{
    text-align: left;
    padding: 10px 14px;
    border: none;
    border-radius: 8px;
    background: transparent;
    color: {COLORS["text_muted"]};
    font-size: 13px;
    font-weight: 500;
}}

QPushButton#navButton:hover {{
    background-color: {COLORS["surface"]};
    color: {COLORS["text"]};
}}

QPushButton#navButton:checked {{
    background-color: #111E35;
    color: {COLORS["accent_soft"]};
    font-weight: 600;
}}

QPushButton {{
    background-color: {COLORS["surface_alt"]};
    border: 1px solid {COLORS["hairline_strong"]};
    border-radius: 7px;
    padding: 8px 14px;
    font-size: 12px;
    font-weight: 500;
    color: {COLORS["text"]};
}}

QPushButton:hover {{
    border-color: {COLORS["accent"]};
    background-color: #13203A;
}}

QPushButton:pressed {{
    background-color: #0D182C;
}}

QPushButton:disabled {{
    color: {COLORS["text_dim"]};
    border-color: {COLORS["hairline"]};
    background-color: {COLORS["surface"]};
}}

QPushButton#primaryButton {{
    background-color: {COLORS["accent"]};
    border: 1px solid {COLORS["accent"]};
    color: #FFFFFF;
    font-weight: 600;
}}

QPushButton#primaryButton:hover {{
    background-color: {COLORS["accent_hover"]};
    border-color: {COLORS["accent_hover"]};
}}

QPushButton#dangerButton {{
    background-color: #2A1215;
    border: 1px solid #7F1D1D;
    color: #FCA5A5;
}}

QPushButton#dangerButton:hover {{
    background-color: #3B1519;
    border-color: {COLORS["danger"]};
}}

QFrame#panel {{
    background-color: {COLORS["surface"]};
    border: 1px solid {COLORS["hairline"]};
    border-radius: 10px;
}}

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: {COLORS["surface"]};
    border: 1px solid {COLORS["hairline_strong"]};
    border-radius: 7px;
    padding: 8px 10px;
    color: {COLORS["text"]};
    font-size: 13px;
    selection-background-color: {COLORS["accent"]};
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{
    border-color: {COLORS["accent"]};
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}

QListWidget, QTableWidget, QTreeWidget {{
    background-color: {COLORS["surface"]};
    border: 1px solid {COLORS["hairline"]};
    border-radius: 8px;
    gridline-color: {COLORS["hairline"]};
    font-size: 12px;
    outline: none;
}}

QListWidget::item, QTableWidget::item {{
    padding: 7px 10px;
}}

QListWidget::item:selected, QTableWidget::item:selected {{
    background-color: #132341;
    color: {COLORS["text"]};
}}

QHeaderView::section {{
    background-color: {COLORS["sidebar"]};
    color: {COLORS["text_muted"]};
    border: none;
    border-bottom: 1px solid {COLORS["hairline"]};
    padding: 8px 10px;
    font-size: 11px;
    font-weight: 600;
}}

QProgressBar {{
    background-color: {COLORS["sidebar"]};
    border: 1px solid {COLORS["hairline"]};
    border-radius: 5px;
    text-align: center;
    height: 10px;
    color: {COLORS["text_muted"]};
    font-size: 10px;
}}

QProgressBar::chunk {{
    background-color: {COLORS["accent"]};
    border-radius: 4px;
}}

QCheckBox {{
    spacing: 8px;
    font-size: 13px;
    color: {COLORS["text"]};
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: {COLORS["hairline_strong"]};
    border-radius: 4px;
    min-height: 24px;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QSplitter::handle {{
    background-color: {COLORS["hairline"]};
}}
"""

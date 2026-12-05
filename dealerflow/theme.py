from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette

from .fonts import load_fonts


def apply_theme(app, mode, language):
    load_fonts()
    dark = mode == "dark" or (mode == "system" and app.styleHints().colorScheme() == Qt.ColorScheme.Dark)
    color_config = (
        ("#111C28","#182635","#1E3042","#E5EFF8","#A7B9CE","#31465C","#64D9C5","#102B2A","#233C50")
        if dark else
        ("#F1F5F8","#FFFFFF","#EAF3F6","#182A3B","#52677B","#D4DFE7","#116D61","#FFFFFF","#DDECEF")
    )
    background, panel, soft, text, muted, stroke, accent, on_accent, selection = color_config
    danger = "#FF9BA0" if dark else "#A52840"
    alert = "#FFD184" if dark else "#825200"
    hero = "#1D3449" if dark else "#E5F1F2"
    sales_chart = "#52CAB9" if dark else "#117A6F"
    profit_chart = "#A7B8FF" if dark else "#3D55B4"
    palette = QPalette()
    for role, color in {
        "Window":background, "Base":panel, "AlternateBase":soft, "WindowText":text, "Text":text,
        "Button":panel, "ButtonText":text, "PlaceholderText":muted,
        "Highlight":selection, "HighlightedText":text, "ToolTipBase":panel, "ToolTipText":text,
    }.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    app.setStyle("Fusion")
    app.setPalette(palette)
    font = ('"Noto Sans Bengali", "Nirmala UI", "Noto Sans"' if language == "bn"
            else '"Noto Sans", "Noto Sans Bengali", "Segoe UI"')
    app.setStyleSheet(f"""
        QWidget {{ font-family:{font}; font-size:13px; color:{text}; }}
        QMainWindow, QDialog {{ background:{background}; }}
        QFrame#sidebar, QFrame#topbar, QFrame#card, QFrame#surface {{
            background:{panel}; border:1px solid {stroke}; border-radius:12px;
        }}
        QLabel#brand {{ font-size:24px; font-weight:700; color:{accent}; }}
        QLabel#pageTitle, QLabel#formTitle {{ font-size:24px; font-weight:700; }}
        QLabel#metric {{ font-size:23px; font-weight:700; color:{accent}; }}
        QLabel#secondary {{ color:{muted}; }}
        QFrame#dashboardHero {{ background:{hero}; border:1px solid {stroke}; border-radius:12px; }}
        QLabel#companyTitle {{ color:{text}; font-size:25px; font-weight:700; }}
        QLabel#dashboardCounts {{ color:{accent}; font-weight:600; }}
        QLabel#dashboardSection {{ color:{text}; font-size:15px; font-weight:700; }}
        QLabel#dashboardMetric {{ color:{accent}; font-size:24px; font-weight:700; }}
        QLabel#dashboardMetric[negative="true"] {{ color:{danger}; }}
        QLabel#dashboardValue {{ color:{text}; font-weight:600; }}
        QLabel#dashboardValue[alert="true"] {{ color:{alert}; }}
        QLabel#dashboardPosition {{ color:{text}; font-size:17px; font-weight:700; }}
        QFrame#salesSwatch {{ background:{sales_chart}; border-radius:2px; }}
        QFrame#profitSwatch {{ background:{profit_chart}; border-radius:4px; }}
        QLabel#mode {{ color:{accent}; font-weight:600; }}
        QPushButton, QToolButton {{ border:1px solid {stroke}; background:{panel};
            border-radius:7px; padding:7px 12px; text-align:center; }}
        QPushButton:hover, QToolButton:hover {{ background:{soft}; border-color:{accent}; }}
        QPushButton:disabled {{ color:{muted}; }}
        QPushButton#primary, QToolButton#primary {{ background:{accent}; color:{on_accent};
            border:1px solid {accent}; font-weight:600; }}
        QPushButton#dashboardLink {{ background:{soft}; color:{accent}; padding:3px 7px; font-weight:600; }}
        QLineEdit, QComboBox, QDateEdit, QPlainTextEdit, QListWidget {{
            border:1px solid {stroke}; background:{panel}; border-radius:6px; padding:5px 8px; min-height:24px;
        }}
        QComboBox::drop-down, QDateEdit::drop-down {{ width:24px; }}
        QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QPlainTextEdit:focus {{ border-color:{accent}; }}
        QListWidget#navigation {{ border:0; padding:0; }}
        QListWidget#navigation::item {{ padding:12px 10px; margin:2px 0; border-radius:7px; }}
        QListWidget#navigation::item:selected {{ background:{selection}; color:{accent}; font-weight:700; }}
        QTableView, QTableWidget {{ background:{panel}; alternate-background-color:{soft};
            border:1px solid {stroke}; border-radius:7px; gridline-color:{stroke}; }}
        QHeaderView::section {{ background:{soft}; color:{text}; font-weight:600;
            border:0; border-bottom:1px solid {stroke}; padding:8px; }}
        QTableWidget#dashboardTable QHeaderView::section {{ padding:6px 3px; font-size:12px; }}
        QStatusBar {{ color:{muted}; }}
    """)

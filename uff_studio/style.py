"""Shared visual tokens for the X-Gen-Lab engineering workbenches."""

STATE_COLORS = {
    "primary": "#3478ce", "success": "#269a77", "running": "#4c8fe8",
    "warning": "#cf9b45", "danger": "#cf6262", "neutral": "#929dac",
}
DARK = ("#111b28", "#182535", "#edf3fa", "#aab9cd", "#3b4b5d", "#1e2c3d", "#83baff", "#284768")
LIGHT = ("#f3f6fb", "#ffffff", "#14263e", "#495a70", "#d5dee9", "#f3f6fa", "#275fad", "#dbeaff")


def sheet(dark):
    bg, panel, ink, dim, rule, alt, accent, selected = DARK if dark else LIGHT
    return f"""
        QWidget {{color:{ink};font-family:"Inter","Noto Sans CJK SC","Segoe UI",sans-serif;font-size:13px;}}
        QMainWindow,QWidget#page,QStackedWidget,QDialog {{background:{bg};}}
        QWidget#rail {{background:#142238;}}
        QWidget#rail QLabel {{color:#e0efeb;background:transparent;}}
        QLabel#brand {{font-size:20px;font-weight:700;}}
        QLabel#brandSub {{color:#96c8ba;font-size:12px;}}
        QListWidget#nav {{background:#142238;color:#c3d5ec;border:none;outline:0;padding:3px;}}
        QListWidget#nav::item {{padding:6px 0;margin-bottom:3px;border-radius:4px;}}
        QListWidget#nav::item:selected {{background:#24497a;color:#ffffff;font-weight:650;}}
        QLabel#title {{font-size:26px;font-weight:650;}}
        QLabel#section {{font-size:16px;font-weight:650;}}
        QLabel#muted {{color:{dim};}}
        QLabel#metric {{font-size:28px;font-weight:650;color:{accent};}}
        QFrame#card,QWidget#box {{background:{panel};border:1px solid {rule};border-radius:6px;}}
        QLineEdit,QComboBox,QPlainTextEdit,QTextBrowser,QTableView,QTreeWidget {{background:{panel};border:1px solid {rule};
            border-radius:4px;selection-background-color:{selected};selection-color:{ink};}}
        QLineEdit,QComboBox {{padding:6px;min-height:18px;}}
        QTableView,QTreeWidget {{alternate-background-color:{alt};}}
        QTabWidget::pane {{border:1px solid {rule};background:{bg};}}
        QTabBar::tab {{background:{alt};color:{dim};padding:7px 10px;border-top:2px solid transparent;}}
        QTabBar::tab:selected {{background:{panel};color:{ink};border-top-color:{accent};}}
        QTabBar::tab:hover {{color:{ink};}}
        QScrollArea {{border:none;background:{bg};}}
        QScrollBar:vertical {{width:11px;background:{alt};}}
        QScrollBar:horizontal {{height:11px;background:{alt};}}
        QScrollBar::handle {{background:{rule};border-radius:4px;min-height:24px;min-width:24px;}}
        QScrollBar::handle:hover {{background:{dim};}}
        QScrollBar::add-line,QScrollBar::sub-line {{height:0;width:0;}}
        QScrollBar::add-page,QScrollBar::sub-page {{background:transparent;}}
        QHeaderView::section {{background:{alt};color:{dim};padding:7px;border:none;border-bottom:1px solid {rule};}}
        QPushButton,QToolButton {{background:{panel};border:1px solid {rule};padding:7px 11px;border-radius:4px;}}
        QPushButton:hover,QToolButton:hover {{border-color:{accent};}}
        QPushButton:disabled {{color:{dim};background:{alt};}}
        QPushButton#primary {{background:#275fad;color:white;border:1px solid #275fad;font-weight:600;}}
        QPushButton#primary:disabled {{background:{alt};color:{dim};border-color:{rule};}}
        QStatusBar {{min-height:24px;}}
        QDockWidget::title {{background:{alt};color:{dim};padding:6px;}}
        QMenu,QMenuBar,QStatusBar,QToolBar {{background:{panel};}}
        QProgressBar {{border:1px solid {rule};background:{panel};color:{ink};border-radius:3px;text-align:center;min-height:18px;}}
        QProgressBar::chunk {{background:{accent};}}
    """

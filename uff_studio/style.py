def sheet(dark):
    bg, panel, ink, dim, rule, alt, accent, selected = (
        ("#101923", "#17232d", "#ecf3f4", "#a1b3c3", "#34434f", "#1d2b35", "#56c8b4", "#25463f")
        if dark
        else ("#f3f5f6", "#ffffff", "#203039", "#566c76", "#d7e0e1", "#f8faf9", "#087963", "#d9efe7")
    )
    return f"""
        QWidget {{color:{ink};font-family:"Inter","Noto Sans CJK SC","Segoe UI",sans-serif;font-size:13px;}}
        QMainWindow,QWidget#page,QStackedWidget,QDialog {{background:{bg};}}
        QWidget#rail {{background:#142e33;}}
        QWidget#rail QLabel {{color:#e0efeb;background:transparent;}}
        QLabel#brand {{font-size:20px;font-weight:700;}}
        QLabel#brandSub {{color:#96c8ba;font-size:12px;}}
        QListWidget#nav {{background:#142e33;color:#c3d7d3;border:none;outline:0;padding:3px;}}
        QListWidget#nav::item {{padding:11px 9px;margin-bottom:4px;border-radius:4px;}}
        QListWidget#nav::item:selected {{background:#22544e;color:#ffffff;font-weight:650;}}
        QLabel#title {{font-size:26px;font-weight:650;}}
        QLabel#section {{font-size:16px;font-weight:650;}}
        QLabel#muted {{color:{dim};}}
        QLabel#metric {{font-size:28px;font-weight:650;color:{accent};}}
        QFrame#card,QWidget#box {{background:{panel};border:1px solid {rule};border-radius:6px;}}
        QLineEdit,QComboBox,QPlainTextEdit,QTextBrowser,QTableView,QTreeWidget {{background:{panel};border:1px solid {rule};
            border-radius:4px;selection-background-color:{selected};selection-color:{ink};}}
        QLineEdit,QComboBox {{padding:6px;min-height:18px;}}
        QTableView {{alternate-background-color:{alt};}}
        QHeaderView::section {{background:{alt};color:{dim};padding:7px;border:none;border-bottom:1px solid {rule};}}
        QPushButton,QToolButton {{background:{panel};border:1px solid {rule};padding:7px 11px;border-radius:4px;}}
        QPushButton:hover,QToolButton:hover {{border-color:{accent};}}
        QPushButton:disabled {{color:{dim};background:{alt};}}
        QPushButton#primary {{background:#086856;color:white;border:1px solid #086856;font-weight:600;}}
        QDockWidget::title {{background:{alt};color:{dim};padding:6px;}}
        QMenu,QMenuBar,QStatusBar,QToolBar {{background:{panel};}}
        QProgressBar {{border:1px solid {rule};background:{panel};color:{ink};border-radius:3px;text-align:center;min-height:18px;}}
        QProgressBar::chunk {{background:{accent};}}
    """

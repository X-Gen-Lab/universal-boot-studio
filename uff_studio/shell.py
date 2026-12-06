"""Qt workbench chrome. Views and controllers supply the projected objects."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QComboBox, QDockWidget, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QStackedWidget,
    QStyle, QStyleOptionViewItem, QStyledItemDelegate, QToolBar, QTreeWidget, QVBoxLayout, QWidget,
)


class ActivityDelegate(QStyledItemDelegate):
    """The compact rail retains translated labels for keyboard and screen-reader users."""

    def sizeHint(self, option, index):
        return QSize(42, 44)

    def paint(self, painter, option, index):
        cell = QStyleOptionViewItem(option)
        self.initStyleOption(cell, index)
        icon = cell.icon
        cell.icon = type(icon)()
        cell.text = ""
        style = cell.widget.style()
        style.drawControl(QStyle.CE_ItemViewItem, cell, painter, cell.widget)
        x, y = cell.rect.center().x(), cell.rect.center().y()
        icon.paint(painter, x - 10, y - 10, 20, 20)


def dock(window, name, title, area):
    panel = QDockWidget()
    panel.setObjectName(name)
    window.textbind(panel.setWindowTitle, title)
    window.addDockWidget(area, panel)
    return panel


def build_shell(self):
    center = QWidget()
    root = QHBoxLayout(center)
    root.setContentsMargins(0, 0, 0, 0)
    root.setSpacing(0)
    rail = QWidget()
    rail.setObjectName("rail")
    rail.setFixedWidth(54)
    left = QVBoxLayout(rail)
    left.setContentsMargins(4, 6, 4, 6)
    self.nav = QListWidget()
    self.nav.setObjectName("nav")
    self.nav.setItemDelegate(ActivityDelegate(self.nav))
    self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    self.nav.addItems(list(self.pages))
    icons = (QStyle.SP_ComputerIcon, QStyle.SP_DriveHDIcon, QStyle.SP_FileIcon,
             QStyle.SP_DirIcon, QStyle.SP_MediaPlay, QStyle.SP_MessageBoxWarning,
             QStyle.SP_FileDialogDetailedView)
    for index, icon in enumerate(icons):
        self.nav.item(index).setIcon(self.style().standardIcon(icon))
    left.addWidget(self.nav)
    self.objects_dock = dock(self, "objects", "objects", Qt.LeftDockWidgetArea)
    self.objects_tree = QTreeWidget()
    self.objects_tree.setHeaderHidden(True)
    self.objects_tree.itemActivated.connect(self.open_object)
    self.objects_tree.itemClicked.connect(self.open_object)
    self.objects_dock.setWidget(self.objects_tree)
    self.objects_dock.setMinimumWidth(182)
    self.resizeDocks([self.objects_dock], [218], Qt.Horizontal)
    self.stack = QStackedWidget()
    root.addWidget(rail)
    root.addWidget(self.stack, 1)
    self.setCentralWidget(center)
    self.nav.currentRowChanged.connect(self.navigate_to_row)

    bar = QToolBar()
    bar.setObjectName("workspaceBar")
    bar.setMovable(False)
    self.addToolBar(bar)
    bar.setMinimumHeight(46)
    self.worklabel = QPushButton()
    self.worklabel.clicked.connect(self.select_project)
    self.actions.append(self.worklabel)
    bar.addWidget(self.worklabel)
    self.find_object = QLineEdit()
    self.find_object.setMaximumWidth(330)
    self.textbind(self.find_object.setPlaceholderText, "object_search")
    self.find_object.textChanged.connect(self.render_objects)
    self.find_object.returnPressed.connect(self.open_first_object)
    bar.addWidget(self.find_object)
    self.station_badge = QLabel()
    self.station_badge.setObjectName("muted")
    spacer = QWidget()
    spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    bar.addWidget(spacer)
    bar.addWidget(self.station_badge)
    self.languages = QComboBox()
    self.languages.addItem("简体中文", "zh")
    self.languages.addItem("English", "en")
    self.languages.setCurrentIndex(self.languages.findData(self.lang))
    self.languages.currentIndexChanged.connect(self.set_language)
    bar.addWidget(self.languages)
    theme = QPushButton()
    self.textbind(theme.setText, "theme")
    theme.clicked.connect(self.set_theme)
    bar.addWidget(theme)

    self.inspect_dock = dock(self, "inspector", "inspector", Qt.RightDockWidgetArea)
    self.inspector = QPlainTextEdit()
    self.inspector.setReadOnly(True)
    self.inspect_dock.setWidget(self.inspector)
    self.resizeDocks([self.inspect_dock], [300], Qt.Horizontal)

    self.events_dock = dock(self, "events", "log", Qt.BottomDockWidgetArea)
    holder = QWidget()
    body = QVBoxLayout(holder)
    self.search = QLineEdit()
    self.textbind(self.search.setPlaceholderText, "search")
    self.log = QPlainTextEdit()
    self.log.setReadOnly(True)
    self.log.setMaximumBlockCount(250)
    body.addWidget(self.search)
    body.addWidget(self.log)
    self.search.textChanged.connect(self.show_logs)
    self.events_dock.setWidget(holder)
    self.resizeDocks([self.events_dock], [170], Qt.Vertical)
    menu = self.menuBar().addMenu("")
    self.textbind(menu.setTitle, "workspace")
    for key, fn in (
        ("select_workspace", self.switch_workspace),
        ("select_project", self.select_project),
        ("new_project", self.new_project),
        ("choose_station", self.load_station),
        ("select_native", self.choose_native),
    ):
        a = menu.addAction("")
        self.textbind(a.setText, key)
        a.triggered.connect(fn)
        self.actions.append(a)
    self.refresh_action = menu.addAction("")
    self.textbind(self.refresh_action.setText, "refresh")
    self.refresh_action.setShortcut(QKeySequence.Refresh)
    self.refresh_action.triggered.connect(self.refresh)
    view = self.menuBar().addMenu("")
    self.textbind(view.setTitle, "settings")
    view.addAction(self.inspect_dock.toggleViewAction())
    view.addAction(self.objects_dock.toggleViewAction())
    view.addAction(self.events_dock.toggleViewAction())
    self.activity = QLabel()
    self.statusBar().addPermanentWidget(self.activity)
    self.setDockNestingEnabled(True)

def add_page(self, name):
    page = QWidget()
    page.setObjectName("page")
    layout = QVBoxLayout(page)
    layout.setContentsMargins(24, 19, 24, 16)
    layout.setSpacing(12)
    layout.addWidget(self.label(name, "title"))
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setWidget(page)
    self.stack.addWidget(scroll)
    return layout

import html
import json
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableView,
    QWidget,
    QWizard,
    QWizardPage,
)

from uff_tools.api import ImageRequest, RELOCATABLE
from .i18n import tr


class Records(QAbstractTableModel):
    def __init__(self, columns, text):
        super().__init__()
        self.columns, self.text, self.rows = columns, text, []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def headerData(self, section, orientation, role):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.text(self.columns[section])

    def data(self, idx, role):
        if not idx.isValid():
            return None
        key = self.columns[idx.column()]
        value = str(self.rows[idx.row()].get(key, ""))
        if role == Qt.ItemDataRole.ToolTipRole:
            return value
        if role == Qt.ItemDataRole.DisplayRole:
            if key in {"digest", "job"}:
                return value[:14]
            if key in {"created", "updated"}:
                return value[:19].replace("T", " ")
            if key == "state":
                return self.text(value)
            return value

    def replace(self, rows):
        if self.rows != rows:
            self.beginResetModel()
            self.rows = list(rows)
            self.endResetModel()

    def sync(self, rows, key):
        """Reconcile stable row identities without invalidating persistent model indexes."""
        wanted = {key(row) for row in rows}
        if len(wanted) != len(rows):
            raise ValueError("duplicate table row identity")
        for index in range(len(self.rows) - 1, -1, -1):
            if key(self.rows[index]) not in wanted:
                self.beginRemoveRows(QModelIndex(), index, index)
                self.rows.pop(index)
                self.endRemoveRows()
        identities = [key(row) for row in self.rows]
        for index, row in enumerate(rows):
            identity = key(row)
            if index < len(identities) and identities[index] == identity:
                continue
            if identity in identities:
                old = identities.index(identity)
                self.beginMoveRows(QModelIndex(), old, old, QModelIndex(), index)
                self.rows.insert(index, self.rows.pop(old))
                identities.insert(index, identities.pop(old))
                self.endMoveRows()
            else:
                self.beginInsertRows(QModelIndex(), index, index)
                self.rows.insert(index, row)
                identities.insert(index, identity)
                self.endInsertRows()
        previous = None
        for index, row in enumerate(rows):
            if self.rows[index] != row:
                self.rows[index] = row
                if previous is None:
                    previous = index
            elif previous is not None:
                self.changed_rows(previous, index - 1)
                previous = None
        if previous is not None:
            self.changed_rows(previous, len(rows) - 1)

    def changed_rows(self, first, last):
        self.dataChanged.emit(self.index(first, 0), self.index(last, len(self.columns) - 1))


class Table(QTableView):
    def __init__(self, columns, text):
        super().__init__()
        self.records = Records(columns, text)
        self.setModel(self.records)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(36)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.setShowGrid(False)
        self.setAlternatingRowColors(True)

    def chosen(self):
        i = self.currentIndex()
        return self.records.rows[i.row()] if i.isValid() else None

    def sync(self, rows, key):
        self.records.sync(rows, key)
        if rows and not self.currentIndex().isValid():
            self.selectRow(0)

    def replace(self, rows):
        if self.records.rows == rows:
            return
        old = self.chosen()
        self.records.replace(rows)
        if old in rows:
            self.selectRow(rows.index(old))
        elif rows:
            self.selectRow(0)


def picker(text, key, pattern):
    field = QLineEdit()
    button = QPushButton(text("choose"))
    parent = QWidget()
    row = QHBoxLayout(parent)
    row.setContentsMargins(0, 0, 0, 0)
    row.addWidget(field)
    row.addWidget(button)

    def browse():
        path, _ = QFileDialog.getOpenFileName(parent, text(key), "", pattern)
        if path:
            field.setText(path)

    button.clicked.connect(browse)
    return parent, field


class Builder(QWizard):
    def __init__(self, text, parent=None, source_name=None, *, profiles=()):
        super().__init__(parent)
        self.t = text
        self.setWindowTitle(text("build").rstrip("…"))
        self.setWizardStyle(QWizard.ModernStyle)
        self.setMinimumWidth(550)
        self.fields = {}
        for btn, key in (
            (QWizard.NextButton, "next"),
            (QWizard.BackButton, "back"),
            (QWizard.CancelButton, "cancel"),
            (QWizard.FinishButton, "finish"),
        ):
            self.setButtonText(btn, text(key))
        for step in ("input_step", "image_params", "sign_step", "review"):
            page = QWizardPage()
            page.setTitle(text(step))
            form = QFormLayout(page)
            form.setVerticalSpacing(10)
            if step in {"input_step", "sign_step"}:
                key = "file" if step == "input_step" else "signing"
                if key == "signing":
                    note = QLabel(text("sign_note"))
                    note.setWordWrap(True)
                    form.addRow(note)
                control, field = picker(text, key, "*.bin *.hex *.ihex *.elf *.axf" if key == "file" else "*")
                self.fields[key] = field
                if key == "file" and source_name:
                    field.setText(source_name)
                    label = QLabel(source_name)
                    label.setTextFormat(Qt.PlainText)
                    form.addRow(text(key), label)
                else:
                    page.registerField(key + "*", field)
                    form.addRow(text(key), control)
            elif step == "image_params":
                self.board = QComboBox()
                self.board.addItem(text("manual_parameters"), None)
                from .application.profiles import board_parameters
                parameters = {}
                for row, document in profiles:
                    parameters[row["digest"]] = board_parameters(document)
                    self.board.addItem(f"{row['id']} · r{row['revision']}", row["digest"])
                form.addRow(text("board_profile"), self.board)
                defaults = {
                    "vendor": "1",
                    "product": "1",
                    "component": "1",
                    "version": "1.0.0",
                    "counter": "1",
                    "key_id": "1",
                    "link": "relocatable",
                    "capacity": "65536",
                    "envelope": "512",
                    "hw_min": "0",
                    "hw_max": "0xffffffff",
                    "min_boot": "0.0.0",
                }
                for key, default in defaults.items():
                    self.fields[key] = QLineEdit(default)
                    form.addRow(text(key), self.fields[key])
                def select_board():
                    pinned = parameters.get(self.board.currentData(), {})
                    values = dict(pinned)
                    if pinned:
                        values["link"] = "relocatable" if pinned["link_address"] == RELOCATABLE else hex(pinned["link_address"])
                        values["envelope"] = pinned["envelope_size"]
                    for name in defaults:
                        field = self.fields[name]
                        field.setReadOnly(name in values)
                        if name in values:
                            field.setText(str(values[name]))
                self.board.currentIndexChanged.connect(select_board)
            else:
                self.summary = QLabel()
                self.summary.setTextFormat(Qt.PlainText)
                self.summary.setWordWrap(True)
                form.addRow(self.summary)
            self.addPage(page)
        self.currentIdChanged.connect(self.review)

    def review(self, page):
        if page == 3:
            self.summary.setText("\n".join(f"{self.t(k)}   {v.text()}" for k, v in self.fields.items()))

    def values(self):
        d = {k: v.text().strip() for k, v in self.fields.items()}
        address = RELOCATABLE if d["link"] == "relocatable" else int(d["link"], 0)
        request = ImageRequest(
            *(int(d[k], 0) for k in ("vendor", "product", "component", "key_id")),
            d["version"],
            int(d["counter"], 0),
            address,
            int(d["hw_min"], 0),
            int(d["hw_max"], 0),
            int(d["envelope"], 0),
            d["min_boot"],
        )
        return Path(d["file"]), Path(d["signing"]), request, int(d["capacity"], 0)


def report_html(report, lang):
    def loc(k):
        return html.escape(tr(lang, k))

    def esc(o):
        return html.escape(str(o))

    rows = "".join(
        f"<tr><td>{e['seq']}</td><td>{esc(e['at'])}</td><td>{loc(e['kind'])}</td>"
        f"<td><code>{esc(json.dumps(e['data'], ensure_ascii=False))}</code></td></tr>"
        for e in report["events"]
    )
    return (
        f'<!doctype html><html lang="{lang}"><meta charset="utf-8"><title>{loc("report_title")}</title>'
        "<style>body{font:15px system-ui;margin:5%;color:#213b40}td,th{border-bottom:1px solid #ccc;"
        "padding:8px;vertical-align:top;text-align:left}code,pre{overflow-wrap:anywhere;white-space:pre-wrap}"
        "h1{color:#065d52}table{border-collapse:collapse;width:100%}</style>"
        f"<h1>{loc('report_title')}</h1><p>{esc(report['job'])} · {loc(report['state'])}</p>"
        f"<h2>{loc('plan')}</h2><pre>{esc(json.dumps(report['plan'], indent=2, ensure_ascii=False))}</pre>"
        f"<h2>{loc('journal')}</h2><table><tr><th>#</th><th>UTC</th><th>{loc('event')}</th>"
        f"<th>{loc('details')}</th></tr>{rows}</table></html>"
    )

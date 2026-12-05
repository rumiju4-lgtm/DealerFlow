from dataclasses import replace
from datetime import date

from psycopg import errors
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
    QPushButton, QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .actions import LINE_FIELDS
from .db import PERMISSIONS, BusinessError
from .domain import amount, today
from .localization import VALUES


CHOICES = {
    "a4": ("A4","A4"), "80": ("POS 80 mm","POS ৮০ মিমি"), "58": ("POS 58 mm","POS ৫৮ মিমি"),
    "price_version": ("Price","দাম"), "offer": ("Offer","অফার"),
    "demo": ("Demo database","ডেমো ডেটাবেস"), "live": ("Live database","লাইভ ডেটাবেস"),
}


def display_error(parent, t, mistake, detail=False):
    if isinstance(mistake, BusinessError):
        message = t(str(mistake), mistake.bangla)
    elif isinstance(mistake, errors.UniqueViolation):
        message = t("This code or reference already exists.", "এই কোড বা রেফারেন্স আগে থেকেই আছে।")
    elif isinstance(mistake, errors.CheckViolation):
        message = t("A value is outside the permitted range.", "কোনো মান অনুমোদিত সীমার বাইরে।")
    elif isinstance(mistake, errors.LockNotAvailable):
        message = t("This record is being used. Try again shortly.", "এই রেকর্ডের কাজ চলছে। কিছুক্ষণ পরে চেষ্টা করুন।")
    elif isinstance(mistake, ValueError):
        message = t("Check the required fields and number/date formats.",
                    "আবশ্যক ঘর এবং সংখ্যা বা তারিখের ফরম্যাট যাচাই করুন।")
    else:
        message = t("The operation could not be completed. Check the connection and try again.",
                    "কাজটি সম্পন্ন হয়নি। সংযোগ যাচাই করে আবার চেষ্টা করুন।")
    dialog = QMessageBox(QMessageBox.Icon.Warning,QApplication.applicationDisplayName(),message,parent=parent)
    if detail and not isinstance(mistake, BusinessError):
        dialog.setDetailedText(str(mistake))
    dialog.exec()


def date_edit(initial=None):
    widget = QDateEdit(QDate(initial or today()))
    widget.setDisplayFormat("yyyy-MM-dd")
    widget.setCalendarPopup(True)
    return widget


class Form(QDialog):
    def __init__(self, parent, t, title, fields, lookups=None, line_kind=None, defaults=None):
        super().__init__(parent)
        self.t, self.lookups = t, lookups or (lambda key: [])
        self.fields = tuple(replace(field, default=(defaults or {}).get(field.key, field.default)) for field in fields)
        self.line_kind, self.line_items, self.inputs = line_kind, [], {}
        self.result_values = None
        name = QApplication.applicationDisplayName()
        self.setWindowTitle(f"{name} · {title}" if parent and name else title)
        self.resize(690 if line_kind else 550, 660 if line_kind or len(fields)>8 else 430)
        outer = QVBoxLayout(self)
        title_widget = QLabel(title)
        title_widget.setObjectName("formTitle")
        title_widget.setTextFormat(Qt.TextFormat.PlainText)
        title_widget.setWordWrap(True)
        outer.addWidget(title_widget)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        container = QWidget()
        rows = QFormLayout(container)
        rows.setContentsMargins(5, 5, 5, 5)
        rows.setVerticalSpacing(11)
        rows.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        rows.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for field in self.fields:
            control = self.make_input(field)
            self.inputs[field.key] = control
            rows.addRow(t(field.english, field.bangla), control)
        scroll.setWidget(container)
        outer.addWidget(scroll, 2)
        if line_kind:
            outer.addLayout(self.make_lines())
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(t("Continue","এগিয়ে যান"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(t("Cancel","বাতিল"))
        buttons.accepted.connect(self.extract)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

    def make_input(self, field):
        kind, default, t = field.kind, field.default, self.t
        if kind == "date":
            return date_edit(default)
        if kind == "check":
            control = QCheckBox()
            control.setChecked(bool(default))
            return control
        if kind == "grants":
            control = QListWidget()
            control.setMinimumHeight(190)
            for key, pair in PERMISSIONS.items():
                item = QListWidgetItem(t(*pair), control)
                item.setData(Qt.ItemDataRole.UserRole, key)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if key in (default or []) else Qt.CheckState.Unchecked)
            return control
        if kind.startswith("choice:"):
            control = QComboBox()
            items = kind.partition(":")[2].split(",")
            for key in items:
                control.addItem(t(*CHOICES.get(key, (key.replace("_"," ").title(),VALUES.get(key,key)))), key)
            control.setCurrentIndex(max(0, control.findData(default)))
            return control
        if kind.startswith("lookup:"):
            control = QComboBox()
            control.setEditable(True)
            control.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            control.addItem("")
            for code, name in self.lookups(kind.partition(":")[2]):
                control.addItem(code)
                control.setItemData(control.count() - 1, name, Qt.ItemDataRole.ToolTipRole)
            control.setCurrentText(str(default or ""))
            return control
        if kind == "multi":
            control = QPlainTextEdit(str(default or ""))
            control.setMinimumHeight(75)
            return control
        control = QLineEdit("" if default is None else str(default))
        if kind == "secret":
            control.setEchoMode(QLineEdit.EchoMode.Password)
        return control

    def make_lines(self):
        t = self.t
        area = QVBoxLayout()
        self.line_table = QTableWidget(0, len(LINE_FIELDS[self.line_kind]))
        self.line_table.setHorizontalHeaderLabels([t(field.english, field.bangla) for field in LINE_FIELDS[self.line_kind]])
        self.line_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.line_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.line_table.setMinimumHeight(130)
        self.line_table.horizontalHeader().setStretchLastSection(True)
        area.addWidget(self.line_table)
        controls = QHBoxLayout()
        add = QPushButton(t("Add item","পণ্য যোগ করুন"))
        edit = QPushButton(t("Edit item","পণ্য সম্পাদনা"))
        remove = QPushButton(t("Remove item","পণ্য বাদ দিন"))
        add.clicked.connect(lambda: self.edit_line())
        edit.clicked.connect(lambda: self.edit_line(self.line_table.currentRow()))
        remove.clicked.connect(self.remove_line)
        for button in (add, edit, remove):
            controls.addWidget(button)
        controls.addStretch()
        area.addLayout(controls)
        return area

    def edit_line(self, index=None):
        if index == -1:
            return
        dialog = Form(self, self.t, self.t("Item details","পণ্যের তথ্য"), LINE_FIELDS[self.line_kind],
                      self.lookups, defaults=self.line_items[index] if index is not None else None)
        if dialog.exec():
            if index is None:
                self.line_items.append(dialog.result_values)
            else:
                self.line_items[index] = dialog.result_values
            self.show_lines()

    def remove_line(self):
        index = self.line_table.currentRow()
        if index >= 0:
            self.line_items.pop(index)
            self.show_lines()

    def show_lines(self):
        self.line_table.setRowCount(len(self.line_items))
        for index, row in enumerate(self.line_items):
            for column, field in enumerate(LINE_FIELDS[self.line_kind]):
                self.line_table.setItem(index, column, QTableWidgetItem(self.t.value(row[field.key], field.key)))

    def extract(self):
        results = {}
        try:
            for field in self.fields:
                widget = self.inputs[field.key]
                key, kind = field.key, field.kind
                if kind == "date":
                    value = widget.date().toPython()
                elif kind == "check":
                    value = widget.isChecked()
                elif kind == "grants":
                    value = [widget.item(index).data(Qt.ItemDataRole.UserRole) for index in range(widget.count())
                             if widget.item(index).checkState() == Qt.CheckState.Checked]
                elif kind.startswith("choice:"):
                    value = widget.currentData()
                elif kind.startswith("lookup:"):
                    value = widget.currentText().strip()
                elif kind == "multi":
                    value = widget.toPlainText().strip()
                elif kind == "int":
                    value = int(widget.text().strip())
                elif kind == "int?":
                    value = int(widget.text().strip()) if widget.text().strip() else None
                elif kind == "money":
                    value = amount(widget.text().strip())
                elif kind == "date?":
                    value = date.fromisoformat(widget.text().strip()) if widget.text().strip() else None
                else:
                    value = widget.text() if kind == "secret" else widget.text().strip()
                results[key] = value
            if self.line_kind:
                if not self.line_items:
                    raise BusinessError("Add at least one item.", "অন্তত একটি পণ্য যোগ করুন।")
                results["items"] = self.line_items
        except ValueError as mistake:
            display_error(self, self.t, mistake)
            return
        self.result_values = results
        self.accept()

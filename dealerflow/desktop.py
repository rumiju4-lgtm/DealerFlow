import os
import re
import socket
import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from psycopg import sql
from PySide6.QtCore import QObject, QRunnable, QSortFilterProxyModel, QThreadPool, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QPushButton, QStatusBar, QTableView, QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from .actions import ACTIONS, PAGES, REPORT_LABELS, f
from .backups import backup, restore
from .catalog import Catalog, PRODUCT_NAME, company_profile
from .db import Database, DatabaseSettings, prepare_database
from .dashboard import Dashboard, dashboard_export
from .demo import seed_demo
from .domain import ReceiptItem, SaleItem, require, today
from .finance import Finance
from .inventory import Inventory
from .localization import Language
from .opening import import_workbook, workbook
from .preferences import Preferences, load_environment
from .printing import (employee_card, export_card_png, export_pdf, export_table, invoice_document,
                       labels_document, report_document, send_to_printer)
from .reports import ACCESS, MASTERS, Reports
from .sales import Sales
from .theme import apply_theme
from .widgets import Form, date_edit, display_error


def active_theme(app, prefs):
    apply_theme(app, prefs.get("theme", "system"), prefs.get("language", "en"))


def appearance_controls(layout, prefs, on_change):
    t = Language(prefs.get("language", "en"))
    language = QComboBox()
    language.setAccessibleName(t("Language","ভাষা"))
    language.addItem("English", "en")
    language.addItem("বাংলা", "bn")
    language.setCurrentIndex(max(0, language.findData(t.code)))
    theme = QComboBox()
    theme.setAccessibleName(t("Theme","থিম"))
    for label, key in ((t("System theme","সিস্টেম থিম"),"system"),(t("Light","হালকা"),"light"),(t("Dark","গাঢ়"),"dark")):
        theme.addItem(label, key)
    theme.setCurrentIndex(max(0, theme.findData(prefs.get("theme", "system"))))
    language.activated.connect(lambda: on_change("language", language.currentData()))
    theme.activated.connect(lambda: on_change("theme", theme.currentData()))
    layout.addWidget(language)
    layout.addWidget(theme)


def configure(prefs, initial, startup=False):
    t = Language(prefs.get("language", "en"))
    form = Form(None, t, t("Connect DealerFlow to PostgreSQL","PostgreSQL-এ DealerFlow সংযোগ করুন"), (
        f("host","Server address (local or shared LAN)","সার্ভারের ঠিকানা (লোকাল বা ল্যান)",default=initial.host),
        f("port","Port","পোর্ট","int",initial.port),
        f("dbname","Database name","ডেটাবেসের নাম",default=initial.dbname),
        f("user","PostgreSQL username","PostgreSQL ইউজারনেম",default=initial.user),
        f("password","PostgreSQL password (blank uses pgpass)","PostgreSQL পাসওয়ার্ড (খালি থাকলে pgpass)","secret"),
        f("mode","Installation mode","ইনস্টলেশন মোড","choice:demo,live",initial.mode),
        f("company_name","Company name for a new live database","নতুন লাইভ ডেটাবেসের কোম্পানির নাম"),
        f("sslmode","TLS mode","TLS মোড","choice:prefer,require,verify-full",initial.sslmode),
        f("create","Create database if it does not exist","ডেটাবেস না থাকলে তৈরি করুন","check",startup),
        f("admin_password","New app admin password (minimum 10 characters)",
          "নতুন অ্যাপ অ্যাডমিন পাসওয়ার্ড (অন্তত ১০ অক্ষর)","secret"),
    ))
    form.resize(680, 670)
    controls = QHBoxLayout()
    detect = QPushButton(t("Check local PostgreSQL","লোকাল PostgreSQL যাচাই"))
    test = QPushButton(t("Test connection","সংযোগ পরীক্ষা"))
    appearance_controls(controls, prefs, lambda key, value: configure_preferences(form, prefs, key, value))
    controls.addStretch()
    controls.addWidget(detect)
    controls.addWidget(test)
    form.layout().insertLayout(1, controls)

    def check_local():
        port = int(form.inputs["port"].text()) if form.inputs["port"].text().isdigit() else 5432
        if 0 < port <= 65535:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.4):
                    form.inputs["host"].setText("127.0.0.1")
                    QMessageBox.information(form, "DealerFlow", t(
                        "A local server port is open. Use Test connection to verify PostgreSQL login.",
                        "লোকাল সার্ভার পোর্ট খোলা আছে। PostgreSQL লগইন যাচাই করতে সংযোগ পরীক্ষা করুন।"))
                    return
            except OSError:
                pass
        QMessageBox.information(form, "DealerFlow", t("Enter the PostgreSQL server address and port.",
                                                     "PostgreSQL সার্ভারের ঠিকানা ও পোর্ট দিন।"))

    def check_connection():
        try:
            settings = DatabaseSettings(
                host=form.inputs["host"].text().strip(), port=int(form.inputs["port"].text()),
                dbname="postgres" if form.inputs["create"].isChecked() else form.inputs["dbname"].text().strip(),
                user=form.inputs["user"].text().strip(), sslmode=form.inputs["sslmode"].currentData(),
            )
            secret = form.inputs["password"].text() or os.getenv("DEALERFLOW_DB_PASSWORD")
            with psycopg.connect(**settings.parameters(secret)) as connection:
                connection.execute("SELECT 1").fetchone()
            QMessageBox.information(form, "DealerFlow", t("PostgreSQL connection succeeded.", "PostgreSQL সংযোগ সফল।"))
        except Exception as mistake:
            display_error(form, t, mistake, detail=True)

    detect.clicked.connect(check_local)
    test.clicked.connect(check_connection)
    if form.exec() == 2:
        return configure(prefs, initial, startup)
    if not form.result_values:
        return None
    values = form.result_values
    settings = DatabaseSettings.model_validate(values)
    password = values["password"] or os.getenv("DEALERFLOW_DB_PASSWORD")
    prepare_database(settings,password,values["admin_password"],values["create"],company_name=values["company_name"])
    prefs.save(database=settings.model_dump())
    return Database(settings, password)


def configure_preferences(dialog, prefs, key, value):
    prefs.save(**{key:value})
    active_theme(QApplication.instance(), prefs)
    if key == "language":
        dialog.done(2)


def login(db, prefs):
    while True:
        t = Language(prefs.get("language", "en"))
        try:
            company = company_profile(db)["name"]
        except (psycopg.Error, ValueError):
            company = PRODUCT_NAME
        QApplication.setApplicationDisplayName(company)
        dialog = Form(None,t,t(f"Sign in to {company}",f"{company}-এ সাইন ইন করুন"),(
            f("username","Username","ইউজারনেম",default=prefs.get("last_username","admin")),
            f("password","Password","পাসওয়ার্ড","secret"),
        ))
        dialog.resize(510, 280)
        dialog.inputs["password"].setFocus()
        controls = QHBoxLayout()
        appearance_controls(controls, prefs, lambda key,value: configure_preferences(dialog,prefs,key,value))
        change = QPushButton(t("Database settings","ডেটাবেস সেটিংস"))
        change.clicked.connect(lambda: dialog.done(3))
        controls.addWidget(change)
        dialog.layout().insertLayout(1, controls)
        result = dialog.exec()
        if result == 2:
            continue
        if result != 1:
            return result, None
        try:
            session = db.authenticate(**dialog.result_values)
            prefs.save(last_username=session.username)
            return 1, session
        except Exception as mistake:
            display_error(None,t,mistake)


class JobSignals(QObject):
    done = Signal(object)
    failed = Signal(object)


class Job(QRunnable):
    def __init__(self, operation):
        super().__init__()
        self.operation = operation
        self.signals = JobSignals()

    def run(self):
        try:
            self.signals.done.emit(self.operation())
        except Exception as error:
            self.signals.failed.emit(error)


class Window(QMainWindow):
    def __init__(self, db, session, prefs):
        super().__init__()
        self.db, self.session, self.prefs = db, session, prefs
        self.catalog, self.stock = Catalog(db,session), Inventory(db,session)
        self.sales, self.finance, self.reports = Sales(db,session), Finance(db,session), Reports(db,session)
        self.t = Language(prefs.get("language","en"))
        self.page, self.report_key, self.rows, self.current_job = "home", None, [], None
        self.grid_rows = []
        self.filter_dates = today().replace(day=1), today()
        self.dashboard_dates = self.filter_dates
        self.dashboard_period = "month"
        self.dashboard = None
        self.brand = None
        self.reload_company()
        self.setMinimumSize(970, 630)
        self.resize(1290, 790)
        self.setStatusBar(QStatusBar())
        self.schedule = QTimer(self)
        self.schedule.setInterval(60_000)
        self.schedule.timeout.connect(self.run_daily_backup)
        self.schedule.start()
        self.build()

    def allowed_report(self, name):
        permission = MASTERS[name][1] if name in MASTERS else ACCESS[name]
        return self.session.can(permission) or name in {"prices","offers"} and self.session.can("approve_price")

    def reload_company(self):
        self.profile = company_profile(self.db,self.session)
        name = self.profile["name"]
        self.setWindowTitle(name)
        QApplication.setApplicationDisplayName(name)
        if self.brand is not None:
            self.brand.setText(name)
            self.brand.setToolTip(name)

    def build(self):
        t = self.t
        root = QWidget()
        shell = QHBoxLayout(root)
        shell.setContentsMargins(18,18,18,10)
        shell.setSpacing(15)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(192)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(13,13,13,14)
        self.brand = QLabel(self.profile["name"])
        self.brand.setObjectName("brand")
        self.brand.setTextFormat(Qt.TextFormat.PlainText)
        self.brand.setWordWrap(True)
        self.brand.setToolTip(self.profile["name"])
        side.addWidget(self.brand)
        mode = QLabel(t("Demo workspace","ডেমো ওয়ার্কস্পেস") if self.db.settings.mode=="demo" else
                      t("Live workspace","লাইভ ওয়ার্কস্পেস"))
        mode.setObjectName("mode")
        side.addWidget(mode)
        self.navigation = QListWidget()
        self.navigation.setObjectName("navigation")
        self.navigation.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        active_index = 0
        for key, (english,bangla,reports) in PAGES.items():
            actions = ACTIONS.get(key, ())
            if not any(self.allowed_report(report) for report in reports) and not any(
                    self.session.can(action.permission) for action in actions):
                continue
            if key == self.page:
                active_index = self.navigation.count()
            label = t("Dashboard","ড্যাশবোর্ড") if key=="home" else t(english,bangla)
            item = QListWidgetItem(label,self.navigation)
            item.setData(Qt.ItemDataRole.UserRole,key)
        side.addWidget(self.navigation, 1)
        identity = QLabel(self.session.username)
        identity.setObjectName("secondary")
        side.addWidget(identity)
        shell.addWidget(sidebar)
        column = QVBoxLayout()
        column.setSpacing(13)
        header = QFrame()
        header.setObjectName("topbar")
        header_layout = QHBoxLayout(header)
        self.heading = QLabel()
        self.heading.setObjectName("pageTitle")
        header_layout.addWidget(self.heading)
        header_layout.addStretch()
        appearance_controls(header_layout,self.prefs,self.change_preference)
        column.addWidget(header)
        self.content = QVBoxLayout()
        column.addLayout(self.content, 1)
        shell.addLayout(column, 1)
        self.setCentralWidget(root)
        self.navigation.currentItemChanged.connect(self.select_page)
        if self.navigation.count():
            self.navigation.setCurrentRow(active_index)
        else:
            self.heading.setText(t("No workspace access","ওয়ার্কস্পেসের অনুমতি নেই"))
            self.content.addWidget(QLabel(t("Ask your administrator to assign permissions.",
                                            "অ্যাডমিনকে অনুমতি দিতে বলুন।")))

    def change_preference(self, key, value):
        self.prefs.save(**{key:value})
        active_theme(QApplication.instance(),self.prefs)
        if key == "language":
            self.t = Language(value)
            QTimer.singleShot(0, self.build)

    def select_page(self, item):
        if item is None:
            return
        key = item.data(Qt.ItemDataRole.UserRole)
        keep_report = self.report_key if key == self.page else None
        self.page = key
        english,bangla,report_names = PAGES[key]
        t = self.t
        self.heading.setText(t(english,bangla))
        while self.content.count():
            entry = self.content.takeAt(0)
            if entry.widget():
                entry.widget().deleteLater()
        if key == "home":
            self.report_key = "dashboard"
            self.dashboard = Dashboard(self)
            self.content.addWidget(self.dashboard)
            self.dashboard.reload()
            return
        self.dashboard = None
        section = QFrame()
        section.setObjectName("surface")
        box = QVBoxLayout(section)
        box.setContentsMargins(13,13,13,13)
        tools = QHBoxLayout()
        self.report = QComboBox()
        self.report.setAccessibleName(t("Report","রিপোর্ট"))
        for name in report_names:
            if self.allowed_report(name):
                self.report.addItem(t(*REPORT_LABELS[name]),name)
        tools.addWidget(self.report)
        self.start = date_edit(self.filter_dates[0])
        self.end = date_edit(self.filter_dates[1])
        self.start.setAccessibleName(t("From date","শুরুর তারিখ"))
        self.end.setAccessibleName(t("To date","শেষ তারিখ"))
        tools.addWidget(self.start)
        tools.addWidget(self.end)
        refresh = QPushButton(t("Refresh","রিফ্রেশ"))
        refresh.clicked.connect(self.refresh)
        tools.addWidget(refresh)
        tools.addStretch(1)
        actions = QToolButton()
        actions.setText(t("New action","নতুন কাজ"))
        actions.setObjectName("primary")
        menu = QMenu(actions)
        for action in ACTIONS.get(key,()):
            if self.session.can(action.permission):
                item = QAction(t(action.english,action.bangla),menu)
                item.triggered.connect(lambda checked=False,selected=action: self.handle_action(selected))
                menu.addAction(item)
        if not menu.isEmpty():
            actions.setMenu(menu)
            actions.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            tools.addWidget(actions)
        box.addLayout(tools)
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("Search this table","এই টেবিলে খুঁজুন"))
        tools.addWidget(self.search, 1)
        self.period = QComboBox()
        self.period.addItem(t("Date range","তারিখের সীমা"),0)
        for name,translation,months in (("Monthly","মাসিক",1),("Quarterly","ত্রৈমাসিক",3),
                                        ("Half-yearly","ষান্মাসিক",6)):
            self.period.addItem(t(name,translation),months)
        self.period.activated.connect(self.adjust_period)
        tools.addWidget(self.period)
        self.detail_button = QPushButton(t("P&L entries","লাভ-ক্ষতির লেনদেন"))
        self.detail_button.clicked.connect(self.show_profit_detail)
        tools.addWidget(self.detail_button)
        for label,translation,format in (("Excel","এক্সেল","xlsx"),("PDF","পিডিএফ","pdf")):
            button = QPushButton(t(label,translation))
            button.clicked.connect(lambda checked=False, output=format: self.export_report(output))
            tools.addWidget(button)
        box.addLayout(tools)
        self.summary = QWidget()
        self.metrics = QGridLayout(self.summary)
        self.metrics.setContentsMargins(0,5,0,5)
        box.addWidget(self.summary)
        self.grid = QTableView()
        self.grid.setAlternatingRowColors(True)
        self.grid.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.grid.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.grid.setSortingEnabled(True)
        self.grid.verticalHeader().setVisible(False)
        self.grid.horizontalHeader().setStretchLastSection(True)
        self.proxy = QSortFilterProxyModel(self.grid)
        self.proxy.setFilterKeyColumn(-1)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setSortRole(Qt.ItemDataRole.UserRole)
        self.grid.setModel(self.proxy)
        self.search.textChanged.connect(self.proxy.setFilterFixedString)
        box.addWidget(self.grid, 1)
        self.content.addWidget(section)
        self.report.setCurrentIndex(max(0,self.report.findData(keep_report)))
        self.report.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def adjust_period(self):
        size = self.period.currentData()
        if size:
            end = self.end.date().toPython()
            month = ((end.month - 1) // size) * size + 1
            first = date(end.year,month,1)
            next_year, next_index = divmod(end.year * 12 + month - 1 + size, 12)
            last = date(next_year,next_index + 1,1) - timedelta(days=1)
            self.start.setDate(first)
            self.end.setDate(last)
        self.refresh()

    def show_today_profit(self):
        self.open_report("finance","profit",dates=(today(),today()))

    def show_profit_detail(self):
        self.open_report("finance","expenses")

    def open_report(self,page,report,dates=None):
        if not self.allowed_report(report):
            return
        if dates:
            self.filter_dates = dates
        for index in range(self.navigation.count()):
            if self.navigation.item(index).data(Qt.ItemDataRole.UserRole) == page:
                self.navigation.setCurrentRow(index)
                if dates:
                    self.start.setDate(dates[0])
                    self.end.setDate(dates[1])
                target = self.report.findData(report)
                if self.report.currentIndex() == target:
                    self.refresh()
                else:
                    self.report.setCurrentIndex(target)
                return

    def refresh(self):
        if self.page == "home":
            self.dashboard.reload()
            return
        key = self.report.currentData()
        self.report_key = key
        self.period.setVisible(key == "rewards")
        self.detail_button.setVisible(key == "profit")
        t = self.t
        self.filter_dates = self.start.date().toPython(), self.end.date().toPython()
        try:
            require(self.filter_dates[0] <= self.filter_dates[1],
                    "The end date must follow the start date.", "শেষ তারিখ শুরুর তারিখের আগে হতে পারে না।")
            self.reload_company()
            self.rows = self.reports.table(key,*self.filter_dates) if key else []
            self.grid_rows = [] if key=="profit" else self.rows
        except Exception as error:
            self.rows, self.grid_rows = [], []
            display_error(self,t,error)
        self.grid.setVisible(key!="profit")
        old = self.proxy.sourceModel()
        model = QStandardItemModel(self.proxy)
        if self.grid_rows:
            model.setHorizontalHeaderLabels([t.column(key) for key in self.grid_rows[0]])
            for row in self.grid_rows:
                items = []
                for column,value in row.items():
                    cell = QStandardItem(t.value(value,column))
                    cell.setData(float(value) if isinstance(value,(int,float,Decimal)) else t.value(value,column),
                                 Qt.ItemDataRole.UserRole)
                    items.append(cell)
                model.appendRow(items)
        self.proxy.setSourceModel(model)
        if old is not None:
            old.deleteLater()
        self.grid.resizeColumnsToContents()
        for section in range(model.columnCount()):
            self.grid.setColumnWidth(section,min(290,max(86,self.grid.columnWidth(section))))
        while self.metrics.count():
            self.metrics.takeAt(0).widget().deleteLater()
        self.summary.setVisible(key=="profit" and bool(self.rows))
        if key=="profit" and self.rows:
            for index,(metric,value) in enumerate(self.rows[0].items()):
                card = QFrame()
                card.setObjectName("card")
                inside = QVBoxLayout(card)
                caption = QLabel(t.column(metric))
                caption.setObjectName("secondary")
                amount = QLabel(t.value(value))
                amount.setObjectName("metric")
                inside.addWidget(caption)
                inside.addWidget(amount)
                self.metrics.addWidget(card,index//4,index%4)
        self.statusBar().showMessage(t(f"{len(self.rows):,} rows",f"{len(self.rows):,}টি রেকর্ড"))

    def lookup(self, name):
        kinds = {"warehouse","supplier","customer","employee","product"}
        if name not in kinds:
            return []
        source = "location" if name == "warehouse" else name
        code = "sku" if name == "product" else "code"
        query = sql.SQL("SELECT {},name FROM {} {} ORDER BY 1 LIMIT 3000").format(
            sql.Identifier(code),sql.Identifier(source),sql.SQL("WHERE kind='warehouse'") if name=="warehouse" else sql.SQL("")
        )
        with self.db.transaction(self.session) as connection:
            return [(row[code],row["name"]) for row in connection.execute(query)]

    def output_filename(self, key, extension):
        prefix = re.sub(r'[<>:"/\\|?*\x00-\x1f]',"_",self.profile["name"]).strip(" .")[:72]
        return f"{prefix or PRODUCT_NAME}-{key}.{extension}"

    def export_report(self, format):
        if self.rows:
            self.export_rows(self.rows,self.t(*REPORT_LABELS[self.report_key]),self.report_key,
                             format,self.filter_dates)

    def export_dashboard(self, format):
        if self.dashboard and self.dashboard.data:
            self.export_rows(dashboard_export(self.dashboard.data,self.profile,self.t),
                             self.t(*PAGES["home"][:2]),"management-dashboard",format,self.dashboard_dates)

    def export_rows(self, rows, title, key, format, dates):
        t = self.t
        path,_ = QFileDialog.getSaveFileName(self,title,self.output_filename(key,format),
                                            f"{format.upper()} (*.{format})")
        if path:
            try:
                self.reload_company()
                start,end = dates
                title = f"{title} · {start} – {end}"
                name = self.profile["name"]
                if format=="xlsx":
                    export_table(rows,t,title,path,company=name)
                else:
                    paper = "a4-landscape" if len(rows[0])>8 else "a4"
                    export_pdf(report_document(title,rows,t,company=name),path,paper)
            except Exception as error:
                display_error(self,t,error,detail=True)

    def selected(self):
        if self.page=="home":
            return {}
        index = self.grid.currentIndex()
        return self.grid_rows[self.proxy.mapToSource(index).row()] if index.isValid() else {}

    def defaults(self, target):
        row = self.selected()
        if target=="company":
            self.reload_company()
            return self.profile if "address" in self.profile else {}
        if target=="user" and row.get("username"):
            with self.db.transaction(self.session,"admin") as connection:
                grants = connection.execute(
                    "SELECT permission FROM app_grant g JOIN app_user u ON u.id=g.user_id WHERE u.username=%s",
                    (row["username"],),
                ).fetchall()
            return {"username":row["username"],"grants":[grant["permission"] for grant in grants],
                    "active":row["active"]}
        if target in {"print_invoice","cancel"} and self.report_key=="invoices":
            return {"invoice":row.get("id")}
        if target in {"labels","return_goods","repay","approve"}:
            reports = {"labels":"receipts","return_goods":"invoice_lines","repay":"loans"}
            if target=="approve" and self.report_key in {"prices","offers"}:
                return {"identifier":row.get("id"),"kind":"offer" if self.report_key=="offers" else "price_version"}
            if reports.get(target)==self.report_key:
                return {"identifier":row.get("id")}
        if target=="card" and self.report_key=="employee":
            return {"employee":row.get("code")}
        if target=="close_shift" and self.report_key=="shifts":
            return {"shift":row.get("id")}
        return {}

    def edit_company(self):
        self.handle_action(next(action for action in ACTIONS["setup"] if action.target=="company"))

    def handle_action(self, action):
        t = self.t
        if self.current_job:
            self.statusBar().showMessage(t("Wait for the current job to finish.","চলমান কাজ শেষ হওয়া পর্যন্ত অপেক্ষা করুন।"),4000)
            return
        try:
            values = {}
            if action.fields:
                form = Form(self,t,t(action.english,action.bangla),action.fields,self.lookup,action.lines,
                            self.defaults(action.target))
                if not form.exec():
                    return
                values = form.result_values
            if action.target in {"cancel","close_shift","close_day","restore"}:
                answer = QMessageBox.question(self,t(action.english,action.bangla),
                    t("Confirm posting this operation?","এই কার্যক্রম পোস্ট করা নিশ্চিত করবেন?"))
                if answer != QMessageBox.StandardButton.Yes:
                    return
            result = self.dispatch(action.target,values)
            if result is not None:
                self.refresh()
                self.statusBar().showMessage(t(f"Completed · {result}",f"সম্পন্ন · {result}"),9000)
        except Exception as error:
            display_error(self,t,error,detail=self.session.administrator)

    def dispatch(self,target,v):
        if target in {"product","customer","supplier","employee"}:
            return self.catalog.save_master(target,v)
        if target=="location":
            return self.catalog.location(v["code"],v["name"],v["kind"],v["link"])
        if target=="user":
            return self.catalog.save_user(**v)
        if target=="company":
            self.catalog.company(**v)
            self.reload_company()
            return self.profile["name"]
        if target in {"price","offer","review"}:
            operation = {"price":self.catalog.propose_price,"offer":self.catalog.propose_offer,"review":self.catalog.review}
            return operation[target](**v) or "✓"
        if target=="approve":
            self.catalog.approve(**v)
            return v["identifier"]
        if target=="receive":
            key, boxes = self.stock.receive(v["supplier"],v["location"],v["reference"],v["day"],
                                            [ReceiptItem.model_validate(row) for row in v["items"]])
            return f"GRN {key} / {len(boxes)}"
        if target in {"order","invoice"}:
            lines = [SaleItem.model_validate(row) for row in v["items"]]
            if target=="order":
                return self.sales.order(v["customer"],v["employee"],v["day"],lines)
            return self.sales.invoice(v["customer"],v["location"],v["day"],v["due"],lines,
                                      v["shift"],v["order"],v["override"],v["method"],v["payment"])
        if target=="move":
            return self.stock.move(v["boxes"].splitlines(),v["day"],v["action"],v["target"],v["shift"])
        if target=="claim":
            return self.stock.claim(**v)
        if target=="open_shift":
            return self.stock.open_shift(**v)
        if target=="close_shift":
            return self.stock.close_shift(v["shift"],v["counted"],v["note"])
        if target=="cancel":
            self.sales.cancel(v["invoice"],v["day"],v["note"])
            return v["invoice"]
        if target=="return_goods":
            return self.sales.return_goods(v["identifier"],v["location"],v["day"],v["quantity"],v["paid_qty"],v["reason"])
        if target=="payment":
            return self.finance.payment(v["customer"],v["day"],v["kind"],
                "advance" if v["kind"]=="apply_advance" else v["method"],v["value"],v["invoice"],v["shift"],v["reference"])
        if target=="cash":
            v["amount_value"] = v.pop("value")
            return self.finance.cash(**v)
        if target=="loan":
            return self.finance.loan(**v)
        if target=="repay":
            return self.finance.repay(**v)
        if target=="general":
            return self.finance.general_entry(v["day"],v["debit"],v["credit"],v["value"],v["note"])
        if target=="close_day":
            self.finance.close_day(v["day"])
            return v["day"]
        if target in {"labels","print_invoice","card"}:
            return self.print_action(target,v)
        return self.setup_action(target,v)

    def print_action(self,target,v):
        t = self.t
        self.reload_company()
        company = self.profile["name"]
        paper = v.get("paper","a4")
        if target=="labels":
            rows = self.reports.labels(v["identifier"])
            require(rows,"No labels found for this receipt.","এই রিসিপ্টের লেবেল পাওয়া যায়নি।")
            doc = labels_document(rows,t,paper,company=company)
        elif target=="print_invoice":
            doc = invoice_document(self.reports.invoice(v["invoice"]),t,paper)
        else:
            worker = self.reports.employee(v["employee"])
            photo,_ = QFileDialog.getOpenFileName(self,t("Select optional employee photo","কর্মীর ছবি বেছে নিন (ঐচ্ছিক)"),
                                                  "",t("Images","ছবি")+" (*.png *.jpg *.jpeg)")
            doc = employee_card(worker,t,photo or None,company=company)
        preview = QDialog(self)
        preview.setWindowTitle(f"{company} · {t('Print preview','প্রিন্ট প্রিভিউ')}")
        preview.resize(710,640)
        layout = QVBoxLayout(preview)
        screen = QTextBrowser()
        screen.setStyleSheet("background:#fff;color:#162535")
        screen.setDocument(doc)
        layout.addWidget(screen)
        controls = QHBoxLayout()
        filename = target
        options = [(t("Print","প্রিন্ট"),lambda: send_to_printer(doc,preview,paper)),
                   (t("Save PDF","পিডিএফ সেভ করুন"),lambda: self.save_doc(doc,filename,"pdf",paper))]
        if target=="card":
            options.append((t("Save PNG","পিএনজি সেভ করুন"),lambda: self.save_doc(doc,filename,"png",paper)))
        for label,operation in options:
            button = QPushButton(label)
            button.clicked.connect(operation)
            controls.addWidget(button)
        controls.addStretch()
        layout.addLayout(controls)
        preview.exec()

    def save_doc(self,doc,filename,format,paper):
        path,_ = QFileDialog.getSaveFileName(self,self.profile["name"],self.output_filename(filename,format),
                                            format.upper()+f" (*.{format})")
        if path:
            try:
                export_card_png(doc,path) if format=="png" else export_pdf(doc,path,paper)
            except Exception as error:
                display_error(self,self.t,error,detail=True)

    def setup_action(self,target,v):
        t = self.t
        if target=="opening":
            path,_ = QFileDialog.getOpenFileName(self,t("Choose opening workbook","প্রারম্ভিক ওয়ার্কবুক বেছে নিন"),"","Excel (*.xlsx)")
            return import_workbook(self.db,self.session,path,v["day"],v["reference"]) if path else None
        if target=="opening_template":
            path,_ = QFileDialog.getSaveFileName(self,self.profile["name"],self.output_filename("Opening","xlsx"),
                                                "Excel (*.xlsx)")
            if path:
                workbook(path)
                return path
        if target=="demo":
            self.background(lambda: self.load_demo())
        if target=="backup":
            destination = QFileDialog.getExistingDirectory(self,t("Backup folder","ব্যাকআপ ফোল্ডার"),self.backup_folder)
            if destination:
                self.background(lambda: backup(self.db,destination,self.prefs.get("retention",14),session=self.session))
        if target=="restore":
            archive,_ = QFileDialog.getOpenFileName(self,t("Choose a trusted backup","বিশ্বস্ত ব্যাকআপ বেছে নিন"),
                                                   self.backup_folder,"PostgreSQL (*.dump)")
            if archive:
                self.background(lambda: restore(self.db,self.session,archive,v["destination"]))
        if target=="backup_settings":
            form = Form(self,t,t("Automatic backup","স্বয়ংক্রিয় ব্যাকআপ"),(
                f("enabled","Schedule backups while this workstation is signed in",
                  "এই ওয়ার্কস্টেশন সাইন ইন থাকলে নির্ধারিত সময়ে ব্যাকআপ নিন","check",self.prefs.get("auto_backup",False)),
                f("clock","Daily time in Dhaka (HH:MM)","ঢাকা সময় (HH:MM)",default=self.prefs.get("backup_time","20:00")),
                f("folder","Backup folder","ব্যাকআপ ফোল্ডার",default=self.backup_folder),
                f("retain","Retention in days","কত দিন ব্যাকআপ থাকবে","int",self.prefs.get("retention",14)),
            ))
            if form.exec():
                values = form.result_values
                clock = time.fromisoformat(values["clock"])
                require(clock.tzinfo is None and values["folder"] and 1<=values["retain"]<=3650,
                        "Enter a folder, local backup time and valid retention.",
                        "ব্যাকআপ ফোল্ডার, লোকাল সময় ও সঠিক সংরক্ষণ মেয়াদ দিন।")
                self.prefs.save(auto_backup=values["enabled"],backup_time=values["clock"],retention=values["retain"],
                                backup_folder=values["folder"])
                self.run_daily_backup()
                return "✓"
        return None

    @property
    def backup_folder(self):
        return self.prefs.get("backup_folder",str(self.prefs.directory/"backups"))

    def load_demo(self):
        target = demo_file(self.prefs)
        return seed_demo(self.db,target)

    def background(self, operation):
        if self.current_job:
            return
        self.statusBar().showMessage(self.t("Working…","কাজ চলছে…"))
        job = Job(operation)
        job.signals.done.connect(self.background_done)
        job.signals.failed.connect(self.background_failed)
        self.current_job = job
        QThreadPool.globalInstance().start(job)

    def background_done(self, value):
        self.current_job = None
        self.refresh()
        message = self.t("Completed","সম্পন্ন")
        if value is not None:
            message += " · "+str(value)
        self.statusBar().showMessage(message,9000)

    def background_failed(self, error):
        self.current_job = None
        display_error(self,self.t,error,detail=self.session.administrator)

    def run_daily_backup(self):
        if self.current_job or not self.prefs.get("auto_backup") or not self.session.can("backup"):
            return
        now = datetime.now(ZoneInfo("Asia/Dhaka"))
        if now.time() < time.fromisoformat(self.prefs.get("backup_time","20:00")):
            return
        def scheduled_backup():
            return backup(self.db,self.backup_folder,self.prefs.get("retention",14),
                          scheduled=now.date(),session=self.session)
        self.background(scheduled_backup)

    def closeEvent(self,event):
        if self.current_job:
            self.statusBar().showMessage(self.t("Wait for the current job to finish.",
                                                "চলমান কাজ শেষ হওয়া পর্যন্ত অপেক্ষা করুন।"),4000)
            event.ignore()
        else:
            super().closeEvent(event)


def demo_file(prefs):
    output = prefs.directory / "demo-output"
    output.mkdir(parents=True,exist_ok=True)
    return output / "dealerflow-opening.xlsx"


def main():
    load_environment()
    app = QApplication(sys.argv)
    app.setApplicationName("DealerFlow")
    prefs = Preferences()
    active_theme(app,prefs)
    app.styleHints().colorSchemeChanged.connect(
        lambda: active_theme(app,prefs) if prefs.get("theme","system")=="system" else None)
    saved = prefs.get("database")
    initial = DatabaseSettings.model_validate(saved or {})
    db = None
    if saved:
        password = os.getenv("DEALERFLOW_DB_PASSWORD")
        try:
            prepare_database(initial,password)
            db = Database(initial,password)
        except (psycopg.Error, ValueError):
            pass
    while True:
        if db is None:
            try:
                db = configure(prefs,initial,startup=not saved)
            except Exception as error:
                display_error(None,Language(prefs.get("language","en")),error,detail=True)
                continue
            if db is None:
                return 0
        try:
            if db.settings.mode=="demo":
                target = demo_file(prefs)
                seed_demo(db,target if not target.exists() else None)
        except Exception as error:
            display_error(None,Language(prefs.get("language","en")),error,detail=True)
        result, session = login(db,prefs)
        if session:
            break
        db.close()
        if result != 3:
            return 0
        initial = db.settings
        db = None
    window = Window(db,session,prefs)
    window.show()
    try:
        return app.exec()
    finally:
        db.close()

from datetime import timedelta

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .actions import REPORT_LABELS
from .domain import today
from .widgets import date_edit, display_error


SECTIONS = (
    ("profit", "Profit and loss", "লাভ-ক্ষতি",
     ("gross_sales", "returns", "net_sales", "cogs", "gross_profit", "write_off", "opex",
      "other_income", "net_profit", "margin")),
    ("balances", "Cash and outstanding balances", "নগদ ও বকেয়া হিসাব",
     ("cash", "bank", "mobile", "available_funds", "trade_due", "overdue", "supplier_due",
      "advance", "loan_principal", "net_tax")),
    ("stock", "Inventory", "গুদাম ও স্টক",
     ("stock_value", "sellable", "sr_pieces", "quarantine_pieces", "near_expiry_pieces",
      "expired_pieces", "out_of_stock")),
    ("period", "Business activity", "ব্যবসার কার্যক্রম",
     ("invoices", "collection", "advances_received", "orders", "grns", "purchases",
      "return_lines", "supplier_claims", "shifts", "sr_cash_variance")),
    ("attention", "Follow-up and controls", "ফলো-আপ ও নিয়ন্ত্রণ",
     ("open_orders", "open_shifts", "pending_prices", "pending_offers", "overdue_installments",
      "day_closed", "last_backup")),
)
TABLES = (
    ("warehouses", "Warehouse position", "গুদামভিত্তিক স্টক", ("name", "sellable", "quarantine_pieces", "stock_value"),
     ("stock", "stock")),
    ("srs", "Sales representative activity", "এসআর-এর কার্যক্রম", ("name", "shift_close_ratio", "sold", "returned", "collection"),
     ("stock", "shifts")),
    ("products", "Top products by net pieces", "নিট বিক্রিতে শীর্ষ পণ্য", ("sku", "name", "pieces", "net_sales"),
     ("sales", "invoice_lines")),
    ("rewards", "Top customers by margin contribution", "মার্জিনে শীর্ষ গ্রাহক", ("name", "volume", "net_sales", "contribution"),
     ("finance", "rewards")),
)
SHORT_HEADERS = {
    "stock_value":("Value","মূল্য"),
    "quarantine_pieces":("Quarantine","কোয়ারেন্টিন"),
    "sellable":("Usable","বিক্রয়যোগ্য"),
    "shift_close_ratio":("Closed / all","বন্ধ / মোট"),
    "returned":("Returns","ফেরত"),
    "collection":("Collected","আদায়"),
    "net_sales":("Net sales","নিট বিক্রি"),
    "contribution":("Margin","মার্জিন"),
}
MONEY = {
    "gross_sales", "returns", "net_sales", "cogs", "gross_profit", "write_off", "opex",
    "other_income", "net_profit", "cash", "bank", "mobile", "available_funds", "trade_due",
    "overdue", "supplier_due", "advance", "loan_principal", "net_tax", "stock_value",
    "collection", "advances_received", "purchases", "sr_cash_variance", "contribution",
}


def metric_text(t, key, value):
    if key == "day_closed":
        return t("Closed", "বন্ধ") if value else t("Open", "খোলা")
    if key == "last_backup" and value is None:
        return t("No successful backup recorded", "সফল ব্যাকআপের রেকর্ড নেই")
    if key == "margin":
        return f"{value:,.2f}%" if value is not None else "—"
    return f"{value:,.2f}" if key in MONEY else t.value(value,key)


def dashboard_export(data, profile, t):
    rows = []

    def append(section, metric, value, unit=""):
        rows.append({"section":section,"metric":metric,"value":value,"unit":unit})

    name = t("Company profile", "কোম্পানি প্রোফাইল")
    for key, label in (("name",t("Company","কোম্পানি")), ("address",t("Address","ঠিকানা")),
                       ("contact",t("Contact","যোগাযোগ")), ("tax_reference",t("Tax reference","কর রেফারেন্স"))):
        if profile.get(key):
            append(name,label,profile[key])
    for key,value in data["company_counts"].items():
        append(name,t.column(key),value)
    for group, en, bn, keys in SECTIONS:
        for key in keys:
            value = data[group][key]
            if key in {"day_closed","last_backup"}:
                value = metric_text(t,key,value)
            append(t(en,bn),t.column(key),value,"BDT" if key in MONEY else "%" if key=="margin" else "")
    for key, en, bn, fields, _ in TABLES:
        for entry in data[key]:
            label = entry.get("name") or entry.get("code") or entry.get("sku")
            for field in fields:
                if field not in {"name","code","sku"}:
                    append(t(en,bn),f"{label} · {t.column(field)}",entry[field],"BDT" if field in MONEY else "")
    for entry in data["trend"]:
        label = f"{entry['start_on']} – {entry['end_on']}"
        for field in ("net_sales","net_profit"):
            append(t("Period trend","সময়ভিত্তিক প্রবণতা"),f"{label} · {t.column(field)}",entry[field],"BDT")
    return rows


def text_label(text, style=None):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    if style:
        label.setObjectName(style)
    return label


def panel(title=None, style="card"):
    frame = QFrame()
    frame.setObjectName(style)
    body = QVBoxLayout(frame)
    body.setContentsMargins(15,13,15,13)
    body.setSpacing(9)
    if title:
        body.addWidget(text_label(title,"dashboardSection"))
    return frame,body


class Trend(QWidget):
    def __init__(self, rows, t):
        super().__init__()
        self.rows, self.t = rows,t
        self.setMinimumHeight(145)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setAccessibleName(t("Net sales and net profit trend","নিট বিক্রি ও লাভ-ক্ষতির প্রবণতা"))
        self.bars = QRectF()

    def paintEvent(self,event):
        if not self.rows or self.width()<100:
            return
        canvas = QPainter(self)
        canvas.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.palette()
        dark = palette.color(palette.ColorRole.Window).lightness()<128
        teal = QColor("#52CAB9" if dark else "#117A6F")
        blue = QColor("#A7B8FF" if dark else "#3D55B4")
        grid = QColor("#354A62" if dark else "#D9E4EC")
        text = palette.color(palette.ColorRole.WindowText)
        high = max(0, *(max(float(r["net_sales"]),float(r["net_profit"])) for r in self.rows))
        low = min(0, *(min(float(r["net_sales"]),float(r["net_profit"])) for r in self.rows))
        if high==low:
            high = 1
        left = max(47, canvas.fontMetrics().horizontalAdvance(f"{low:,.0f}")+10,
                   canvas.fontMetrics().horizontalAdvance(f"{high:,.0f}")+10)
        self.bars = chart = QRectF(left,12,self.width()-left-12,self.height()-41)
        if chart.width()<=0:
            return

        def plot_y(value):
            return chart.bottom() - (float(value)-low)/(high-low)*chart.height()

        levels = sorted({low,(high+low)/2,high,0})
        for value in levels:
            y = plot_y(value)
            canvas.setPen(QPen(grid,1.4 if value==0 else 0.8))
            canvas.drawLine(QPointF(chart.left(),y),QPointF(chart.right(),y))
            canvas.setPen(text)
            canvas.drawText(QRectF(0,y-8,left-7,16),Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                            f"{value:,.0f}")
        slot = chart.width()/len(self.rows)
        points = []
        for index,row in enumerate(self.rows):
            x = chart.left()+(index+0.5)*slot
            sales_y, profit_y, zero = plot_y(row["net_sales"]),plot_y(row["net_profit"]),plot_y(0)
            width = min(28,slot*0.42)
            canvas.setPen(Qt.PenStyle.NoPen)
            canvas.setBrush(teal)
            canvas.drawRoundedRect(QRectF(x-width/2,min(sales_y,zero),width,abs(sales_y-zero)),3,3)
            points.append(QPointF(x,profit_y))
            if slot>=59 or index%2==0:
                canvas.setPen(text)
                label = row["start_on"].strftime("%d/%m")
                canvas.drawText(QRectF(x-32,chart.bottom()+5,64,20),Qt.AlignmentFlag.AlignCenter,label)
        canvas.setPen(QPen(blue,2.4))
        for first,second in zip(points,points[1:]):
            canvas.drawLine(first,second)
        canvas.setBrush(blue)
        for point in points:
            canvas.drawEllipse(point,3.2,3.2)

    def mouseMoveEvent(self,event):
        if not self.bars.contains(event.position()) or not self.rows:
            self.setToolTip("")
            return
        index = int((event.position().x()-self.bars.left()) / self.bars.width()*len(self.rows))
        row = self.rows[min(index,len(self.rows)-1)]
        caption = f"{row['start_on']} – {row['end_on']}"
        self.setToolTip("\n".join([caption,*(f"{self.t.column(key)} {metric_text(self.t,key,row[key])} BDT"
                                             for key in ("net_sales","net_profit"))]))


class SummaryTable(QTableWidget):
    def __init__(self, rows, fields, language):
        super().__init__(len(rows),len(fields))
        self.fields = fields
        self.setObjectName("dashboardTable")
        self.setHorizontalHeaderLabels([language(*SHORT_HEADERS[field]) if field in SHORT_HEADERS
                                        else language.column(field) for field in fields])
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(28)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.horizontalHeader().setMinimumSectionSize(48)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setMinimumHeight(min(235,42+28*len(rows)))
        for index,row in enumerate(rows):
            for column,field in enumerate(fields):
                value = metric_text(language,field,row[field])
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if field not in {"name","sku","code"}:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(index,column,item)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        available = self.viewport().width()
        weights = [2.15 if field=="name" else 1.2 if field in MONEY or field=="shift_close_ratio" else 0.92
                   for field in self.fields]
        ratio = available/sum(weights)
        widths = [max(48,int(weight*ratio)) for weight in weights]
        widths[-1] += max(0,available-sum(widths))
        for index,width in enumerate(widths):
            self.setColumnWidth(index,width)


class Dashboard(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window,self.t = window,window.t
        self.data = None
        t = self.t
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(10)
        toolbar,controls = panel(style="surface")
        row = QHBoxLayout()
        self.period = QComboBox()
        self.period.setAccessibleName(t("Reporting period","রিপোর্টের সময়সীমা"))
        for caption, key in ((t("Today","আজ"),"today"),(t("Last 7 days","শেষ ৭ দিন"),"week"),
                             (t("This month","এই মাস"),"month"),(t("Custom dates","নিজস্ব সময়সীমা"),"custom")):
            self.period.addItem(caption,key)
        self.start = date_edit(window.dashboard_dates[0])
        self.end = date_edit(window.dashboard_dates[1])
        self.period.setCurrentIndex(self.period.findData(window.dashboard_period))
        for edit,label in ((self.start,t("Start date","শুরুর তারিখ")), (self.end,t("End date","শেষ তারিখ"))):
            edit.setMaximumDate(today())
            edit.setAccessibleName(label)
            edit.dateChanged.connect(self.custom_period)
        self.period.activated.connect(self.choose_period)
        refresh = QPushButton(t("Refresh","রিফ্রেশ"))
        refresh.clicked.connect(self.reload)
        excel = QPushButton(t("Excel","এক্সেল"))
        excel.clicked.connect(lambda: window.export_dashboard("xlsx"))
        pdf = QPushButton(t("PDF","পিডিএফ"))
        pdf.clicked.connect(lambda: window.export_dashboard("pdf"))
        for control in (self.period,self.start,self.end,refresh):
            row.addWidget(control)
        row.addStretch()
        daily = QPushButton(t("Today's P&L","আজকের লাভ-ক্ষতি"))
        daily.setObjectName("primary")
        daily.clicked.connect(window.show_today_profit)
        row.addWidget(daily)
        row.addWidget(excel)
        row.addWidget(pdf)
        controls.addLayout(row)
        outer.addWidget(toolbar)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll,1)

    def custom_period(self):
        self.period.setCurrentIndex(self.period.findData("custom"))

    def choose_period(self):
        key = self.period.currentData()
        if key == "custom":
            return
        end = today()
        start = {"today":end,"week":end-timedelta(days=6),"month":end.replace(day=1)}[key]
        for edit,value in ((self.start,start),(self.end,end)):
            edit.blockSignals(True)
            edit.setDate(value)
            edit.blockSignals(False)
        self.reload()

    def reload(self):
        chosen = self.start.date().toPython(),self.end.date().toPython()
        try:
            fresh = self.window.reports.dashboard(*chosen)
            self.window.reload_company()
        except Exception as error:
            display_error(self.window,self.t,error,detail=self.window.session.administrator)
            return
        self.data = fresh
        self.window.dashboard_dates = chosen
        self.window.dashboard_period = self.period.currentData()
        scroll = self.scroll.verticalScrollBar().value()
        self.render()
        self.scroll.verticalScrollBar().setValue(scroll)

    def render(self):
        t, data = self.t,self.data
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0,0,6,3)
        layout.setSpacing(12)
        layout.addWidget(self.hero())
        metrics = QGridLayout()
        metrics.setSpacing(10)
        picks = (
            ("net_sales",data["profit"]["net_sales"],t("Invoices and returns · BDT","চালান ও ফেরত · টাকা"),("finance","profit")),
            ("net_profit",data["profit"]["net_profit"],
             t("Net margin","নিট মার্জিন")+f" {metric_text(t,'margin',data['profit']['margin'])}",("finance","profit")),
            ("collection",data["period"]["collection"],t("Collections in period · BDT","সময়কালে আদায় · টাকা"),("finance","cashbook")),
            ("available_funds",data["balances"]["available_funds"],t("Cash, bank and mobile · BDT","ক্যাশ, ব্যাংক ও মোবাইল · টাকা"),("finance","cashbook")),
        )
        for index,(key,value,note,link) in enumerate(picks):
            card,stack = panel()
            caption = text_label(t.column(key),"secondary")
            caption.setWordWrap(True)
            stack.addWidget(caption)
            number = text_label(metric_text(t,key,value),"dashboardMetric")
            number.setProperty("negative",value<0)
            number.setToolTip(t.value(value))
            stack.addWidget(number)
            footer = QHBoxLayout()
            subtitle = text_label(note,"secondary")
            subtitle.setWordWrap(True)
            footer.addWidget(subtitle,1)
            self.add_link(footer,link,compact=True,live=key=="available_funds")
            stack.addLayout(footer)
            metrics.addWidget(card,0,index)
            metrics.setColumnStretch(index,1)
        layout.addLayout(metrics)
        position, position_layout = panel()
        bar = QGridLayout()
        for column,(group,key) in enumerate((
                ("balances","trade_due"),("balances","supplier_due"),("stock","stock_value"),("stock","sellable"))):
            bar.addWidget(text_label(t.column(key),"secondary"),0,column)
            value = data[group][key]
            bar.addWidget(text_label(metric_text(t,key,value),"dashboardPosition"),1,column)
            bar.setColumnStretch(column,1)
        position_layout.addLayout(bar)
        layout.addWidget(position)
        split = QGridLayout()
        split.setColumnStretch(0,3)
        split.setColumnStretch(1,2)
        chart, plot = panel(t("Sales and profit trend · BDT","বিক্রি ও লাভ-ক্ষতির প্রবণতা · টাকা"))
        legend = QHBoxLayout()
        for style,label,width in (
            ("salesSwatch",t("Net sales","নিট বিক্রি"),13),
            ("profitSwatch",t("Net profit or loss","নিট লাভ বা ক্ষতি"),8),
        ):
            swatch = QFrame()
            swatch.setObjectName(style)
            swatch.setFixedSize(width,8)
            legend.addWidget(swatch)
            legend.addWidget(text_label(label,"secondary"))
        legend.addStretch(1)
        plot.addLayout(legend)
        plot.addWidget(Trend(data["trend"],t),1)
        split.addWidget(chart,0,0)
        actions,body = panel(t("Needs attention","যা নজরে রাখতে হবে"))
        for key, group, link in (
            ("overdue","balances",("finance","aging")), ("near_expiry_pieces","stock",("stock","stock")),
            ("expired_pieces","stock",("stock","stock")), ("open_orders","attention",("sales","orders")),
            ("open_shifts","attention",("stock","shifts")), ("pending_prices","attention",("pricing","prices")),
        ):
            self.metric_row(body,key,data[group][key],link,alert=True)
        body.addStretch()
        split.addWidget(actions,0,1)
        layout.addLayout(split)
        groups = QGridLayout()
        for index,(key,en,bn,fields) in enumerate(SECTIONS):
            frame,body = panel(t(en,bn))
            for metric in fields:
                self.metric_row(body,metric,data[key][metric])
            body.addStretch()
            groups.addWidget(frame,index//3,index%3)
        for column in range(3):
            groups.setColumnStretch(column,1)
        layout.addLayout(groups)
        tables = QGridLayout()
        for index,(key,en,bn,fields,link) in enumerate(TABLES):
            frame,body = panel(t(en,bn))
            self.add_link(body,link)
            self.add_table(body,data[key],fields)
            tables.addWidget(frame,index//2,index%2)
        tables.setColumnStretch(0,1)
        tables.setColumnStretch(1,1)
        layout.addLayout(tables)
        layout.addStretch()
        old = self.scroll.takeWidget()
        if old:
            old.deleteLater()
        self.scroll.setWidget(content)

    def hero(self):
        t, profile = self.t,self.window.profile
        frame,body = panel(style="dashboardHero")
        header = QHBoxLayout()
        label = text_label(profile["name"],"companyTitle")
        label.setWordWrap(True)
        header.addWidget(label,1)
        if self.window.session.administrator:
            edit = QPushButton(t("Edit company profile","কোম্পানি প্রোফাইল সম্পাদনা"))
            edit.clicked.connect(self.window.edit_company)
            header.addWidget(edit,0,Qt.AlignmentFlag.AlignTop)
        body.addLayout(header)
        details = "  ·  ".join(value for value in (
            profile.get("address"),profile.get("contact"),
            (t("Tax reference","কর রেফারেন্স")+f" {profile['tax_reference']}") if profile.get("tax_reference") else "",
        ) if value)
        if details:
            subtitle = text_label(details,"secondary")
            subtitle.setWordWrap(True)
            body.addWidget(subtitle)
        registry = "   ·   ".join(f"{self.t.column(key)} {value:,}" for key,value in self.data["company_counts"].items())
        counts = text_label(registry,"dashboardCounts")
        counts.setWordWrap(True)
        body.addWidget(counts)
        start,end = self.window.dashboard_dates
        stamp = text_label(t(f"Activity {start} to {end} · Balances and stock as of {today()}",
                             f"কার্যক্রম {start} থেকে {end} · ব্যালেন্স ও স্টক {today()} পর্যন্ত"),"secondary")
        stamp.setWordWrap(True)
        body.addWidget(stamp)
        return frame

    def metric_row(self,layout,key,value,link=None,alert=False):
        row = QHBoxLayout()
        name = text_label(self.t.column(key))
        name.setWordWrap(True)
        row.addWidget(name,1)
        number = text_label(metric_text(self.t,key,value),"dashboardValue")
        number.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        number.setProperty("alert",alert and value>0)
        number.setWordWrap(True)
        row.addWidget(number)
        if link:
            self.add_link(row,link,compact=True)
        layout.addLayout(row)

    def add_link(self,layout,route,compact=False,live=False):
        if not self.window.allowed_report(route[1]):
            return
        t = self.t
        button = QPushButton(">" if compact else t("Open report","রিপোর্ট খুলুন"))
        button.setObjectName("dashboardLink")
        button.setAccessibleName(t("Open","খুলুন")+" · "+t(*REPORT_LABELS[route[1]]))
        button.setToolTip(button.accessibleName())
        link_dates = (today().replace(day=1),today()) if live or route[1]=="aging" else self.window.dashboard_dates
        button.clicked.connect(lambda: self.window.open_report(*route,dates=link_dates))
        layout.addWidget(button)

    def add_table(self,body,rows,fields):
        t = self.t
        if not rows:
            label = text_label(t("No records for this view","এই ভিউতে কোনো রেকর্ড নেই"),"secondary")
            body.addWidget(label)
            body.addStretch()
            return
        body.addWidget(SummaryTable(rows,fields,t))

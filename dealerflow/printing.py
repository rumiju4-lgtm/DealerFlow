from base64 import b64encode
from html import escape
from io import BytesIO
from json import dumps
from math import ceil
from pathlib import Path

import qrcode
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt
from PySide6.QtGui import (QAbstractTextDocumentLayout, QColor, QFont, QImage, QPageLayout, QPageSize,
                           QPainter, QPalette, QPdfWriter, QTextDocument)
from PySide6.QtPrintSupport import QPrintDialog, QPrinter

from .catalog import PRODUCT_NAME
from .fonts import load_fonts


def qr(value):
    image = qrcode.QRCode(box_size=4, border=4)
    image.add_data(value)
    image.make(fit=True)
    output = BytesIO()
    image.make_image(fill_color="black", back_color="white").save(output, format="PNG")
    return '<img width="116" height="116" src="data:image/png;base64,' + b64encode(output.getvalue()).decode() + '">'


def table_html(columns, rows, *, company=None):
    headings = "".join(f'<th align="left" bgcolor="#E5EDF4">{escape(str(value))}</th>' for value in columns)
    content = "".join("<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in row) + "</tr>" for row in rows)
    brand = (f'<tr><th align="left" colspan="{len(columns)}" style="color:#244768">'
             f'{escape(company)}</th></tr>') if company else ""
    return (f'<table width="100%" cellspacing="1" cellpadding="5"><thead>{brand}'
            f'<tr>{headings}</tr></thead>{content}</table>')


def document(title, html, narrow=False):
    load_fonts()
    result = QTextDocument()
    font = QFont("Noto Sans Bengali", 8 if narrow else 10)
    font.setFamilies(["Noto Sans Bengali","Noto Sans","Nirmala UI","Segoe UI"])
    result.setDefaultFont(font)
    result.setDocumentMargin(6)
    safe_title = escape(title)
    result.setMetaInformation(QTextDocument.MetaInformation.DocumentTitle,title)
    result.setHtml(f'<body style="color:#152535"><h2 style="color:#163753;margin:4px 0 12px">'
                   f'{safe_title}</h2>{html}</body>')
    return result


def page_layout(doc, paper):
    paper_size = QPageSize(QPageSize.PageSizeId.A4)
    margin = 10.0
    orientation = QPageLayout.Orientation.Landscape if paper == "a4-landscape" else QPageLayout.Orientation.Portrait
    if paper in {"58","80"}:
        width = int(paper)
        margin = 2.0
        doc.setTextWidth((width - 2 * margin) * 96 / 25.4)
        length = max(45.0, ceil(doc.size().height() * 25.4 / 96 + 2 * margin + 5))
        paper_size = QPageSize(QSizeF(width, min(500, length)), QPageSize.Unit.Millimeter)
    return QPageLayout(paper_size, orientation, QMarginsF(margin, margin, margin, margin))


def export_pdf(doc, path, paper="a4"):
    printable = doc.clone()
    writer = QPdfWriter(str(path))
    writer.setResolution(144)
    writer.setPageLayout(page_layout(printable, paper))
    paint_document(printable, writer, writer.pageLayout().paintRectPixels(writer.resolution()))


def paint_document(doc, device, area):
    resolution = device.resolution()
    scale = resolution / 96
    width, height = area.width()/scale, area.height()/scale
    doc.setPageSize(QSizeF(width,height))
    painter = QPainter()
    if not painter.begin(device):
        raise OSError("Could not open the print device.")
    bounds = QRectF(0,0,width,height)
    try:
        for page in range(doc.pageCount()):
            if page and not device.newPage():
                raise OSError("Could not start another print page.")
            painter.save()
            painter.translate(area.x(), area.y())
            painter.scale(scale,scale)
            painter.setClipRect(bounds)
            painter.translate(0,-page*height)
            context = QAbstractTextDocumentLayout.PaintContext()
            context.palette.setColor(QPalette.ColorRole.Text,QColor("#152535"))
            context.clip = bounds.translated(0,page*height)
            doc.documentLayout().draw(painter,context)
            painter.restore()
    finally:
        painter.end()


def send_to_printer(doc, parent, paper):
    printable = doc.clone()
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setPageLayout(page_layout(printable, paper))
    if QPrintDialog(printer, parent).exec():
        area = printer.pageLayout().paintRectPixels(printer.resolution())
        printer.setFullPage(True)
        paint_document(printable, printer, area)


def export_table(rows, language, title, path, *, company=None):
    book = Workbook()
    sheet = book.active
    sheet.title = "Report" if company else PRODUCT_NAME
    columns = list(rows[0]) if rows else []
    if company:
        sheet.append([company])
        sheet["A1"].font = Font(bold=True, size=15, color="244768")
    sheet.append([title])
    header_row = sheet.max_row + 1
    if columns:
        sheet.append([language.column(key) for key in columns])
        sheet.freeze_panes = f"A{header_row+1}"
        for row in rows:
            clean = []
            for value in row.values():
                if hasattr(value, "tzinfo") and value.tzinfo:
                    value = value.astimezone().replace(tzinfo=None)
                if value is not None and not isinstance(value, (str, int, float, bool)) and not hasattr(value, "isoformat"):
                    from decimal import Decimal
                    if not isinstance(value, Decimal):
                        value = str(value)
                clean.append(value)
            sheet.append(clean)
        sheet.auto_filter.ref = f"A{header_row}:{get_column_letter(len(columns))}{sheet.max_row}"
        for index, column in enumerate(sheet[header_row], 1):
            column.font = Font(bold=True, color="FFFFFF")
            column.fill = PatternFill("solid", fgColor="244768")
            widths = [len(str(sheet.cell(row, index).value or ""))
                      for row in range(header_row, min(sheet.max_row, header_row + 100) + 1)]
            sheet.column_dimensions[get_column_letter(index)].width = min(55, max(13, max(widths) + 4))
    for row in sheet.iter_rows():
        for cell in row:
            if cell.data_type == "f":
                cell.data_type = "s"
    book.save(path)


def report_document(title, rows, language, *, company=None):
    brand = f'<p style="color:#244768"><b>{escape(company)}</b></p>' if company else ""
    if not rows:
        return document(title,brand + escape(language("No records", "কোনো রেকর্ড নেই")))
    columns = list(rows[0])
    if len(rows) == 1 and "net_profit" in columns:
        return document(title,table_html(
            [language("Account","হিসাব"), language("Amount (BDT)","পরিমাণ (টাকা)")],
            [(language.column(key), language.value(value)) for key,value in rows[0].items()],company=company))
    return document(title,table_html([language.column(key) for key in columns],
                                    [[language.value(value,key) for key,value in row.items()] for row in rows],
                                    company=company))


def invoice_document(data, language, paper):
    header, lines = data
    t = language
    title = f"{t('Invoice','চালান')} DF-{header['id']:07}"
    cancelled = f"<b>{t('Cancelled','বাতিল')}</b><br>" if header["cancelled_at"] else ""
    company = "<br>".join(escape(header.get(key) or "") for key in
                          ("company_name","address","contact","tax_reference") if header.get(key))
    company = company or PRODUCT_NAME
    head = (f"{company}<br>{cancelled}{escape(header['name'])} ({escape(header['code'])})<br>"
            f"{t('Date','তারিখ')} {header['business_date']}<br>{t('Due date','পরিশোধের তারিখ')} {header['due_date']}<hr>")
    columns = ["name","quantity","unit_price"] if paper != "a4" else ["sku","name","quantity","free_qty","unit_price","tax"]
    printed_lines = []
    for row in lines:
        values = [t.value(row[key], key) for key in columns]
        if paper != "a4" and row["free_qty"]:
            values[0] += f" ({t('Free','ফ্রি')} {row['free_qty']})"
        printed_lines.append(values)
    goods = table_html([t.column(key) for key in columns], printed_lines)
    total = "<br>".join(f"<b>{t.column(key)}</b> {t.value(header[key])} BDT" for key in ("subtotal","tax","total"))
    return document(title, head + goods + "<p>" + total + "</p>", paper != "a4")


def labels_document(rows, language, paper, *, company=None):
    blocks = []
    brand = f"<b>{escape(company)}</b><br>" if company else ""
    for row in rows:
        payload = {
            "v": 1, "box_uid": str(row["box_id"]), "sku": row["sku"], "batch": row["batch"],
            "expiry": str(row["expiry"]) if row["expiry"] else None, "box_capacity": row["capacity"],
            "unit_price_at_label": str(row["label_price"]) if row["label_price"] is not None else None,
            "box_price_at_label": (str(row["label_price"] * row["capacity"])
                                   if row["label_price"] is not None else None),
            "currency":"BDT",
        }
        blocks.append(
            f"{brand}<b>{escape(row['sku'])} · {escape(row['product'])}</b><br>"
            f"{language.column('batch')} {escape(row['batch'])}<br>{language.column('expiry')} {row['expiry'] or '—'}<br>"
            f"{language.column('pieces')} {row['capacity']} · {language.column('label_price')} "
            f"{language.value(row['label_price']) or '—'}<br>{qr(dumps(payload,ensure_ascii=False,separators=(',',':')))}"
            f"<br><small>{row['box_id']}</small>"
        )
    if paper == "a4":
        pairs = [blocks[index:index+2] for index in range(0, len(blocks), 2)]
        body = '<table width="100%" cellspacing="8" cellpadding="8">' + "".join(
            "<tr>" + "".join(f'<td bgcolor="#EDF3F7">{block}</td>' for block in pair) + "</tr>" for pair in pairs
        ) + "</table>"
    else:
        body = "<hr>".join(blocks)
    return document(language("Box labels","বক্স লেবেল"), body, paper != "a4")


def employee_card(worker, language, photo=None, *, company=None):
    reference = worker["code"]
    image = ""
    if photo:
        picture = QImage(str(photo))
        if not picture.isNull():
            from PySide6.QtCore import QBuffer, QIODevice
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            picture.scaled(360, 360, Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation).save(buffer, "PNG")
            image = '<img width="66" height="66" src="data:image/png;base64,' + b64encode(bytes(buffer.data())).decode() + '">'
    accent = ["#0F6766","#244768","#6F407B"][sum(map(ord, worker["designation"])) % 3]
    photo_cell = image or language("Photo","ছবি")
    info = f"<b>{escape(worker['name'])}</b><br>{escape(worker['designation'])}<br>{escape(worker['department'])}"
    visible = (f'<table width="320" cellpadding="9"><tr><td colspan="2" bgcolor="{accent}">'
               f'<font color="white"><b>{escape(company or PRODUCT_NAME)}</b></font></td></tr>'
               f'<tr><td bgcolor="#EDF3F7">{photo_cell}</td><td>{info}<br>{escape(reference)}</td></tr></table>')
    back = (f'<table width="320" cellpadding="8"><tr><td bgcolor="{accent}"><font color="white">'
            f'{escape(company or PRODUCT_NAME)} · {language("Employee verification","কর্মী যাচাই")}</font></td></tr>'
            f'<tr><td>{qr(reference)}<br>{language.column("blood_group")} {escape(worker["blood_group"])}<br>'
            f'{language.column("emergency")} {escape(worker["emergency"])}</td></tr></table>')
    return document(language("Employee ID","কর্মী আইডি"), visible + "<br>" + back)


def export_card_png(doc, path):
    doc.setTextWidth(350)
    scale = 300 / 96
    size = doc.size()
    image = QImage(ceil(size.width() * scale), ceil(size.height() * scale), QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.white)
    image.setDotsPerMeterX(11811)
    image.setDotsPerMeterY(11811)
    painter = QPainter(image)
    painter.scale(scale, scale)
    doc.drawContents(painter)
    painter.end()
    if not image.save(str(Path(path)), "PNG"):
        raise OSError(f"Could not save {path}")

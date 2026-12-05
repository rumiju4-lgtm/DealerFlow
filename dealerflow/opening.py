from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .catalog import ref
from .db import audit
from .domain import ZERO, ReceiptItem, amount, entry, journal, posting_day, require
from .inventory import receive


WORKSHEETS = {
    "Stock": ("Supplier","Warehouse","SKU","Batch","Expiry","Cartons","Loose","UnitCost"),
    "Customers": ("Customer","Due","Advance"),
    "Suppliers": ("Supplier","Payable"),
    "Cash": ("Method","Balance"),
}


def workbook(stream, rows=None):
    book = Workbook()
    book.remove(book.active)
    for title, columns in WORKSHEETS.items():
        sheet = book.create_sheet(title)
        sheet.append(columns)
        for values in (rows or {}).get(title, []):
            sheet.append(values)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for column in sheet[1]:
            column.font = Font(bold=True, color="FFFFFF")
            column.fill = PatternFill("solid", fgColor="244768")
            column.alignment = Alignment(vertical="center")
            sheet.column_dimensions[get_column_letter(column.column)].width = max(16, len(column.value) + 3)
    book.save(stream)


def values(book, sheet):
    require(sheet in book.sheetnames, f"Missing worksheet: {sheet}.", f"ওয়ার্কশিট নেই: {sheet}।")
    data = book[sheet].iter_rows(values_only=True)
    require(next(data, ()) == WORKSHEETS[sheet], f"Wrong columns in {sheet}.", f"{sheet}-এর কলাম সঠিক নয়।")
    return [line for line in data if any(value is not None for value in line)]


def count(value):
    parsed = amount(value or 0)
    require(parsed >= 0 and parsed == int(parsed), "Stock counts must be whole numbers.",
            "স্টকের পরিমাণ পূর্ণ সংখ্যা হতে হবে।")
    return int(parsed)


def expiry_date(value):
    if isinstance(value, datetime):
        return value.date()
    return value if isinstance(value, date) else date.fromisoformat(str(value)) if value else None


def apply_opening(connection, session, raw, date, reference):
    require(reference.strip() and len(raw) <= 15 * 1024 * 1024,
            "Enter an import reference and choose a workbook up to 15 MB.",
            "ইমপোর্ট রেফারেন্স দিন এবং সর্বোচ্চ ১৫ মেগাবাইটের ওয়ার্কবুক বেছে নিন।")
    posting_day(connection, date)
    token = "xlsx:" + sha256(raw).hexdigest()
    connection.execute("SELECT pg_advisory_xact_lock(640071, 1)")
    existing = connection.execute(
        "SELECT 1 FROM opening_batch WHERE reference IN (%s,%s)", (token, reference)
    ).fetchone()
    if existing:
        return 0
    book = load_workbook(BytesIO(raw), read_only=True, data_only=False)
    try:
        stock, customers, suppliers, cash = (values(book, title) for title in WORKSHEETS)
    finally:
        book.close()
    require(stock or customers or suppliers or cash, "Add opening rows to the workbook.",
            "ওয়ার্কবুকে প্রারম্ভিক তথ্যের লাইন দিন।")
    groups = defaultdict(list)
    for supplier, warehouse, sku, batch, expiry, cartons, loose, cost in stock:
        groups[(str(supplier), str(warehouse))].append(
            ReceiptItem(sku=str(sku), batch=str(batch or ""), expiry=expiry_date(expiry),
                        cartons=count(cartons), loose=count(loose), unit_purchase=amount(cost)))
    for index, ((supplier, location), items) in enumerate(groups.items(), 1):
        receive(connection, session, supplier, location, f"{reference}/{index}", date, items, opening=True)
    entries = []
    for code, due, advance in customers:
        buyer = ref(connection, "customer", str(code), lock=True)
        due, advance = amount(due or 0), amount(advance or 0)
        require(due >= 0 and advance >= 0, "Opening dues and advances must be nonnegative.",
                "প্রারম্ভিক বাকি ও অগ্রিম ঋণাত্মক হতে পারে না।")
        entries.extend([entry("1100", due, buyer["id"]), entry("2100", -advance, buyer["id"])])
    for code, payable in suppliers:
        supplier = ref(connection, "supplier", str(code), lock=True)
        payable = amount(payable or 0)
        require(payable >= 0, "Opening supplier payable must be nonnegative.",
                "সরবরাহকারীর প্রারম্ভিক পাওনা ঋণাত্মক হতে পারে না।")
        entries.append(entry("2000", -payable, supplier=supplier["id"]))
    from .domain import CASH_ACCOUNTS
    for method, balance in cash:
        require(method in CASH_ACCOUNTS, "Use cash, bank or mobile for the opening payment account.",
                "প্রারম্ভিক পেমেন্ট অ্যাকাউন্টে cash, bank বা mobile দিন।")
        entries.append(entry(CASH_ACCOUNTS[method], amount(balance)))
    difference = sum((row[1] for row in entries), ZERO)
    journal(connection, session, date, "opening_balance", reference, "Opening balances",
            [*entries, entry("3000", -difference)])
    connection.execute("INSERT INTO opening_batch (reference) VALUES (%s),(%s)", (reference, token))
    audit(connection, session, "import", "opening", reference, stock=len(stock), customers=len(customers),
          suppliers=len(suppliers), accounts=len(cash))
    return len(stock) + len(customers) + len(suppliers) + len(cash)


def import_workbook(db, session, path, day, reference):
    raw = Path(path).read_bytes()
    with db.transaction(session, "finance") as connection:
        return apply_opening(connection, session, raw, day, reference)

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field

from .db import BusinessError


ZERO = Decimal("0")
CASH_ACCOUNTS = {"cash": "1000", "bank": "1010", "mobile": "1020"}
EXPENSE_ACCOUNTS = {"salary": "5200", "transport": "5210", "warehouse": "5220", "other": "5290"}


def today():
    try:
        return datetime.now(ZoneInfo("Asia/Dhaka")).date()
    except ZoneInfoNotFoundError:
        from datetime import timedelta, timezone
        return datetime.now(timezone(timedelta(hours=6))).date()


def amount(value):
    try:
        result = Decimal(str(value)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        if result.is_finite() and abs(result) < Decimal("10000000000"):
            return result
    except (InvalidOperation, ValueError):
        pass
    raise BusinessError("Enter a valid amount.", "সঠিক পরিমাণ দিন।")


def require(condition, english, bangla):
    if not condition:
        raise BusinessError(english, bangla)


def find(connection, query, params, english, bangla):
    result = connection.execute(query, params).fetchone()
    require(result is not None, english, bangla)
    return result


def posting_day(connection, business_date):
    require(business_date <= today(), "Posting date cannot be in the future.",
            "ভবিষ্যতের তারিখে লেনদেন পোস্ট করা যাবে না।")
    connection.execute("SELECT pg_advisory_xact_lock(640072, %s)", (business_date.toordinal(),))
    closed = connection.execute("SELECT 1 FROM day_close WHERE business_date=%s", (business_date,)).fetchone()
    require(not closed, "This business day is closed. Use an open date for corrections.",
            "এই দিনের হিসাব বন্ধ। সংশোধন খোলা তারিখে পোস্ট করুন।")


def journal(connection, session, day, source, ref, memo, lines):
    entries = [(code, amount(value), customer, supplier)
               for code, value, customer, supplier in lines if value != 0]
    if not entries:
        return None
    require(len(entries) >= 2 and sum(row[1] for row in entries) == 0,
            "The journal must balance.", "জার্নালের ডেবিট ও ক্রেডিট সমান হতে হবে।")
    identifier = connection.execute(
        "INSERT INTO journal (business_date,source,source_id,memo,posted_by) VALUES (%s,%s,%s,%s,%s) RETURNING id",
        (day, source, str(ref), memo, session.id),
    ).fetchone()["id"]
    with connection.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO journal_line (journal_id,account_code,debit,credit,customer_id,supplier_id)
               VALUES (%s,%s,%s,%s,%s,%s)""",
            [(identifier, code, max(value, ZERO), max(-value, ZERO), customer, supplier)
             for code, value, customer, supplier in entries],
        )
    return identifier


def entry(code, value, customer=None, supplier=None):
    return code, value, customer, supplier


def unit_quantity(product, value, unit):
    factors = {"piece": 1, "inner": product["inner_qty"], "carton": product["carton_qty"]}
    multiplier = factors.get(unit)
    require(multiplier, "The selected unit is unavailable for this product.",
            "এই পণ্যের জন্য নির্বাচিত এককটি নেই।")
    return value * multiplier


class ReceiptItem(BaseModel):
    sku: str
    batch: str = ""
    expiry: date | None = None
    cartons: int = Field(ge=0, le=10000)
    loose: int = Field(default=0, ge=0)
    unit_purchase: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
    unit_direct: Decimal = Field(default=ZERO, ge=0, max_digits=14, decimal_places=4)
    input_tax: Decimal = Field(default=ZERO, ge=0, max_digits=14, decimal_places=4)


class SaleItem(BaseModel):
    sku: str
    quantity: int = Field(gt=0, le=1000000)
    unit: str = Field(default="piece", pattern="^(piece|inner|carton)$")
    box: str | None = None


STOCK_PICK = """
    SELECT sd.*, b.receipt_line_id FROM stock_detail sd JOIN stock_box b ON b.id=sd.box_id
    WHERE sd.product_id=%s AND sd.location_id=%s AND sd.remaining>0
      AND (sd.expiry IS NULL OR sd.expiry>=%s)
      AND (%s::uuid IS NULL OR sd.box_id=%s::uuid)
      AND (NOT %s OR (NOT sd.opened AND sd.remaining=sd.capacity AND sd.capacity=%s))
    ORDER BY sd.expiry NULLS LAST, sd.opened DESC, b.receipt_line_id, b.id
    FOR UPDATE OF b
"""

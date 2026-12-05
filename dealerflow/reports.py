from datetime import timedelta
from pathlib import Path
import re

from psycopg import sql

from .db import BusinessError
from .domain import find, require, today


QUERY_SOURCE = Path(__file__).with_name("queries.sql").read_text(encoding="utf-8")
QUERY_PARTS = re.split(r"^-- name: (\w+)\s*$", QUERY_SOURCE, flags=re.MULTILINE)
QUERIES = dict(zip(QUERY_PARTS[1::2], QUERY_PARTS[2::2]))
ACCESS = {
    "overview": "report", "profit": "report", "stock": "stock", "boxes": "stock", "shifts": "close",
    "customers": "report", "suppliers": "report", "aging": "report", "loans": "finance",
    "prices": "price", "offers": "price", "rewards": "report", "performance": "people",
    "trial": "report", "balance_sheet": "report", "cashbook": "report", "ledger": "report",
    "receipts": "receiving", "invoices": "sell",
    "invoice_lines": "sell", "orders": "sell", "movement": "stock", "expenses": "report",
    "backups": "backup", "audit": "admin",
}
MASTERS = {
    "product": (("sku","name","category","piece_unit","carton_qty","inner_qty","batch_tracking","expiry_tracking"), "catalog"),
    "employee": (("code","name","department","designation","joined","salary","phone","blood_group"), "people"),
    "customer": (("code","name","phone","tier","credit_limit"), "catalog"),
    "supplier": (("code","name","phone"), "catalog"),
    "location": (("code","name","kind","employee_id","warehouse_id"), "catalog"),
    "app_user": (("username","administrator","active"), "admin"),
}


class Reports:
    def __init__(self, db, session):
        self.db, self.session = db, session

    def table(self, report, start=None, end=None):
        if report in MASTERS:
            columns, permission = MASTERS[report]
            query = sql.SQL("SELECT {} FROM {} ORDER BY {}").format(
                sql.SQL(",").join(map(sql.Identifier, columns)),
                sql.Identifier(report), sql.Identifier(columns[0])
            )
            with self.db.transaction(self.session, permission) as connection:
                return connection.execute(query).fetchall()
        permission = ACCESS[report]
        with self.db.transaction(self.session) as connection:
            if report in {"prices", "offers"} and self.db.allowed(connection, self.session, "approve_price"):
                permission = "approve_price"
            if not self.db.allowed(connection, self.session, permission):
                raise BusinessError("You do not have permission to view this report.",
                                    "এই রিপোর্ট দেখার অনুমতি আপনার নেই।")
            query = QUERIES[report]
            parameters = {"start": start or today() - timedelta(days=30), "end": end or today()}
            return connection.execute(query, parameters if "%(" in query else None).fetchall()

    def dashboard(self, start, end):
        business_today = today()
        require(start <= end <= business_today, "Select a date range ending today or earlier.",
                "আজ বা তার আগের তারিখে শেষ হয় এমন সময়সীমা বেছে নিন।")
        parameters = {"start": start, "end": end, "today": business_today}
        with self.db.transaction(self.session, "report", snapshot=True) as connection:
            results = {}
            for name in ("profit", "dashboard_period", "dashboard_trend", "dashboard_balances",
                         "dashboard_stock", "dashboard_warehouses", "dashboard_attention",
                         "dashboard_company_counts", "dashboard_srs", "dashboard_products", "rewards"):
                query = QUERIES[name]
                params = {key: value for key, value in parameters.items() if f"%({key})" in query}
                if name == "rewards":
                    query = query.strip().rstrip(";") + " LIMIT 5"
                results[name.removeprefix("dashboard_")] = connection.execute(query, params or None).fetchall()
        for name in ("profit", "period", "balances", "stock", "attention", "company_counts"):
            results[name] = results[name][0]
        profit = results["profit"]
        profit["net_sales"] = profit["gross_sales"] - profit["returns"]
        profit["gross_profit"] = profit["net_sales"] - profit["cogs"]
        profit["margin"] = profit["net_profit"] * 100 / profit["net_sales"] if profit["net_sales"] > 0 else None
        balances = results["balances"]
        balances["available_funds"] = balances["cash"] + balances["bank"] + balances["mobile"]
        return results

    def invoice(self, key):
        with self.db.transaction(self.session, "sell") as connection:
            head = find(connection, """
                SELECT i.*,c.name,c.code,c.phone,l.name AS location,
                       p.name AS company_name,p.address,p.contact,p.tax_reference
                FROM invoice i JOIN customer c ON c.id=i.customer_id JOIN location l ON l.id=i.location_id
                LEFT JOIN company_profile p ON p.singleton
                WHERE i.id=%s
                """, (key,), "Invoice not found.", "চালান পাওয়া যায়নি।")
            lines = connection.execute(
                """SELECT p.sku,p.name,sum(il.quantity) AS quantity,sum(il.free_qty) AS free_qty,
                          il.unit_price,sum(il.tax) AS tax
                   FROM invoice_line il JOIN stock_box b ON b.id=il.box_id
                   JOIN receipt_line r ON r.id=b.receipt_line_id JOIN product p ON p.id=r.product_id
                   WHERE il.invoice_id=%s GROUP BY p.sku,p.name,il.unit_price ORDER BY p.sku""", (key,)
            ).fetchall()
            return head, lines

    def labels(self, receipt_id):
        with self.db.transaction(self.session, "receiving") as connection:
            return connection.execute(
                """SELECT sd.* FROM stock_detail sd JOIN stock_box b ON b.id=sd.box_id
                   JOIN receipt_line r ON r.id=b.receipt_line_id
                   WHERE r.receipt_id=%s ORDER BY r.id,b.id""", (receipt_id,)
            ).fetchall()

    def employee(self, key):
        from .catalog import ref
        with self.db.transaction(self.session, "people") as connection:
            return ref(connection, "employee", key)

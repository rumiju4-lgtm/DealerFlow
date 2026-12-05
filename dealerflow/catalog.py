from decimal import Decimal
from uuid import UUID

from psycopg import sql

from .db import PERMISSIONS, audit, password_hash
from .domain import ZERO, amount, find, require


MASTER_FIELDS = {
    "supplier": ("code", "name", "phone"),
    "customer": ("code", "name", "phone", "tier", "credit_limit"),
    "product": ("sku", "name", "category", "piece_unit", "carton_qty", "inner_qty",
                "batch_tracking", "expiry_tracking"),
    "employee": ("name", "department", "designation", "joined", "salary", "phone",
                 "emergency", "blood_group"),
}

PRODUCT_NAME = "DealerFlow"


def company_profile(db, session=None):
    fields = "name,address,contact,tax_reference" if session else "name"
    query = sql.SQL("SELECT {} FROM company_profile WHERE singleton").format(
        sql.SQL(",").join(map(sql.Identifier, fields.split(",")))
    )
    with db.transaction(session) as connection:
        return connection.execute(query).fetchone() or {"name": PRODUCT_NAME}


def master(connection, kind, values):
    fields = MASTER_FIELDS[kind]
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING id").format(
        sql.Identifier(kind), sql.SQL(",").join(map(sql.Identifier, fields)),
        sql.SQL(",").join(sql.Placeholder() for _ in fields)
    )
    return connection.execute(query, tuple(values[field] for field in fields)).fetchone()["id"]


def ref(connection, kind, code, lock=False):
    field = "sku" if kind == "product" else "code"
    query = sql.SQL("SELECT * FROM {} WHERE upper({}) = upper(%s) {}").format(
        sql.Identifier(kind), sql.Identifier(field), sql.SQL("FOR UPDATE") if lock else sql.SQL("")
    )
    return find(connection, query, (code.strip(),), f"Unknown {kind} code: {code}",
                f"{kind}-এর কোড পাওয়া যায়নি: {code}")


def box_uid(value):
    try:
        if value.strip().startswith("{"):
            import json
            value = json.loads(value)["box_uid"]
        return str(UUID(value.strip()))
    except (AttributeError, ValueError, KeyError, TypeError):
        require(False, "Scan a DealerFlow QR or enter a valid box ID.",
                "DealerFlow QR স্ক্যান করুন অথবা সঠিক বক্স আইডি দিন।")


def current_price(connection, product, approved=True):
    return connection.execute(
        """SELECT * FROM price_version WHERE product_id=%s AND (NOT %s OR approved_at IS NOT NULL)
           ORDER BY CASE WHEN %s THEN approved_at END DESC, id DESC LIMIT 1""",
        (product, approved, approved),
    ).fetchone()


class Catalog:
    def __init__(self, db, session):
        self.db, self.session = db, session

    def save_master(self, kind, values):
        permission = "people" if kind == "employee" else "catalog"
        normalized = dict(values)
        if kind != "employee":
            key = "sku" if kind == "product" else "code"
            normalized[key] = values[key].strip().upper()
            require(normalized[key], "A unique code is required.", "একটি আলাদা কোড প্রয়োজন।")
        require(values["name"].strip(), "Enter a name.", "একটি নাম দিন।")
        with self.db.transaction(self.session, permission) as connection:
            identifier = master(connection, kind, normalized)
            audit(connection, self.session, "create", kind, identifier)
            return identifier

    def location(self, code, name, kind, linked_code=""):
        code = code.strip().upper()
        require(code and name.strip(), "Enter a location code and name.", "লোকেশনের কোড ও নাম দিন।")
        with self.db.transaction(self.session, "catalog") as connection:
            employee_id = warehouse_id = None
            if kind == "sr":
                employee_id = ref(connection, "employee", linked_code)["id"]
            elif kind == "quarantine":
                warehouse = ref(connection, "location", linked_code)
                require(warehouse["kind"] == "warehouse", "Select a warehouse.", "একটি গুদাম নির্বাচন করুন।")
                warehouse_id = warehouse["id"]
            identifier = connection.execute(
                "INSERT INTO location (code,name,kind,employee_id,warehouse_id) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                (code, name, kind, employee_id, warehouse_id),
            ).fetchone()["id"]
            audit(connection, self.session, "create", "location", identifier)
            return identifier

    def save_user(self, username, password, grants, active=True):
        username = username.strip().casefold()
        require(username and set(grants) <= PERMISSIONS.keys(), "Enter a valid user and grants.",
                "সঠিক ইউজারনেম ও অনুমতি দিন।")
        require(not password or len(password) >= 10, "Passwords must have at least 10 characters.",
                "পাসওয়ার্ড অন্তত ১০ অক্ষরের হতে হবে।")
        with self.db.transaction(self.session, "admin") as connection:
            existing = connection.execute(
                "SELECT id,administrator FROM app_user WHERE username=%s FOR UPDATE", (username,)
            ).fetchone()
            if existing:
                if existing["administrator"]:
                    require(active and password, "The administrator requires an active password.",
                            "অ্যাডমিন অ্যাকাউন্টের সক্রিয় পাসওয়ার্ড প্রয়োজন।")
                identifier = existing["id"]
                connection.execute(
                    "UPDATE app_user SET active=%s,password_hash=COALESCE(%s,password_hash) WHERE id=%s",
                    (active, password_hash(password) if password else None, identifier),
                )
            else:
                require(password, "New users need a password.", "নতুন ইউজারের পাসওয়ার্ড দিন।")
                identifier = connection.execute(
                    "INSERT INTO app_user (username,password_hash,active) VALUES (%s,%s,%s) RETURNING id",
                    (username, password_hash(password), active),
                ).fetchone()["id"]
            connection.execute("DELETE FROM app_grant WHERE user_id=%s", (identifier,))
            with connection.cursor() as cursor:
                cursor.executemany("INSERT INTO app_grant VALUES (%s,%s)",
                                   [(identifier, grant) for grant in grants])
            audit(connection, self.session, "save", "user", identifier, permissions=sorted(grants))
            return identifier

    def company(self, name, address, contact, tax_reference):
        require(name.strip(), "Enter the dealership name.", "ডিলারশিপের নাম দিন।")
        with self.db.transaction(self.session, "admin") as connection:
            connection.execute(
                """INSERT INTO company_profile (name,address,contact,tax_reference) VALUES (%s,%s,%s,%s)
                   ON CONFLICT (singleton) DO UPDATE SET name=EXCLUDED.name,address=EXCLUDED.address,
                       contact=EXCLUDED.contact,tax_reference=EXCLUDED.tax_reference""",
                (name.strip(),address,contact,tax_reference),
            )
            audit(connection,self.session,"save","company","profile")

    def propose_price(self, sku, purchase, overhead, tax, margin, wholesale_margin, sr_margin,
                      expense_from=None, expense_to=None, allocation_units=0):
        purchase, overhead, tax, margin, wholesale_margin, sr_margin = map(
            amount, (purchase, overhead, tax, margin, wholesale_margin, sr_margin)
        )
        require(purchase >= 0 and overhead >= 0 and 0 <= tax <= 100 and
                all(0 <= rate < 100 for rate in (margin, wholesale_margin, sr_margin)),
                "Check the cost, tax and margin values.", "খরচ, কর ও মার্জিনের মান যাচাই করুন।")
        with self.db.transaction(self.session, "price") as connection:
            product = ref(connection, "product", sku)
            if expense_from or expense_to:
                require(expense_from and expense_to and expense_from <= expense_to and allocation_units > 0,
                        "Enter an expense date range and expected allocation units.",
                        "খরচের সময়সীমা ও বরাদ্দের মোট একক দিন।")
                allocated = connection.execute(
                    """SELECT COALESCE(sum(l.debit-l.credit),0) AS total
                       FROM journal_line l JOIN journal j ON j.id=l.journal_id
                       WHERE l.account_code IN ('5200','5210','5220','5290')
                         AND j.business_date BETWEEN %s AND %s""", (expense_from, expense_to)
                ).fetchone()["total"]
                overhead += amount(max(ZERO, allocated) / Decimal(allocation_units))
            cost = purchase + overhead
            require(cost > 0, "The total cost must be positive.", "মোট খরচ শূন্যের বেশি হতে হবে।")
            prices = [amount(cost / (1 - rate / 100)) for rate in (margin, wholesale_margin, sr_margin)]
            identifier = connection.execute(
                """INSERT INTO price_version
                   (product_id,purchase_cost,overhead,tax_pct,margin_pct,retail,wholesale,sr)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (product["id"], purchase, overhead, tax, margin, *prices),
            ).fetchone()["id"]
            audit(connection, self.session, "propose", "price", identifier)
            return identifier

    def propose_offer(self, sku, customer, start, end, discount, buy, free):
        with self.db.transaction(self.session, "price") as connection:
            product_id = ref(connection, "product", sku)["id"]
            customer_id = ref(connection, "customer", customer)["id"] if customer else None
            identifier = connection.execute(
                """INSERT INTO offer (product_id,customer_id,start_on,end_on,discount_pct,buy_qty,free_qty)
                   VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (product_id, customer_id, start, end, discount, buy, free),
            ).fetchone()["id"]
            audit(connection, self.session, "propose", "offer", identifier)
            return identifier

    def approve(self, kind, identifier):
        require(kind in {"price_version", "offer"}, "Select a price or offer.", "দাম বা অফার নির্বাচন করুন।")
        with self.db.transaction(self.session, "approve_price") as connection:
            query = sql.SQL(
                "UPDATE {} SET approved_by=%s,approved_at=clock_timestamp() WHERE id=%s AND approved_at IS NULL RETURNING id"
            ).format(sql.Identifier(kind))
            find(connection, query, (self.session.id, identifier),
                 "The proposal is missing or is already approved.", "প্রস্তাবটি পাওয়া যায়নি অথবা ইতিমধ্যে অনুমোদিত।")
            audit(connection, self.session, "approve", kind, identifier)

    def review(self, employee, period, target, actual, collection, accuracy, attendance, supervisor, damage):
        with self.db.transaction(self.session, "people") as connection:
            worker = ref(connection, "employee", employee)
            connection.execute(
                """INSERT INTO kpi (employee_id,period,sales_target,sales_actual,collection_pct,accuracy_pct,
                                    attendance_pct,supervisor_pct,damage_pct,salary_snapshot)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (employee_id,period) DO UPDATE SET
                     sales_target=EXCLUDED.sales_target,sales_actual=EXCLUDED.sales_actual,
                     collection_pct=EXCLUDED.collection_pct,accuracy_pct=EXCLUDED.accuracy_pct,
                     attendance_pct=EXCLUDED.attendance_pct,supervisor_pct=EXCLUDED.supervisor_pct,
                     damage_pct=EXCLUDED.damage_pct""",
                (worker["id"], period.replace(day=1), target, actual, collection, accuracy, attendance,
                 supervisor, damage, worker["salary"]),
            )
            audit(connection, self.session, "review", "employee", worker["id"], period=period.isoformat())

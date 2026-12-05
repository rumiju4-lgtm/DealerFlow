from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from .catalog import Catalog, ref
from .db import Session, audit
from .domain import ReceiptItem, SaleItem, require, today
from .finance import Finance
from .inventory import Inventory
from .opening import apply_opening, workbook
from .sales import Sales


DEMO_PRODUCTS = (
    "Butter biscuits,Chocolate wafers,Potato crackers,Orange cream biscuits,Instant noodles,"
    "Egg noodles,Vermicelli,Puffed rice,Chinigura rice,Miniket rice,Red lentils,Chickpeas,"
    "Soybean oil,Mustard oil,Black tea,Green tea,Instant coffee,Milk chocolate,Dark chocolate,"
    "Mango juice,Orange juice,Cola,Lemon soda,Mineral water,Powdered milk,Sweetened milk,"
    "Iodized salt,Refined sugar,Turmeric powder,Chili powder,Tomato ketchup,Soy sauce,"
    "Bath soap,Hand wash,Anti-dandruff shampoo,Baby shampoo,Herbal toothpaste,Soft toothbrush,"
    "Face wash,Body lotion,Roll-on deodorant,Shaving foam,Hair oil,Baby wipes,"
    "Laundry detergent,Laundry bar,Dishwashing liquid,Dishwashing bar,Floor cleaner,"
    "Toilet cleaner,Facial tissues,Kitchen towels,Liquid disinfectant,Trash bags"
).split(",")


def demo_rows(day=None):
    day = day or today()
    return {
        "Stock": [(f"SUP{i:03}", f"WH{1+i%2}", f"SKU{i:03}", f"OPEN-{i:03}", day + timedelta(days=240),
                   3, 5, 14 + i % 11) for i in range(1, len(DEMO_PRODUCTS) + 1)],
        "Customers": [(f"CUS{i:03}", 100 + i * 5, 30 + i * 3) for i in range(1, 55)],
        "Suppliers": [(f"SUP{i:03}", 500 + i * 5) for i in range(1, 55)],
        "Cash": [("cash", 50000), ("bank", 150000), ("mobile", 35000)],
    }


class SeedTransaction:
    def __init__(self, db, connection):
        self.allowed = db.allowed
        self.connection = connection

    @contextmanager
    def transaction(self, session=None, permission=None):
        require(self.allowed(self.connection, session, permission), "Demo seeding requires admin access.",
                "ডেমো ডেটা লোড করতে অ্যাডমিন অনুমতি লাগে।")
        yield self.connection


def seed_demo(db, export=None):
    require(db.settings.mode == "demo", "Choose a demo database to load demo records.",
            "ডেমো রেকর্ড লোড করতে ডেমো ডেটাবেস বেছে নিন।")
    day = today()
    start = day - timedelta(days=6)
    output = BytesIO()
    workbook(output, demo_rows(start))
    if export:
        workbook(export, demo_rows(start))
    with db.transaction() as connection:
        connection.execute("SET LOCAL statement_timeout TO '90s'")
        connection.execute("SELECT pg_advisory_xact_lock(640071, 2)")
        registry = connection.execute("SELECT mode FROM installation").fetchone()
        require(registry and registry["mode"] == "demo", "Demo data is restricted to demo databases.",
                "ডেমো ডেটা শুধু ডেমো ডেটাবেসে লোড করা যাবে।")
        if connection.execute("SELECT 1 FROM opening_batch WHERE reference='dealerflow-demo-v1'").fetchone():
            return False
        user = connection.execute("SELECT id FROM app_user WHERE username='admin' AND active").fetchone()
        require(user, "An active demo administrator is required.", "সক্রিয় ডেমো অ্যাডমিন প্রয়োজন।")
        session = Session(user["id"], "admin", frozenset(), True)
        scoped = SeedTransaction(db, connection)
        catalog, stock, sales, finance = Catalog(scoped, session), Inventory(scoped, session), Sales(scoped, session), Finance(scoped, session)
        catalog.company("DealerFlow Demo Distribution","Demo warehouse network", "", "")
        for number in (1, 2):
            catalog.location(f"WH{number}", f"Warehouse {number}", "warehouse")
            catalog.location(f"Q{number}", f"Warehouse {number} Returns & Quarantine", "quarantine", f"WH{number}")
        for i, name in enumerate(DEMO_PRODUCTS, 1):
            sku = f"SKU{i:03}"
            category = "Food & Beverage" if i <= 32 else "Personal Care" if i <= 44 else "Home Care"
            catalog.save_master("product", {
                "sku": sku, "name": name, "category": category, "piece_unit": "pcs",
                "carton_qty": 24, "inner_qty": 6, "batch_tracking": True, "expiry_tracking": True,
            })
            catalog.save_master("supplier", {"code": f"SUP{i:03}", "name": f"Demo {name} Distribution", "phone": ""})
            catalog.save_master("customer", {"code": f"CUS{i:03}", "name": f"Demo Retail Shop {i:02}",
                                             "phone": "", "tier": "wholesale" if i % 4 == 0 else "retail",
                                             "credit_limit": 12000})
            employee = catalog.save_master("employee", {
                "name": f"Demo Team Member {i:02}", "department": "Distribution" if i <= 5 else "Operations",
                "designation": "Sales Representative" if i <= 5 else "Operations Associate",
                "joined": start - timedelta(days=200 + i), "salary": 20000 + i * 75, "phone": "",
                "emergency": "", "blood_group": "",
            })
            if i <= 5:
                catalog.location(f"SR{i}", f"Sales Representative {i}", "sr", f"DF-EMP-{employee}")
            price = catalog.propose_price(sku, 14 + i%11, Decimal("1.70"), 5, 22, 15, 17)
            catalog.approve("price_version", price)
            catalog.review(f"DF-EMP-{employee}", day, 75000, 22500 + i * 1450, 80 + i%21,
                           94, 90 + i%11, 89, i%7)
        apply_opening(connection, session, output.getvalue(), start, "DEMO-OPEN-001")
        for i in range(1, 55):
            location, sku, supplier, customer = f"WH{1+i%2}", f"SKU{i:03}", f"SUP{i:03}", f"CUS{i:03}"
            _, boxes = stock.receive(supplier, location, f"DEMO-GRN-{i:03}", start,
                          [ReceiptItem(sku=sku, batch=f"BATCH-{i:03}", expiry=day + timedelta(days=90+i),
                                       cartons=2, loose=5, unit_purchase=14+i%11,
                                       unit_direct=Decimal("0.50"), input_tax=Decimal("8.00"))])
            stock_item = SaleItem(sku=sku, quantity=4, box=boxes[0])
            order = sales.order(customer, "", day, [stock_item])
            identifier = sales.invoice(customer, location, day, day + timedelta(days=i%15), [stock_item], order_id=order)
            finance.payment(customer, day, "collection", "cash", 10, identifier, None, "Demo collection")
            finance.payment(customer, day, "advance", "mobile", 45, None, None, f"DEMO-MOB-{i:03}")
            loan = finance.loan(customer, day, 125 + i, 5, 3, day + timedelta(days=30), "cash")
            finance.repay(loan, day, 12, "cash")
            finance.cash("expense", day, 30 + i, "cash", expense=("salary","transport","warehouse","other")[i%4],
                         reference=f"DEMO-EXP-{i:03}")
            if i <= 6:
                line = connection.execute("SELECT id FROM invoice_line WHERE invoice_id=%s",(identifier,)).fetchone()
                returned = sales.return_goods(line["id"],location,day,1,1,"damage" if i%2 else "customer_return")
                stock.claim(returned,day,"return" if i%2 else "adjustment",1,10,f"DEMO-CLAIM-{i:03}")
        for i in range(1, 6):
            location, sku, customer = f"WH{1+i%2}", f"SKU{i:03}", f"CUS{i:03}"
            employee = ref(connection, "location", f"SR{i}")["employee_id"]
            code = connection.execute("SELECT code FROM employee WHERE id=%s", (employee,)).fetchone()["code"]
            shift = stock.open_shift(code, location, day)
            box = connection.execute(
                """SELECT box_id FROM stock_detail WHERE sku=%s AND location=%s AND NOT opened ORDER BY expiry LIMIT 1""",
                (sku, location),
            ).fetchone()
            uid = str(box["box_id"])
            stock.move([uid], day, "issue", shift_id=shift)
            sales.invoice(customer, "", day, day, [SaleItem(sku=sku, quantity=5, box=uid)],
                          shift_id=shift, payment_method="cash", payment_amount=50)
            stock.move([uid], day, "return_sr", shift_id=shift)
            stock.close_shift(shift, 50, "")
        connection.execute("INSERT INTO opening_batch (reference) VALUES ('dealerflow-demo-v1')")
        audit(connection, session, "load", "demo", "v1", products=len(DEMO_PRODUCTS))
    return True

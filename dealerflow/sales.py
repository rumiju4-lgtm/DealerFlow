from collections import defaultdict
from uuid import uuid4

from .catalog import box_uid, current_price, ref
from .db import audit
from .domain import STOCK_PICK, ZERO, amount, entry, find, journal, posting_day, require, unit_quantity
from .inventory import active_shift, event, quarantine, stock_box, warehouse


def due_balance(connection, customer):
    return connection.execute(
        "SELECT COALESCE(sum(debit-credit),0) AS balance FROM journal_line WHERE account_code='1100' AND customer_id=%s",
        (customer,),
    ).fetchone()["balance"]


def order_lines(connection, items):
    requests = defaultdict(int)
    for item in items:
        product = ref(connection, "product", item.sku)
        requests[product["id"]] += unit_quantity(product, item.quantity, item.unit)
    return requests


class Sales:
    def __init__(self, db, session):
        self.db, self.session = db, session

    def order(self, customer_code, employee_code, day, items):
        require(items, "Add at least one product.", "অন্তত একটি পণ্য যোগ করুন।")
        with self.db.transaction(self.session, "sell") as connection:
            posting_day(connection, day)
            customer = ref(connection, "customer", customer_code)
            worker = ref(connection, "employee", employee_code) if employee_code else None
            order = connection.execute(
                "INSERT INTO sales_order (customer_id,employee_id,business_date) VALUES (%s,%s,%s) RETURNING id",
                (customer["id"], worker["id"] if worker else None, day),
            ).fetchone()["id"]
            for product, qty in order_lines(connection, items).items():
                connection.execute("INSERT INTO sales_order_line VALUES (%s,%s,%s)", (order, product, qty))
            audit(connection, self.session, "create", "order", order)
            return order

    def invoice(self, customer_code, location, day, due, items, shift_id=None, order_id=None,
                override=False, payment_method=None, payment_amount=0):
        require(items and due >= day, "Enter sale items and a valid due date.",
                "বিক্রির পণ্য ও পরিশোধের সঠিক তারিখ দিন।")
        with self.db.transaction(self.session, "sell") as connection:
            posting_day(connection, day)
            customer = ref(connection, "customer", customer_code, lock=True)
            shift = active_shift(connection, shift_id, day) if shift_id else None
            location_id = shift["location_id"] if shift else warehouse(connection, location)
            if order_id:
                order = find(connection, "SELECT * FROM sales_order WHERE id=%s FOR UPDATE",
                             (order_id,), "Order not found.", "অর্ডার পাওয়া যায়নি।")
                expected = {row["product_id"]: row["quantity"] for row in connection.execute(
                    "SELECT product_id,quantity FROM sales_order_line WHERE order_id=%s", (order_id,)
                )}
                require(order["status"] == "open" and order["customer_id"] == customer["id"] and
                        day >= order["business_date"] and expected == order_lines(connection, items),
                        "Match the open order's customer, date and ordered quantities.",
                        "খোলা অর্ডারের গ্রাহক, তারিখ ও পণ্যের সংখ্যা মিলিয়ে দিন।")
            lines, subtotal, total_tax, cost_total = {}, ZERO, ZERO, ZERO
            sale_requests = sorted(items, key=lambda item: (item.sku.upper(), not item.box, item.unit != "carton"))
            by_sku = defaultdict(list)
            for item in sale_requests:
                by_sku[item.sku.strip().upper()].append(item)
            for sku, requests in by_sku.items():
                product = ref(connection, "product", sku)
                price = current_price(connection, product["id"])
                require(price, f"Approve a price for {sku} before sale.",
                        f"বিক্রির আগে {sku}-এর দাম অনুমোদন করুন।")
                offer = connection.execute(
                    """SELECT * FROM offer WHERE product_id=%s AND approved_at IS NOT NULL
                       AND %s BETWEEN start_on AND end_on AND (customer_id=%s OR customer_id IS NULL)
                       ORDER BY (customer_id IS NOT NULL) DESC,approved_at DESC,id DESC LIMIT 1""",
                    (product["id"], day, customer["id"]),
                ).fetchone()
                discount = offer["discount_pct"] if offer else ZERO
                rate = amount(price[customer["tier"]] * (1 - discount / 100))
                paid_qty = 0
                for item in requests:
                    uid = box_uid(item.box) if item.box else None
                    carton = item.unit == "carton"
                    candidates = connection.execute(
                        STOCK_PICK, (product["id"], location_id, day, uid, uid, carton, product["carton_qty"])
                    ).fetchall()
                    pending = unit_quantity(product, item.quantity, item.unit)
                    paid_qty += pending
                    for box in candidates:
                        plan = lines.setdefault(box["box_id"], [box, 0, 0, rate, price, offer])
                        available = box["remaining"] - plan[1]
                        if carton and available != box["capacity"]:
                            continue
                        sold = min(pending, available)
                        plan[1] += sold
                        pending -= sold
                        if not pending:
                            break
                    require(not pending, f"Insufficient eligible stock for {sku}.",
                            f"{sku}-এর বিক্রয়যোগ্য স্টক যথেষ্ট নেই।")
                free = paid_qty // offer["buy_qty"] * offer["free_qty"] if offer and offer["buy_qty"] else 0
                if free:
                    eligible = connection.execute(STOCK_PICK, (product["id"], location_id, day, None, None,
                                                               False, product["carton_qty"])).fetchall()
                    for box in eligible:
                        plan = lines.setdefault(box["box_id"], [box, 0, 0, rate, price, offer])
                        take = min(free, box["remaining"] - plan[1])
                        plan[2] += take
                        free -= take
                        if not free:
                            break
                    require(not free, "Insufficient stock to fulfill the approved free-piece offer.",
                            "অনুমোদিত ফ্রি পিসের অফার পূরণ করার মতো স্টক নেই।")
            line_totals = {}
            for identifier, (box, paid, free, rate, price, _) in lines.items():
                if paid + free == 0:
                    continue
                net = amount(rate * paid)
                tax = amount(net * price["tax_pct"] / 100)
                subtotal += net
                total_tax += tax
                cost_total += amount(box["unit_landed"] * (paid + free))
                line_totals[identifier] = tax
            total = subtotal + total_tax
            collected = amount(payment_amount)
            require(0 <= collected <= total and (payment_method or not collected),
                    "Enter a payment method and a collection amount within the invoice total.",
                    "চালানের মোট টাকার মধ্যে আদায়ের পরিমাণ এবং পেমেন্ট পদ্ধতি দিন।")
            prior_due = due_balance(connection, customer["id"])
            if total - collected > 0 and prior_due + total - collected > customer["credit_limit"]:
                require(override and self.db.allowed(connection, self.session, "credit_override"),
                        "Credit limit exceeded. Authorized approval is required.",
                        "বাকির সীমা অতিক্রম করেছে। অনুমোদন প্রয়োজন।")
            identifier = connection.execute(
                """INSERT INTO invoice (customer_id,location_id,shift_id,order_id,business_date,due_date,subtotal,tax)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (customer["id"], location_id, shift_id, order_id, day, due, subtotal, total_tax),
            ).fetchone()["id"]
            for box_id, tax in line_totals.items():
                box, paid, free, rate, price, offer = lines[box_id]
                qty = paid + free
                connection.execute("UPDATE stock_box SET remaining=remaining-%s,opened=true WHERE id=%s", (qty, box_id))
                connection.execute(
                    """INSERT INTO invoice_line
                         (invoice_id,box_id,quantity,free_qty,unit_price,unit_cost,tax,price_version_id,offer_id,was_opened)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (identifier, box_id, qty, free, rate, box["unit_landed"], tax, price["id"],
                     offer["id"] if offer else None, box["opened"]),
                )
                event(connection, self.session, box_id, day, "sale", identifier, qty, source=location_id, shift=shift_id)
            journal(connection, self.session, day, "invoice", identifier, f"DF-{identifier:07}",
                    [entry("1100", total, customer["id"]), entry("4000", -subtotal), entry("2200", -total_tax),
                     entry("5000", cost_total), entry("1200", -cost_total)])
            if order_id:
                connection.execute("UPDATE sales_order SET status='fulfilled' WHERE id=%s", (order_id,))
            if collected:
                from .finance import payment
                payment(connection, self.session, customer["id"], day, "collection", payment_method,
                        collected, identifier, shift_id, "Point of sale")
            audit(connection, self.session, "post", "invoice", identifier, credit_override=bool(override))
            return identifier

    def cancel(self, invoice_id, day, note):
        require(note.strip(), "Enter a cancellation reason.", "চালান বাতিলের কারণ দিন।")
        with self.db.transaction(self.session, "cancel") as connection:
            posting_day(connection, day)
            invoice = find(connection, "SELECT * FROM invoice WHERE id=%s FOR UPDATE", (invoice_id,),
                           "Invoice not found.", "চালান পাওয়া যায়নি।")
            require(not invoice["cancelled_at"] and day >= invoice["business_date"],
                    "Select a posted invoice and a valid correction date.",
                    "পোস্ট করা চালান ও সংশোধনের সঠিক তারিখ দিন।")
            activity = connection.execute(
                """SELECT 1 FROM payment WHERE invoice_id=%s UNION ALL
                   SELECT 1 FROM sales_return r JOIN invoice_line i ON i.id=r.invoice_line_id WHERE i.invoice_id=%s""",
                (invoice_id, invoice_id),
            ).fetchone()
            require(not activity, "Use the return workflow for paid or partially returned invoices.",
                    "পেমেন্ট বা আংশিক ফেরত থাকা চালানের জন্য ফেরতের কার্যপ্রবাহ ব্যবহার করুন।")
            if invoice["shift_id"]:
                active_shift(connection, invoice["shift_id"], day)
            lines = connection.execute("SELECT * FROM invoice_line WHERE invoice_id=%s ORDER BY box_id", (invoice_id,))
            for line in lines:
                box = stock_box(connection, str(line["box_id"]))
                require(box["location_id"] == invoice["location_id"],
                        "Move the remaining stock back to the invoice location before cancelling.",
                        "বাতিলের আগে অবশিষ্ট স্টক চালানের লোকেশনে ফেরত আনুন।")
                restored = box["remaining"] + line["quantity"]
                unopened = not line["was_opened"] and line["quantity"] == box["capacity"]
                connection.execute("UPDATE stock_box SET remaining=%s,opened=%s WHERE id=%s",
                                   (restored, not unopened, line["box_id"]))
                event(connection, self.session, line["box_id"], day, "void", invoice_id, line["quantity"],
                      target=box["location_id"], shift=invoice["shift_id"])
            reversal = [entry(row["account_code"], row["credit"] - row["debit"], row["customer_id"],
                              row["supplier_id"]) for row in connection.execute(
                """SELECT l.* FROM journal_line l JOIN journal j ON j.id=l.journal_id
                   WHERE j.source='invoice' AND j.source_id=%s""", (str(invoice_id),)
            )]
            journal(connection, self.session, day, "invoice_void", invoice_id, note, reversal)
            connection.execute("UPDATE invoice SET cancelled_at=clock_timestamp() WHERE id=%s", (invoice_id,))
            if invoice["order_id"]:
                connection.execute("UPDATE sales_order SET status='open' WHERE id=%s", (invoice["order_id"],))
            audit(connection, self.session, "void", "invoice", invoice_id, reason=note)

    def return_goods(self, line_id, location, day, quantity, paid_qty, reason):
        require(reason in {"customer_return", "damage", "expired"} and 0 <= paid_qty <= quantity and quantity > 0,
                "Enter the total and paid quantities being returned.", "ফেরত পণ্যের মোট ও মূল্য-পরিশোধিত পিস দিন।")
        with self.db.transaction(self.session, "stock") as connection:
            posting_day(connection, day)
            find(connection, """
                SELECT c.id FROM customer c JOIN invoice i ON i.customer_id=c.id
                JOIN invoice_line il ON il.invoice_id=i.id WHERE il.id=%s FOR UPDATE OF c
                """, (line_id,), "Invoice line not found.", "চালানের লাইন পাওয়া যায়নি।")
            line = find(connection, """
                SELECT il.*,i.customer_id,i.cancelled_at,i.business_date FROM invoice_line il
                JOIN invoice i ON i.id=il.invoice_id WHERE il.id=%s FOR UPDATE OF i
                """, (line_id,), "Invoice line not found.", "চালানের লাইন পাওয়া যায়নি।")
            require(not line["cancelled_at"] and day >= line["business_date"],
                    "Returns require a posted invoice and valid date.", "ফেরতের জন্য পোস্ট করা চালান ও সঠিক তারিখ দিন।")
            prior = connection.execute(
                """SELECT COALESCE(sum(quantity),0) AS qty,COALESCE(sum(paid_qty),0) AS paid,
                          COALESCE(sum(tax_credit),0) AS tax FROM sales_return WHERE invoice_line_id=%s""", (line_id,),
            ).fetchone()
            paid_original = line["quantity"] - line["free_qty"]
            require(prior["paid"] + paid_qty <= paid_original and
                    prior["qty"] - prior["paid"] + quantity - paid_qty <= line["free_qty"],
                    "Returned quantities exceed the paid or free stock sold.",
                    "ফেরত পিসের সংখ্যা বিক্রীত বা ফ্রি পিসের চেয়ে বেশি।")
            box = stock_box(connection, str(line["box_id"]))
            target = quarantine(connection, warehouse(connection, location))
            new_box = uuid4()
            connection.execute(
                """INSERT INTO stock_box (id,receipt_line_id,capacity,remaining,opened,location_id,label_version_id,label_price)
                   SELECT %s,receipt_line_id,%s,%s,true,%s,label_version_id,label_price FROM stock_box WHERE id=%s""",
                (new_box, quantity, quantity, target, line["box_id"]),
            )
            net = amount(paid_qty * line["unit_price"])
            tax = (amount(line["tax"] * (prior["paid"] + paid_qty) / paid_original) - prior["tax"]
                   if paid_original else ZERO)
            due = connection.execute("SELECT balance FROM invoice_due WHERE id=%s", (line["invoice_id"],)).fetchone()
            receivable = min(due["balance"], net + tax)
            advance = net + tax - receivable
            identifier = connection.execute(
                """INSERT INTO sales_return
                   (invoice_line_id,stock_box_id,business_date,quantity,paid_qty,reason,net_credit,tax_credit)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (line_id, new_box, day, quantity, paid_qty, reason, net, tax),
            ).fetchone()["id"]
            cost = amount(line["unit_cost"] * quantity)
            journal(connection, self.session, day, "sale_return", identifier, reason,
                    [entry("4010", net), entry("2200", tax), entry("1100", -receivable, line["customer_id"]),
                     entry("2100", -advance, line["customer_id"]), entry("1200", cost), entry("5000", -cost)])
            event(connection, self.session, new_box, day, reason, identifier, quantity, target=target)
            audit(connection, self.session, "return", "sale", identifier, original_box=str(box["box_id"]))
            return str(new_box)

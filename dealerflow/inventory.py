from uuid import uuid4

from .catalog import box_uid, current_price, ref
from .db import audit
from .domain import ZERO, amount, entry, find, journal, posting_day, require


def warehouse(connection, code):
    record = ref(connection, "location", code)
    require(record["kind"] == "warehouse", "Select a warehouse.", "একটি গুদাম নির্বাচন করুন।")
    return record["id"]


def quarantine(connection, warehouse_id):
    return find(connection, "SELECT id FROM location WHERE warehouse_id=%s", (warehouse_id,),
                "Set up a quarantine location for this warehouse.",
                "এই গুদামের জন্য কোয়ারেন্টিন লোকেশন তৈরি করুন।")["id"]


def event(connection, session, box, day, reason, reference, qty, source=None, target=None, shift=None):
    connection.execute(
        """INSERT INTO stock_event
             (box_id,business_date,reason,ref,quantity,from_location,to_location,shift_id,actor_id)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (box, day, reason, str(reference), qty, source, target, shift, session.id),
    )


def stock_box(connection, value):
    return find(connection, """
        SELECT sd.*,b.receipt_line_id FROM stock_detail sd JOIN stock_box b ON b.id=sd.box_id
        WHERE sd.box_id=%s FOR UPDATE OF b
        """, (box_uid(value),), "Box not found.", "বক্স পাওয়া যায়নি।")


def active_shift(connection, identifier, day=None):
    shift = find(connection, """SELECT s.*, l.id AS location_id
                   FROM sr_shift s JOIN location l ON l.employee_id=s.employee_id
                   WHERE s.id=%s FOR UPDATE OF s""",
                 (identifier,), "SR shift not found.", "এসআর শিফট পাওয়া যায়নি।")
    require(shift["closed_at"] is None and (day is None or day == shift["business_date"]),
            "Select an open shift for the posting date.", "লেনদেনের তারিখের একটি খোলা শিফট দিন।")
    return shift


def receive(connection, session, supplier, location, supplier_ref, day, items, opening=False):
    require(items and supplier_ref.strip(), "Enter a reference and at least one receipt line.",
            "রেফারেন্স এবং মাল গ্রহণের অন্তত একটি লাইন দিন।")
    supplier_id = ref(connection, "supplier", supplier)["id"]
    location_id = warehouse(connection, location)
    receipt_id = connection.execute(
        """INSERT INTO receipt (supplier_id,warehouse_id,supplier_ref,business_date,opening)
           VALUES (%s,%s,%s,%s,%s) RETURNING id""",
        (supplier_id, location_id, supplier_ref.strip(), day, opening),
    ).fetchone()["id"]
    boxes, total, taxes = [], ZERO, ZERO
    for item in items:
        product = ref(connection, "product", item.sku)
        require(not product["batch_tracking"] or item.batch.strip(),
                "Enter the batch number for the selected product.", "এই পণ্যের ব্যাচ নম্বর দিন।")
        require(not product["expiry_tracking"] or item.expiry and item.expiry >= day,
                "Enter a usable expiry date for this receipt.", "মাল গ্রহণের জন্য সঠিক মেয়াদ দিন।")
        carton_qty = product["carton_qty"]
        qty = item.cartons * carton_qty + item.loose
        require(qty > 0, "Receive at least one piece.", "অন্তত এক পিস মাল গ্রহণ করুন।")
        price = current_price(connection, product["id"]) or current_price(connection, product["id"], approved=False)
        require(price or not item.cartons, "Create a price proposal before printing carton labels.",
                "কার্টনের লেবেল ছাপার আগে একটি দাম প্রস্তাব তৈরি করুন।")
        cost = amount(item.unit_purchase + item.unit_direct)
        line = connection.execute(
            """INSERT INTO receipt_line
                 (receipt_id,product_id,batch,expiry,quantity,unit_purchase,unit_landed,input_tax)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (receipt_id, product["id"], item.batch, item.expiry, qty, item.unit_purchase, cost, item.input_tax),
        ).fetchone()["id"]
        packed = [(uuid4(), carton_qty, False) for _ in range(item.cartons)]
        if item.loose:
            packed.append((uuid4(), item.loose, True))
        snapshot = amount(price["retail"] * (1 + price["tax_pct"] / 100)) if price else None
        with connection.cursor() as cursor:
            cursor.executemany(
                """INSERT INTO stock_box
                   (id,receipt_line_id,capacity,remaining,opened,location_id,label_version_id,label_price)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                [(identifier, line, quantity, quantity, opened, location_id,
                  price["id"] if price else None, snapshot) for identifier, quantity, opened in packed],
            )
            cursor.executemany(
                """INSERT INTO stock_event (box_id,business_date,reason,ref,quantity,to_location,actor_id)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                [(identifier, day, "opening" if opening else "receipt", str(receipt_id),
                  quantity, location_id, session.id) for identifier, quantity, _ in packed],
            )
        boxes.extend(str(identifier) for identifier, _, _ in packed)
        total += amount(cost * qty)
        taxes += item.input_tax
    journal(connection, session, day, "opening_stock" if opening else "receipt", receipt_id,
            supplier_ref, [entry("1200", total), entry("1250", taxes),
                           entry("3000", -total-taxes) if opening else
                           entry("2000", -total-taxes, supplier=supplier_id)])
    audit(connection, session, "receive", "receipt", receipt_id, boxes=len(boxes), opening=opening)
    return receipt_id, boxes


class Inventory:
    def __init__(self, db, session):
        self.db, self.session = db, session

    def receive(self, supplier, location, reference, day, items):
        with self.db.transaction(self.session, "receiving") as connection:
            posting_day(connection, day)
            return receive(connection, self.session, supplier, location, reference, day, items)

    def open_shift(self, employee, location, day):
        with self.db.transaction(self.session, "stock") as connection:
            posting_day(connection, day)
            worker = ref(connection, "employee", employee)
            location_id = warehouse(connection, location)
            find(connection, "SELECT id FROM location WHERE employee_id=%s", (worker["id"],),
                 "Set up an SR stock location for this employee.", "এই কর্মীর এসআর স্টক লোকেশন তৈরি করুন।")
            identifier = connection.execute(
                "INSERT INTO sr_shift (employee_id,warehouse_id,business_date) VALUES (%s,%s,%s) RETURNING id",
                (worker["id"], location_id, day),
            ).fetchone()["id"]
            audit(connection, self.session, "open", "shift", identifier)
            return identifier

    def move(self, boxes, day, action, target_code="", shift_id=None):
        require(boxes and action in {"issue", "return_sr", "transfer", "quarantine"},
                "Select a stock movement and at least one box.", "স্টক স্থানান্তরের ধরন ও অন্তত একটি বক্স দিন।")
        with self.db.transaction(self.session, "stock") as connection:
            posting_day(connection, day)
            shift = active_shift(connection, shift_id, day) if action in {"issue", "return_sr"} else None
            transfer_id = warehouse(connection, target_code) if action == "transfer" else None
            reference = str(uuid4())
            for value in sorted(set(box_uid(value) for value in boxes)):
                box = stock_box(connection, value)
                source = box["location_id"]
                require(box["remaining"] > 0, "Only boxes with stock can be moved.",
                        "স্টক আছে এমন বক্স স্থানান্তর করা যাবে।")
                if action == "issue":
                    require(source == shift["warehouse_id"] and (not box["expiry"] or box["expiry"] >= day),
                            "The box must be usable stock from the shift warehouse.",
                            "বক্সটি শিফটের গুদামের ব্যবহারযোগ্য স্টক হতে হবে।")
                    target = shift["location_id"]
                elif action == "return_sr":
                    require(source == shift["location_id"], "This box is not assigned to the shift.",
                            "বক্সটি এই শিফটে ইস্যু করা হয়নি।")
                    target = shift["warehouse_id"]
                    if box["expiry"] and box["expiry"] < day:
                        target = quarantine(connection, target)
                else:
                    require(box["kind"] == "warehouse", "Select a box from a warehouse.",
                            "গুদাম থেকে একটি বক্স নির্বাচন করুন।")
                    target = transfer_id if action == "transfer" else quarantine(connection, source)
                require(source != target, "The destination must differ from the source.",
                        "গন্তব্য লোকেশনটি উৎস লোকেশন থেকে আলাদা হতে হবে।")
                connection.execute("UPDATE stock_box SET location_id=%s WHERE id=%s", (target, box["box_id"]))
                event(connection, self.session, box["box_id"], day, action, reference, box["remaining"],
                      source, target, shift_id if shift else None)
            audit(connection, self.session, action, "stock", reference, boxes=len(boxes))
            return reference

    def claim(self, value, day, kind, qty, credit, reference):
        credit = amount(credit)
        require(kind in {"return", "adjustment", "writeoff"} and credit >= 0 and reference.strip(),
                "Enter a claim type, reference and valid credit.", "দাবির ধরন, রেফারেন্স ও সঠিক ক্রেডিট দিন।")
        with self.db.transaction(self.session, "adjust") as connection:
            posting_day(connection, day)
            box = stock_box(connection, value)
            require(box["kind"] == "quarantine" or kind == "writeoff" and box["kind"] == "warehouse",
                    "Move returned stock into quarantine first.", "ফেরত স্টক আগে কোয়ারেন্টিনে নিন।")
            require(0 < qty <= box["remaining"], "The quantity exceeds remaining stock.",
                    "পরিমাণ অবশিষ্ট স্টকের চেয়ে বেশি।")
            require(kind != "writeoff" or credit == 0, "A write-off cannot include supplier credit.",
                    "স্টক ঘাটতিতে সাপ্লায়ার ক্রেডিট থাকবে না।")
            require(kind != "adjustment" or credit > 0, "A supplier adjustment requires a credit amount.",
                    "সাপ্লায়ার মূল্য সমন্বয়ে ক্রেডিটের পরিমাণ দিন।")
            claim = connection.execute(
                """INSERT INTO supplier_claim (box_id,business_date,kind,quantity,credit_amount,reference)
                   VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
                (box["box_id"], day, kind, qty, credit, reference),
            ).fetchone()["id"]
            cost = ZERO
            if kind != "adjustment":
                cost = amount(box["unit_landed"] * qty)
                connection.execute("UPDATE stock_box SET remaining=remaining-%s,opened=true WHERE id=%s",
                                   (qty, box["box_id"]))
                event(connection, self.session, box["box_id"], day, kind, claim, qty, source=box["location_id"])
            entries = [entry("2000", credit, supplier=box["supplier_id"]), entry("1200", -cost)]
            difference = cost - credit
            entries.append(entry("5100" if difference >= 0 else "4200", difference))
            journal(connection, self.session, day, "supplier_claim", claim, reference, entries)
            audit(connection, self.session, kind, "supplier_claim", claim)
            return claim

    def close_shift(self, identifier, counted, note):
        counted = amount(counted)
        require(counted >= 0, "Cash count cannot be negative.", "ক্যাশ গণনা ঋণাত্মক হতে পারে না।")
        with self.db.transaction(self.session, "close") as connection:
            day = find(connection, "SELECT business_date FROM sr_shift WHERE id=%s", (identifier,),
                       "SR shift not found.", "এসআর শিফট পাওয়া যায়নি।")["business_date"]
            posting_day(connection, day)
            shift = active_shift(connection, identifier, day)
            left = connection.execute("SELECT 1 FROM stock_box WHERE location_id=%s AND remaining>0 LIMIT 1",
                                      (shift["location_id"],)).fetchone()
            require(not left, "Return all remaining SR stock before closing.",
                    "শিফট বন্ধের আগে অবিক্রীত এসআর স্টক গুদামে ফেরত দিন।")
            expected = connection.execute(
                """SELECT COALESCE(sum(CASE WHEN kind='refund' THEN -amount ELSE amount END),0) AS total
                   FROM payment WHERE shift_id=%s AND method='cash'""", (identifier,),
            ).fetchone()["total"]
            require(counted == expected or note.strip(), "Explain the cash difference before closing.",
                    "শিফট বন্ধের আগে ক্যাশের পার্থক্যের কারণ লিখুন।")
            connection.execute(
                "UPDATE sr_shift SET counted_cash=%s,expected_cash=%s,note=%s,closed_at=clock_timestamp() WHERE id=%s",
                (counted, expected, note, identifier),
            )
            audit(connection, self.session, "close", "shift", identifier, difference=str(counted - expected))
            return counted - expected

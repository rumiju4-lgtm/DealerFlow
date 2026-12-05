from calendar import monthrange
from datetime import date
from uuid import uuid4

from .catalog import ref
from .db import audit
from .domain import CASH_ACCOUNTS, EXPENSE_ACCOUNTS, ZERO, amount, entry, find, journal, posting_day, require
from .inventory import active_shift
from .sales import due_balance


def payment(connection, session, customer, day, kind, method, value, invoice_id=None, shift_id=None, reference=""):
    value = amount(value)
    require(value > 0 and kind in {"collection", "advance", "apply_advance", "refund"},
            "Choose a payment type and positive amount.", "পেমেন্টের ধরন ও শূন্যের বেশি পরিমাণ দিন।")
    require(method in CASH_ACCOUNTS or kind == "apply_advance" and method == "advance",
            "Choose a valid payment method.", "একটি সঠিক পেমেন্ট পদ্ধতি নির্বাচন করুন।")
    if method in {"bank", "mobile"}:
        require(reference.strip(), "Enter the bank or mobile payment reference.",
                "ব্যাংক বা মোবাইল পেমেন্টের রেফারেন্স দিন।")
    if shift_id:
        active_shift(connection, shift_id, day)
    if invoice_id:
        find(connection, "SELECT id FROM invoice WHERE id=%s FOR UPDATE", (invoice_id,),
             "Invoice not found.", "চালান পাওয়া যায়নি।")
        invoice = find(connection, "SELECT * FROM invoice_due WHERE id=%s AND customer_id=%s", (invoice_id, customer),
                       "The invoice is unavailable for this customer.", "এই গ্রাহকের চালানটি পাওয়া যায়নি।")
        require(day >= invoice["business_date"] and kind in {"collection", "apply_advance"} and value <= invoice["balance"],
                "Payment exceeds invoice due or has an invalid date/type.",
                "পরিমাণ চালানের বাকির চেয়ে বেশি অথবা তারিখ বা ধরন সঠিক নয়।")
    elif kind == "collection":
        billed = connection.execute("SELECT COALESCE(sum(balance),0) AS total FROM invoice_due WHERE customer_id=%s",
                                    (customer,)).fetchone()["total"]
        require(value <= due_balance(connection, customer) - billed,
                "Choose an invoice or enter an amount within the opening due.",
                "একটি চালান দিন অথবা প্রারম্ভিক বাকির মধ্যে টাকার পরিমাণ দিন।")
    advance = ZERO
    if kind in {"apply_advance", "refund"}:
        advance = connection.execute(
            """SELECT COALESCE(sum(credit-debit),0) AS balance FROM journal_line
               WHERE account_code='2100' AND customer_id=%s""", (customer,),
        ).fetchone()["balance"]
        require(value <= advance and (kind != "apply_advance" or invoice_id),
                "The payment exceeds advance balance or needs an invoice.",
                "পরিমাণ অগ্রিম ব্যালেন্সের চেয়ে বেশি অথবা একটি চালান প্রয়োজন।")
    key = connection.execute(
        """INSERT INTO payment (customer_id,invoice_id,shift_id,business_date,kind,method,amount,reference)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (customer, invoice_id, shift_id, day, kind, method, value, reference),
    ).fetchone()["id"]
    if kind == "apply_advance":
        lines = [entry("2100", value, customer), entry("1100", -value, customer)]
    elif kind == "refund":
        lines = [entry("2100", value, customer), entry(CASH_ACCOUNTS[method], -value)]
    else:
        lines = [entry(CASH_ACCOUNTS[method], value),
                 entry("2100" if kind == "advance" else "1100", -value, customer)]
    journal(connection, session, day, "payment", key, reference or kind, lines)
    audit(connection, session, kind, "payment", key)
    return key


def next_month(day, months):
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


class Finance:
    def __init__(self, db, session):
        self.db, self.session = db, session

    def payment(self, customer, day, kind, method, amount_value, invoice, shift, reference):
        with self.db.transaction(self.session, "money") as connection:
            posting_day(connection, day)
            buyer = ref(connection, "customer", customer, lock=True)
            return payment(connection, self.session, buyer["id"], day, kind, method, amount_value,
                           invoice, shift, reference)

    def cash(self, kind, day, amount_value, method, expense=None, supplier=None, target=None, reference=""):
        value = amount(amount_value)
        require(value > 0 and method in CASH_ACCOUNTS and reference.strip(),
                "Enter a positive amount, payment method and reference.",
                "শূন্যের বেশি পরিমাণ, পেমেন্ট পদ্ধতি ও রেফারেন্স দিন।")
        with self.db.transaction(self.session, "money") as connection:
            posting_day(connection, day)
            cash = CASH_ACCOUNTS[method]
            if kind == "expense":
                debit = entry(EXPENSE_ACCOUNTS[expense], value)
            elif kind == "supplier":
                seller = ref(connection, "supplier", supplier, lock=True)
                payable = connection.execute(
                    "SELECT COALESCE(sum(credit-debit),0) AS total FROM journal_line WHERE supplier_id=%s",
                    (seller["id"],),
                ).fetchone()["total"]
                require(value <= payable, "Payment exceeds the supplier payable.",
                        "পেমেন্ট সরবরাহকারীর পাওনার চেয়ে বেশি।")
                debit = entry("2000", value, supplier=seller["id"])
            else:
                require(kind == "transfer" and target in CASH_ACCOUNTS and target != method,
                        "Select a different destination payment account.", "ভিন্ন গন্তব্য পেমেন্ট অ্যাকাউন্ট দিন।")
                debit = entry(CASH_ACCOUNTS[target], value)
            identifier = connection.execute(
                "INSERT INTO cash_operation (business_date,kind,amount,reference) VALUES (%s,%s,%s,%s) RETURNING id",
                (day, kind, value, reference),
            ).fetchone()["id"]
            journal(connection, self.session, day, kind, identifier, reference, [debit, entry(cash, -value)])
            audit(connection, self.session, kind, "cash", identifier)
            return identifier

    def loan(self, customer, day, principal, fee, count, first_due, method):
        principal, fee = amount(principal), amount(fee)
        require(principal > 0 and fee >= 0 and 1 <= count <= 120 and first_due >= day and method in CASH_ACCOUNTS,
                "Check the loan amount, due date, installments and funding account.",
                "ঋণের পরিমাণ, কিস্তি, তারিখ ও পেমেন্ট অ্যাকাউন্ট যাচাই করুন।")
        with self.db.transaction(self.session, "finance") as connection:
            posting_day(connection, day)
            buyer = ref(connection, "customer", customer, lock=True)
            identifier = connection.execute(
                "INSERT INTO loan (customer_id,issued_on,principal,agreed_fee) VALUES (%s,%s,%s,%s) RETURNING id",
                (buyer["id"], day, principal, fee),
            ).fetchone()["id"]
            prior_principal, prior_fee = ZERO, ZERO
            for index in range(1, count + 1):
                new_principal, new_fee = amount(principal * index / count), amount(fee * index / count)
                connection.execute(
                    "INSERT INTO loan_installment (loan_id,number,due_on,principal,fee) VALUES (%s,%s,%s,%s,%s)",
                    (identifier, index, next_month(first_due, index - 1), new_principal - prior_principal,
                     new_fee - prior_fee),
                )
                prior_principal, prior_fee = new_principal, new_fee
            journal(connection, self.session, day, "loan", identifier, "Loan disbursement",
                    [entry("1110", principal, buyer["id"]), entry(CASH_ACCOUNTS[method], -principal)])
            audit(connection, self.session, "issue", "loan", identifier, installments=count)
            return identifier

    def repay(self, identifier, day, value, method):
        value = amount(value)
        require(value > 0 and method in CASH_ACCOUNTS, "Enter a payment amount and account.",
                "পেমেন্টের পরিমাণ ও অ্যাকাউন্ট দিন।")
        with self.db.transaction(self.session, "finance") as connection:
            posting_day(connection, day)
            loan = find(connection, "SELECT * FROM loan WHERE id=%s FOR UPDATE", (identifier,),
                        "Loan not found.", "ঋণ পাওয়া যায়নি।")
            require(day >= loan["issued_on"], "Repayment date precedes disbursement.",
                    "কিস্তির তারিখ ঋণ বিতরণের আগের হতে পারে না।")
            pending, principal, fees = value, ZERO, ZERO
            for row in connection.execute("SELECT * FROM loan_installment WHERE loan_id=%s ORDER BY number",
                                          (identifier,)).fetchall():
                fee = min(pending, row["fee"] - row["fee_paid"])
                applied = min(pending - fee, row["principal"] - row["principal_paid"])
                if fee + applied > 0:
                    connection.execute(
                        """UPDATE loan_installment SET fee_paid=fee_paid+%s,principal_paid=principal_paid+%s
                           WHERE loan_id=%s AND number=%s""", (fee, applied, identifier, row["number"]),
                    )
                fees += fee
                principal += applied
                pending -= fee + applied
                if not pending:
                    break
            require(not pending, "Repayment exceeds the remaining loan.",
                    "কিস্তির পরিমাণ ঋণের বাকি টাকার চেয়ে বেশি।")
            key = connection.execute(
                "INSERT INTO loan_payment (loan_id,business_date,principal,fee) VALUES (%s,%s,%s,%s) RETURNING id",
                (identifier, day, principal, fees),
            ).fetchone()["id"]
            journal(connection, self.session, day, "loan_payment", key, "Installment repayment",
                    [entry("1110", -principal, loan["customer_id"]), entry("4100", -fees),
                     entry(CASH_ACCOUNTS[method], value)])
            audit(connection, self.session, "repay", "loan", identifier)
            return key

    def general_entry(self, day, debit, credit, value, memo):
        value = amount(value)
        allowed = set(CASH_ACCOUNTS.values()) | set(EXPENSE_ACCOUNTS.values()) | {"3000"}
        require(debit in allowed and credit in allowed and debit != credit and value > 0 and memo.strip(),
                "Select different general accounts and enter a positive amount and memo.",
                "ভিন্ন জেনারেল অ্যাকাউন্ট, শূন্যের বেশি পরিমাণ ও বিবরণ দিন।")
        with self.db.transaction(self.session, "finance") as connection:
            posting_day(connection, day)
            key = str(uuid4())
            identifier = journal(connection, self.session, day, "manual", key, memo,
                                 [entry(debit, value), entry(credit, -value)])
            audit(connection, self.session, "post", "journal", identifier)
            return identifier

    def close_day(self, day):
        with self.db.transaction(self.session, "close") as connection:
            posting_day(connection, day)
            pending = connection.execute(
                "SELECT 1 FROM sr_shift WHERE business_date<=%s AND closed_at IS NULL LIMIT 1", (day,)
            ).fetchone()
            require(not pending, "Close all SR shifts through this date first.",
                    "এই তারিখ পর্যন্ত সব এসআর শিফট আগে বন্ধ করুন।")
            connection.execute("INSERT INTO day_close (business_date,closed_by) VALUES (%s,%s)", (day, self.session.id))
            audit(connection, self.session, "close", "day", day.isoformat())

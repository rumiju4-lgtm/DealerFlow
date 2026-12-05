from dataclasses import dataclass


@dataclass(frozen=True)
class Field:
    key: str
    english: str
    bangla: str
    kind: str = "text"
    default: object = None


@dataclass(frozen=True)
class Action:
    english: str
    bangla: str
    permission: str
    target: str
    fields: tuple = ()
    lines: str | None = None


def f(key, english, bangla, kind="text", default=None):
    return Field(key, english, bangla, kind, default)


DATE = f("day","Business date","লেনদেনের তারিখ","date")
WAREHOUSE = f("location","Warehouse code","গুদামের কোড","lookup:warehouse")
SUPPLIER = f("supplier","Supplier code","সরবরাহকারীর কোড","lookup:supplier")
CUSTOMER = f("customer","Customer code","গ্রাহকের কোড","lookup:customer")
SKU = f("sku","Product SKU","পণ্যের এসকেইউ","lookup:product")
EMPLOYEE = f("employee","Employee code","কর্মীর কোড","lookup:employee")
SHIFT = f("shift","SR shift ID","এসআর শিফট আইডি","int?")
REFERENCE = f("reference","Reference","রেফারেন্স")
MEMO = f("note","Note / reason","মন্তব্য / কারণ","multi")
VALUE = f("value","Amount","টাকার পরিমাণ","money")
METHOD = f("method","Payment method","পেমেন্ট পদ্ধতি","choice:cash,bank,mobile","cash")
CODE = f("code","Code","কোড")
NAME = f("name","Name","নাম")
PHONE = f("phone","Phone","ফোন")
BOX = f("box","Box ID or scanned QR","বক্স আইডি অথবা স্ক্যান করা QR")
PAPER = f("paper","Paper size","কাগজের মাপ","choice:a4,80,58","a4")
INVOICE = f("invoice","Invoice ID","চালান আইডি","int")


LINE_FIELDS = {
    "receive": (
        SKU, f("batch","Supplier batch","সরবরাহকারীর ব্যাচ"),
        f("expiry","Expiry (YYYY-MM-DD)","মেয়াদ (YYYY-MM-DD)","date?"),
        f("cartons","Intact cartons","অক্ষত কার্টন","int",0), f("loose","Loose pieces","খোলা পিস","int",0),
        f("unit_purchase","Purchase cost per piece","প্রতি পিসের ক্রয়মূল্য","money",0),
        f("unit_direct","Direct landing cost per piece","প্রতি পিসের সরাসরি আনয়ন খরচ","money",0),
        f("input_tax","Recoverable input VAT for the line","এই লাইনের সমন্বয়যোগ্য ইনপুট ভ্যাট","money",0),
    ),
    "sale": (SKU, f("quantity","Quantity","পরিমাণ","int"),
             f("unit","Unit","একক","choice:piece,inner,carton","piece"), BOX),
}


ACTIONS = {
    "setup": (
        Action("Dealership profile","ডিলারশিপের প্রোফাইল","admin","company",(NAME,
            f("address","Address","ঠিকানা"),f("contact","Contact","যোগাযোগ"),
            f("tax_reference","Tax registration reference","কর নিবন্ধনের রেফারেন্স"))),
        Action("Product","পণ্য","catalog","product",(f("sku","Product SKU","পণ্যের এসকেইউ"),NAME,
            f("category","Category","ক্যাটাগরি"),f("piece_unit","Base unit name","বেস এককের নাম",default="pcs"),
            f("carton_qty","Pieces per carton","কার্টনে পিস","int",24),
            f("inner_qty","Pieces per inner pack","ইনার প্যাকে পিস","int?"),
            f("batch_tracking","Track batches","ব্যাচ ট্র্যাক করুন","check",True),
            f("expiry_tracking","Track expiry","মেয়াদ ট্র্যাক করুন","check",True))),
        Action("Supplier","সরবরাহকারী","catalog","supplier",(CODE,NAME,PHONE)),
        Action("Customer","গ্রাহক","catalog","customer",(CODE,NAME,PHONE,
            f("tier","Pricing tier","দামের স্তর","choice:retail,wholesale,sr","retail"),
            f("credit_limit","Credit limit","বাকির সীমা","money",0))),
        Action("Location","লোকেশন","catalog","location",(CODE,NAME,
            f("kind","Location type","লোকেশনের ধরন","choice:warehouse,quarantine,sr","warehouse"),
            f("link","Linked warehouse or employee code","সংশ্লিষ্ট গুদাম বা কর্মীর কোড"))),
        Action("User permissions","ইউজারের অনুমতি","admin","user",(
            f("username","Username","ইউজারনেম"),
            f("password","Password (blank to keep existing)","পাসওয়ার্ড (আগেরটি রাখতে খালি রাখুন)","secret"),
            f("grants","Permissions","অনুমতি","grants"),f("active","Active","সক্রিয়","check",True))),
    ),
    "stock": (
        Action("Receive goods (GRN)","মাল গ্রহণ (GRN)","receiving","receive",
               (SUPPLIER,WAREHOUSE,REFERENCE,DATE),"receive"),
        Action("Print GRN QR labels","GRN-এর QR লেবেল ছাপুন","receiving","labels",
               (f("identifier","GRN ID","GRN আইডি","int"),PAPER)),
        Action("Box movement","বক্স স্থানান্তর","stock","move",(
            f("action","Movement type","স্থানান্তরের ধরন","choice:issue,return_sr,transfer,quarantine","issue"),
            DATE, SHIFT, f("target","Destination warehouse (for transfer)","গন্তব্য গুদাম (স্থানান্তরের জন্য)","lookup:warehouse"),
            f("boxes","One box ID or QR per line","প্রতি লাইনে একটি বক্স আইডি বা QR","multi"))),
        Action("Supplier claim / stock write-off","সরবরাহকারীর দাবি / স্টক ঘাটতি","adjust","claim",(
            BOX,DATE,f("kind","Claim type","দাবির ধরন","choice:return,adjustment,writeoff","return"),
            f("qty","Pieces","পিস","int"),f("credit","Supplier credit","সরবরাহকারীর ক্রেডিট","money",0),REFERENCE)),
        Action("Open SR shift","এসআর শিফট খুলুন","stock","open_shift",(EMPLOYEE,WAREHOUSE,DATE)),
        Action("Close SR shift","এসআর শিফট বন্ধ করুন","close","close_shift",(
            f("shift","SR shift ID","এসআর শিফট আইডি","int"),
            f("counted","Counted cash","গণনা করা ক্যাশ","money"),MEMO)),
    ),
    "sales": (
        Action("Record order","অর্ডার নিন","sell","order",(CUSTOMER,EMPLOYEE,DATE),"sale"),
        Action("Post invoice","চালান পোস্ট করুন","sell","invoice",(CUSTOMER,WAREHOUSE,DATE,
            f("due","Due date","পরিশোধের তারিখ","date"),SHIFT,
            f("order","Order ID (for later delivery)","অর্ডার আইডি (পরে ডেলিভারির জন্য)","int?"),
            f("override","Approve over credit limit","বাকির সীমা অতিক্রম অনুমোদন","check",False),
            METHOD,f("payment","Immediate collection","সঙ্গে সঙ্গে আদায়","money",0)),"sale"),
        Action("Print invoice","চালান ছাপুন","sell","print_invoice",(INVOICE,PAPER)),
        Action("Cancel unpaid invoice","অপরিশোধিত চালান বাতিল","cancel","cancel",(INVOICE,DATE,MEMO)),
        Action("Customer return","গ্রাহকের ফেরত","stock","return_goods",(
            f("identifier","Invoice line ID","চালানের লাইন আইডি","int"),WAREHOUSE,DATE,
            f("quantity","Total returned pieces","মোট ফেরত পিস","int"),
            f("paid_qty","Returned paid pieces","ফেরত দেওয়া মূল্য-পরিশোধিত পিস","int"),
            f("reason","Return reason","ফেরতের কারণ","choice:customer_return,damage,expired","customer_return"))),
    ),
    "finance": (
        Action("Customer payment","গ্রাহকের পেমেন্ট","money","payment",(CUSTOMER,DATE,
            f("kind","Payment type","পেমেন্টের ধরন","choice:collection,advance,apply_advance,refund","collection"),
            METHOD,VALUE,f("invoice","Invoice ID (when applicable)","চালান আইডি (প্রযোজ্য হলে)","int?"),SHIFT,REFERENCE)),
        Action("Cash / bank / mobile operation","ক্যাশ / ব্যাংক / মোবাইল লেনদেন","money","cash",(
            f("kind","Operation","লেনদেনের ধরন","choice:expense,supplier,transfer","expense"),DATE,VALUE,METHOD,
            f("expense","Expense category","খরচের ক্যাটাগরি","choice:salary,transport,warehouse,other","other"),
            SUPPLIER,f("target","Destination account (for transfer)","গন্তব্য অ্যাকাউন্ট (স্থানান্তরের জন্য)",
                       "choice:cash,bank,mobile","bank"),REFERENCE)),
        Action("Issue installment loan","কিস্তির ঋণ দিন","finance","loan",(CUSTOMER,DATE,
            f("principal","Loan principal","ঋণের আসল","money"),
            f("fee","Agreed total fee","সম্মত মোট চার্জ","money",0),
            f("count","Monthly installments","মাসিক কিস্তির সংখ্যা","int",3),
            f("first_due","First installment date","প্রথম কিস্তির তারিখ","date"),METHOD)),
        Action("Loan repayment","ঋণের কিস্তি আদায়","finance","repay",(
            f("identifier","Loan ID","ঋণ আইডি","int"),DATE,VALUE,METHOD)),
        Action("General journal","জেনারেল জার্নাল","finance","general",(
            DATE, f("debit","Debit account code","ডেবিট হিসাব কোড"),
            f("credit","Credit account code","ক্রেডিট হিসাব কোড"),VALUE,MEMO)),
        Action("Import opening workbook","প্রারম্ভিক ওয়ার্কবুক ইমপোর্ট","finance","opening",(DATE,REFERENCE)),
        Action("Opening workbook template","প্রারম্ভিক ওয়ার্কবুক টেমপ্লেট","finance","opening_template"),
        Action("Close business day","দিনের হিসাব বন্ধ করুন","close","close_day",(DATE,)),
    ),
    "pricing": (
        Action("Propose prices","দাম প্রস্তাব","price","price",(SKU,
            f("purchase","Purchase cost per piece","প্রতি পিসের ক্রয়মূল্য","money"),
            f("overhead","Extra pricing overhead per piece","প্রতি পিসের অতিরিক্ত মূল্য নির্ধারণ খরচ","money",0),
            f("tax","Sales VAT / tax %","বিক্রির ভ্যাট / কর %","money",0),
            f("margin","Retail margin %","খুচরা মার্জিন %","money",20),
            f("wholesale_margin","Wholesale margin %","পাইকারি মার্জিন %","money",12),
            f("sr_margin","SR margin %","এসআর মার্জিন %","money",15),
            f("expense_from","Allocate expenses from (YYYY-MM-DD)","খরচ বরাদ্দের শুরুর তারিখ","date?"),
            f("expense_to","Allocate expenses through (YYYY-MM-DD)","খরচ বরাদ্দের শেষ তারিখ","date?"),
            f("allocation_units","Expected allocation units","বরাদ্দের প্রত্যাশিত মোট পিস","int",0))),
        Action("Propose offer","অফার প্রস্তাব","price","offer",(SKU,CUSTOMER,
            f("start","Start date","শুরুর তারিখ","date"),f("end","End date","শেষ তারিখ","date"),
            f("discount","Discount %","ছাড় %","money",0),f("buy","Buy pieces","কেনার পিস","int",0),
            f("free","Free pieces","ফ্রি পিস","int",0))),
        Action("Approve price or offer","দাম বা অফার অনুমোদন","approve_price","approve",(
            f("kind","Proposal type","প্রস্তাবের ধরন","choice:price_version,offer","price_version"),
            f("identifier","Proposal ID","প্রস্তাব আইডি","int"))),
    ),
    "people": (
        Action("Employee profile","কর্মীর প্রোফাইল","people","employee",(NAME,
            f("department","Department","বিভাগ"),f("designation","Designation","পদবি"),
            f("joined","Joining date","যোগদানের তারিখ","date"),f("salary","Salary","বেতন","money"),PHONE,
            f("emergency","Emergency contact","জরুরি যোগাযোগ"),f("blood_group","Blood group","রক্তের গ্রুপ"))),
        Action("Employee performance review","কর্মদক্ষতার মূল্যায়ন","people","review",(EMPLOYEE,
            f("period","Review month (any day in month)","মূল্যায়নের মাস (যেকোনো দিন)","date"),
            f("target","Sales target","বিক্রির লক্ষ্য","money"),f("actual","Sales actual","প্রকৃত বিক্রি","money"),
            f("collection","Collection %","আদায় %","money"),f("accuracy","Order accuracy %","অর্ডারের নির্ভুলতা %","money"),
            f("attendance","Attendance %","উপস্থিতি %","money"),f("supervisor","Supervisor rating %","সুপারভাইজারের মূল্যায়ন %","money"),
            f("damage","Damage rate %","ড্যামেজের হার %","money"))),
        Action("Employee ID card","কর্মীর আইডি কার্ড","people","card",(EMPLOYEE,)),
    ),
    "system": (
        Action("Back up now","এখন ব্যাকআপ নিন","backup","backup"),
        Action("Automatic backup preferences","স্বয়ংক্রিয় ব্যাকআপের পছন্দ","backup","backup_settings"),
        Action("Restore into an empty database","খালি ডেটাবেসে রিস্টোর","admin","restore",(
            f("destination","Empty database name","খালি ডেটাবেসের নাম"),)),
        Action("Load demo data","ডেমো ডেটা লোড করুন","admin","demo"),
    ),
}


PAGES = {
    "home": ("Management Dashboard","ম্যানেজমেন্ট ড্যাশবোর্ড", ("overview",)),
    "stock": ("Inventory & SR","স্টক ও এসআর", ("stock","boxes","receipts","shifts","movement")),
    "sales": ("Sales & orders","বিক্রি ও অর্ডার", ("invoices","invoice_lines","orders")),
    "finance": ("Finance","হিসাব", ("customers","suppliers","aging","loans","trial","balance_sheet","cashbook","ledger","expenses","profit","rewards")),
    "pricing": ("Prices & offers","দাম ও অফার", ("prices","offers")),
    "people": ("Team","কর্মী", ("employee","performance")),
    "setup": ("Master data","মাস্টার ডেটা", ("product","supplier","customer","location","app_user")),
    "system": ("Backup & audit","ব্যাকআপ ও অডিট", ("backups","audit")),
}

REPORT_LABELS = {
    "overview": ("Daily overview","দৈনিক সারসংক্ষেপ"), "profit": ("Profit and loss","লাভ-ক্ষতি"),
    "rewards": ("Customer rewards ranking","গ্রাহক পুরস্কার র‍্যাঙ্কিং"), "stock": ("Stock by batch","ব্যাচভিত্তিক স্টক"),
    "boxes": ("Box register","বক্স রেজিস্টার"), "receipts": ("Goods receipts","মাল গ্রহণ"),
    "shifts": ("SR reconciliation","এসআর স্টক ও ক্যাশ মিল"), "movement": ("Movement history","স্টক চলাচলের ইতিহাস"),
    "invoices": ("Invoices","চালান"), "invoice_lines": ("Invoice lines","চালানের লাইন"), "orders": ("Orders","অর্ডার"),
    "customers": ("Customer balances","গ্রাহকের হিসাব"), "suppliers": ("Supplier balances","সরবরাহকারীর হিসাব"),
    "aging": ("Invoice aging","চালানের বাকি"), "loans": ("Loan schedules","ঋণের কিস্তি"),
    "trial": ("Trial balance","রেওয়ামিল"), "ledger": ("General ledger","জেনারেল লেজার"),
    "balance_sheet": ("Balance sheet","স্থিতিপত্র"), "cashbook": ("Cash and wallet book","ক্যাশ ও ওয়ালেট বই"),
    "expenses": ("Income and expense detail","আয় ও খরচের বিবরণ"), "prices": ("Calculated price list","হিসাব করা মূল্যতালিকা"),
    "offers": ("Offer proposals","অফারের প্রস্তাব"), "employee": ("Employees","কর্মী"),
    "performance": ("Performance and recommendations","কর্মদক্ষতা ও সুপারিশ"), "product": ("Products","পণ্য"),
    "supplier": ("Suppliers","সরবরাহকারী"), "customer": ("Customers","গ্রাহক"), "location": ("Locations","লোকেশন"),
    "app_user": ("Users","ইউজার"), "backups": ("Backup history","ব্যাকআপের ইতিহাস"), "audit": ("Audit trail","অডিট ইতিহাস"),
}

from datetime import date, datetime
from decimal import Decimal


COLUMNS = {
    "id":"আইডি","box_id":"বক্স আইডি","business_date":"লেনদেনের তারিখ","due_date":"পরিশোধের তারিখ",
    "name":"নাম","product":"পণ্য","sku":"এসকেইউ","location":"লোকেশন","kind":"ধরন","batch":"ব্যাচ",
    "expiry":"মেয়াদ","stock_value":"স্টকের মূল্য","intact_cartons":"অক্ষত কার্টন","loose":"খোলা পিস",
    "pieces":"মোট পিস","capacity":"ধারণক্ষমতা","remaining":"অবশিষ্ট","opened":"খোলা হয়েছে",
    "label_price":"লেবেলের দাম","code":"কোড","supplier":"সরবরাহকারী","supplier_ref":"সরবরাহকারীর রেফারেন্স",
    "warehouse":"গুদাম","customer":"গ্রাহক","employee":"কর্মী","subtotal":"কর ছাড়া মোট",
    "tax":"কর","total":"মোট","balance":"অবশিষ্ট টাকা","cancelled_at":"বাতিলের সময়","opening":"প্রারম্ভিক",
    "invoice_id":"চালান আইডি","quantity":"পরিমাণ","free_qty":"ফ্রি পিস","unit_price":"একক মূল্য",
    "issued":"ইস্যু পিস","sold":"বিক্রীত পিস","returned":"ফেরত পিস","expected_cash":"প্রত্যাশিত ক্যাশ",
    "counted_cash":"গণনা করা ক্যাশ","cash_variance":"ক্যাশ পার্থক্য","bank":"ব্যাংক","mobile":"মোবাইল ওয়ালেট",
    "closed_at":"বন্ধের সময়","note":"মন্তব্য","phone":"ফোন","tier":"দামের স্তর","credit_limit":"বাকির সীমা",
    "category":"ক্যাটাগরি","piece_unit":"বেস একক","carton_qty":"কার্টনে পিস","inner_qty":"ভেতরের প্যাকে পিস",
    "batch_tracking":"ব্যাচ ট্র্যাকিং","expiry_tracking":"মেয়াদ ট্র্যাকিং","employee_id":"কর্মীর আইডি",
    "warehouse_id":"গুদামের আইডি","designation":"পদবি","department":"বিভাগ","joined":"যোগদানের তারিখ",
    "salary":"বেতন","blood_group":"রক্তের গ্রুপ","username":"ইউজারনেম","administrator":"অ্যাডমিন",
    "active":"সক্রিয়","purchase_cost":"ক্রয় খরচ","overhead":"বরাদ্দকৃত খরচ","full_cost":"সমন্বিত খরচ",
    "tax_pct":"কর %","margin_pct":"মার্জিন %","retail":"খুচরা","wholesale":"পাইকারি","sr":"এসআর",
    "new_price":"করসহ নতুন দাম","approved_at":"অনুমোদনের সময়","start_on":"শুরুর তারিখ",
    "end_on":"শেষ তারিখ","discount_pct":"ছাড় %","buy_qty":"কিনতে হবে","days_overdue":"বকেয়া দিনের সংখ্যা",
    "trade_due":"বিক্রির বাকি","advance":"অগ্রিম","loan_principal":"ঋণের আসল","overdue":"মেয়াদোত্তীর্ণ বাকি",
    "oldest_due":"পুরোনো বকেয়ার তারিখ","supplier_due":"সরবরাহকারীর পাওনা","aging":"বাকির বয়স",
    "issued_on":"ঋণ বিতরণের তারিখ","number":"কিস্তি নম্বর","due_on":"কিস্তির তারিখ","principal":"আসল",
    "fee":"চার্জ","principal_paid":"আসল পরিশোধ","fee_paid":"চার্জ পরিশোধ","amount":"পরিমাণ",
    "volume":"বিক্রীত পিস","net_sales":"নিট বিক্রি","contribution":"মার্জিন অবদান",
    "volume_rank":"ক্রয় অনুযায়ী স্থান","margin_rank":"মার্জিন অনুযায়ী স্থান","period":"সময়কাল",
    "salary_snapshot":"মূল্যায়নের বেতন","sales_target":"বিক্রির লক্ষ্য","sales_actual":"প্রকৃত বিক্রি",
    "collection_pct":"আদায় %","accuracy_pct":"নির্ভুলতা %","attendance_pct":"উপস্থিতি %","supervisor_pct":"সুপারভাইজার %","damage_pct":"ড্যামেজ %",
    "score":"স্কোর","bonus_eligible":"বোনাস যোগ্যতা","bonus":"প্রস্তাবিত বোনাস","increment":"প্রস্তাবিত ইনক্রিমেন্ট",
    "code_account":"হিসাব কোড","account_code":"হিসাব কোড","debit":"ডেবিট","credit":"ক্রেডিট","memo":"বিবরণ",
    "source":"উৎস","source_id":"উৎস আইডি","destination":"গন্তব্য","reason":"কারণ","ref":"রেফারেন্স",
    "gross_sales":"মোট বিক্রি","returns":"বিক্রির ফেরত","cogs":"বিক্রীত পণ্যের খরচ","write_off":"ড্যামেজ ও ঘাটতি",
    "opex":"পরিচালন খরচ","other_income":"অন্যান্য আয়","net_profit":"নিট লাভ বা ক্ষতি","invoices":"চালান",
    "sales_total":"করসহ বিক্রি","warehouse_pieces":"গুদামে মোট পিস","open_shifts":"খোলা এসআর শিফট",
    "near_expiry":"৩০ দিনের মধ্যে মেয়াদ","shift_id":"শিফট আইডি","scheduled_for":"নির্ধারিত তারিখ",
    "started_at":"শুরুর সময়","status":"অবস্থা","path":"ফাইলের লোকেশন","detail":"বিস্তারিত","happened_at":"সময়",
    "operation":"কার্যক্রম","entity":"রেকর্ডের ধরন","reference":"রেফারেন্স","emergency":"জরুরি যোগাযোগ",
    "collection":"আদায়","gross_profit":"স্থূল লাভ","margin":"নিট মার্জিন","available_funds":"মোট জমা টাকা",
    "cash":"ক্যাশ","net_tax":"নিট ভ্যাট ব্যালেন্স","advances_received":"প্রাপ্ত অগ্রিম","orders":"অর্ডার","grns":"মাল গ্রহণ",
    "purchases":"প্রাপ্ত মালের মূল্য","return_lines":"বিক্রির ফেরত লাইন","supplier_claims":"সরবরাহকারীর দাবি",
    "shifts":"এসআর শিফট","sr_cash_variance":"মোট ক্যাশ পার্থক্য","sellable":"বিক্রয়যোগ্য পিস","sr_pieces":"এসআর-এর কাছে পিস",
    "quarantine_pieces":"কোয়ারেন্টিন পিস","near_expiry_pieces":"৩০ দিনের মধ্যে মেয়াদ শেষ হবে",
    "expired_pieces":"মেয়াদোত্তীর্ণ পিস","out_of_stock":"বিক্রয়যোগ্য স্টক নেই এমন SKU","open_orders":"খোলা অর্ডার",
    "pending_prices":"অনুমোদনের অপেক্ষায় দাম","pending_offers":"অনুমোদনের অপেক্ষায় অফার","overdue_installments":"বকেয়া কিস্তি",
    "day_closed":"আজকের হিসাব বন্ধ","last_backup":"শেষ সফল ব্যাকআপ","product_count":"পণ্য","employee_count":"কর্মী",
    "sr_count":"এসআর স্টক লোকেশন","warehouse_count":"গুদাম","customer_count":"গ্রাহক","supplier_count":"সরবরাহকারী",
    "closed_shifts":"বন্ধ শিফট","shift_close_ratio":"বন্ধ শিফট / মোট শিফট",
    "section":"বিভাগ","metric":"বিবরণ","value":"মান","unit":"একক",
}

VALUES = {
    "warehouse":"গুদাম","quarantine":"কোয়ারেন্টিন","sr":"এসআর","retail":"খুচরা","wholesale":"পাইকারি",
    "open":"খোলা","fulfilled":"সরবরাহ হয়েছে","cancelled":"বাতিল","current":"বকেয়া নয়","cash":"ক্যাশ",
    "bank":"ব্যাংক","mobile":"মোবাইল ওয়ালেট","advance":"অগ্রিম","apply_advance":"অগ্রিম সমন্বয়",
    "collection":"আদায়","refund":"টাকা ফেরত","damage":"ড্যামেজ","expired":"মেয়াদোত্তীর্ণ",
    "customer_return":"গ্রাহকের ফেরত","return":"সরবরাহকারীকে ফেরত","adjustment":"মূল্য সমন্বয়",
    "writeoff":"স্টক ঘাটতি","issue":"এসআরকে ইস্যু","return_sr":"এসআর ফেরত","transfer":"স্থানান্তর",
    "piece":"পিস","inner":"ইনার প্যাক","carton":"কার্টন","salary":"বেতন","transport":"পরিবহন",
    "other":"অন্যান্য","expense":"খরচ","supplier":"সরবরাহকারীকে পেমেন্ট","running":"চলছে","success":"সফল",
    "failed":"ব্যর্থ","receipt":"মাল গ্রহণ","opening":"প্রারম্ভিক","sale":"বিক্রি","void":"বাতিল",
    "asset":"সম্পদ","liability":"দায়","equity":"মূলধন","revenue":"আয়",
}


class Language:
    def __init__(self, code):
        self.code = code

    def __call__(self, english, bangla):
        return bangla if self.code == "bn" else english

    def column(self, key):
        return self(key.replace("_", " ").title(), COLUMNS.get(key, key.replace("_", " ").title()))

    def value(self, value, key=None):
        if value is None:
            return ""
        if isinstance(value, bool):
            return self("Yes","হ্যাঁ") if value else self("No","না")
        if isinstance(value, datetime):
            return value.astimezone().strftime("%Y-%m-%d %H:%M")
        if isinstance(value, date):
            return value.isoformat()
        if isinstance(value, Decimal):
            return f"{value:,.4f}".rstrip("0").rstrip(".")
        if self.code == "bn" and key in {"kind","tier","status","reason","operation","source","aging"}:
            return VALUES.get(str(value), str(value))
        return str(value)

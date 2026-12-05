You are a Principal Software Architect, Senior Python + PostgreSQL Engineer, and Enterprise UI/UX & Reporting Designer.
Build a production-grade, modular desktop software system named **Universal Dealership Management System (UDMS) — Phase 1: FMCG Module** using **Python** and **PostgreSQL**, designed from day one to integrate seamlessly with a future **Mobile Sales Representative (SR) QR-Scanning App** via a clean service/API layer.

### 1. Core Architectural & Engineering Principles
- **Tech Stack:** Python 3.11+, PostgreSQL 15+, `psycopg` (v3) or `SQLAlchemy` with connection pooling, `Pydantic` for data validation, `PySide6` for modern desktop UI, `qrcode` + `Pillow` + `reportlab` (or WeasyPrint/HTML-to-PDF) for QR box labels, invoices, reports, and employee ID cards, and `openpyxl` for Excel export.
- **Future-Ready for SR Mobile App:** Separate business logic and database operations into clean `services/` and `repositories/` layers (decoupled from PySide6 UI) so a future FastAPI/REST backend can talk directly to the same PostgreSQL database without rewriting core business rules.
- **Data Integrity & Performance:** Use normalized PostgreSQL tables, ACID transactions, foreign keys, composite indexes, `NUMERIC(14,4)` for money/quantities, audit logs, and automated/manual `pg_dump` backup/restore support.
- **Packaging & Conversion Math:** Support hierarchical FMCG units per product (e.g., `1 Master Box / Carton = N Pieces`, plus optional inner pack) so stock and sales can be tracked accurately in both **Boxes** and **Loose/Single Pieces** (base unit).

### 2. First-Run Database Setup Wizard, Auto-Detection & Daily Backup
- **First-Launch DB Connection Setup:** When the software starts for the first time (or when DB config is missing/unreachable), open a guided **Database Connection Setup Screen** inside the software.
- **Auto-Suggest / Auto-Detect Connections:** Automatically scan/detect local or LAN PostgreSQL instances (e.g., `localhost` / `127.0.0.1`, standard port `5432`, common local service/LAN hosts, and suggest connection parameters), allow testing the connection with one click, and save configuration cleanly.
- **Daily Backup System:** Provide both **Scheduled Daily Automatic Backup** (configurable daily time + backup folder) and **One-Click Manual Backup & Restore** using `pg_dump` / `pg_restore` (with retention/cleanup options and backup status logs).

### 3. All-In Costing, Calculated New Price, QR Payload & Price List Report
- **Comprehensive Cost Allocation:** Factor all relevant costs into product landed/effective costing—purchase price, employee/SR salaries & allowances, vehicle/transport/fuel/maintenance costs, warehouse/utility/operational overhead, VAT, tax, and any other direct/indirect cost rules.
- **Calculated New Selling Price:** Automatically compute the **New Price** (and recommended wholesale/retail/SR price tiers + margin %) by combining base purchase cost with allocated costs, VAT/tax, and target margin.
- **QR Code Price Inclusion:** When generating QR codes for incoming boxes at warehouse GRN, embed the `box_uid`, product/SKU, batch, expiry, box capacity, AND the **Calculated New Price** (and unit/box pricing reference) inside the QR payload and label layout.
- **New Price List Report for Management ("Sir"):** Generate a clean, executive-ready **Calculated New Price List Report** (PDF & Excel) showing Old/Purchase Cost, Allocated Costs, VAT/Tax, **New Price**, and Margin so management ("Sir") can review and approve/use it directly for sales operations.

### 4. QR Code & Box-to-Piece Split Workflow
- **Warehouse Inbound (GRN & QR Tagging):** Generate unique QR codes per intact box upon receiving stock, with printable batch QR labels.
- **SR Delivery / Sales & Partial Box Breaking:**
  - **Full Box Sale:** Deducts 1 full intact box (`box_capacity` base units) and records the sale against SR/customer/invoice.
  - **Partial / Single-Piece Sale from a Box:** When an SR sells individual pieces (e.g., 5 pieces out of a 24-piece box), record exact piece quantity sold, track that box as **Opened / Loose Stock** with remaining piece balance (`remaining_qty`), and prevent accidental double-counting as an intact box.
  - Maintain full `box_uid` auditability and transaction history.

### 5. Customer Due (Baki), Loan, Advance & Top-Customer Prize/Reward Analytics
- **Customer / Shop / Corporate Account Controls:** Support retail shops, wholesale dealers, and corporate buyers with dedicated tracking for:
  - **Baki (Credit / Due):** Credit sales, due balances, due dates, partial collections, and aging reports.
  - **Loan / Special Credit Facility:** Issue loans or extended credit terms to trusted shops/companies, track principal, installment/repayment schedule, interest/charges (if any), and outstanding loan balance.
  - **Advance Payment:** Record advance deposits from shops/companies and auto-adjust or apply advance balances against future invoices/deliveries.
- **Top Benefiting Customer / Prize & Reward Report:** Provide a dedicated analytical report (filterable by **Monthly**, **Quarterly**, and **Half-Yearly**) ranking shops and companies by **Total Purchase Volume** and **Net Profit / Margin Contribution** generated for the dealership—helping management select top customers to reward with prizes/incentives.

### 6. Employee Management, Performance Tracking (Bonus & Increment) & ID Cards
- **Employee Registry & Auto Employee ID:** Create employee profiles with auto-generated unique **Employee IDs** (e.g., `UDMS-EMP-0001`), department, designation, joining date, salary, and contact details.
- **Performance Tracking for Bonus & Salary Increment:** Track measurable KPIs per employee (such as SR sales target vs. achievement, collection efficiency, order accuracy, low return/damage rate, attendance/punctuality, and supervisor ratings) over review periods to compute **Bonus Eligibility/Amount** and **Salary Increment Recommendations**.
- **Designation-Wise Printable Employee ID Card Generator:** Design a polished, modern, print-ready **Employee ID Card** (front/back layout with photo placeholder, Employee ID, Name, Designation, Department, Blood Group/Emergency info, QR/barcode, and designation-based accent/badge styling) exportable to high-DPI PNG/PDF for printing and distribution.

### 7. One-Click End-of-Day Profit & Loss, Modern Eye-Catching UI & Demo Data Seeder (50+ Per Stage)
- **One-Click Daily Profit & Loss (EOD P&L):** Provide a prominent **One-Click "Today's Profit & Loss" view/report** calculating Gross Sales, Cost of Goods Sold (including allocated costs/VAT/tax), Returns/Damages, Operating Expenses (staff, vehicle, misc.), and **Net Profit / Net Loss** for the selected day (with instant drill-down).
- **100% Modern, Eye-Catching UI & Reports:** Craft a clean, modern, high-contrast desktop UI using `PySide6` (card-based KPIs, refined color palette, smooth spacing, clear typography, searchable/sortable tables, status badges, and uncluttered navigation) along with equally attractive, executive-grade PDF/Excel reports and ID cards.
- **Demo Data Entry Option & Automatic Seeder Script (Minimum 50+ Records Per Stage):**
  - Include a built-in **"Load / Generate Demo Data" option** in the UI/CLI AND a dedicated **standalone automatic demo data seeding script** (e.g., `scripts/seed_demo_data.py` plus a service method callable from the app).
  - Ensure **every major stage/entity has at least 50 realistic FMCG records** (minimum 50+ products/SKUs, 50+ QR-tagged boxes/batches, 50+ suppliers/purchase/GRN records, 50+ shops/customers with Baki/Loan/Advance accounts, 50+ employees with performance/bonus/increment records, 50+ sales invoices/box-to-piece transactions, and 50+ expense/cost/ledger entries), plus idempotent re-run / reset-and-reseed support so testing never fails on duplicates.

### 8. Deliverables Expected Step-by-Step
1. **System & Database Blueprint:**
   - Clean project folder structure (including `scripts/seed_demo_data.py`).
   - Complete **PostgreSQL DDL schema** covering all requirements above.
   - **Key SQL Queries Pack:** Ready-to-use SQL queries for (a) All-in Cost & New Price calculation, (b) One-Click Daily Profit & Loss, (c) Customer Baki / Loan / Advance summary, (d) Monthly / Quarterly / Half-Yearly Top Profitable Customer ranking, (e) Employee Performance & Bonus/Increment scoring, and (f) Box-to-Piece stock tracking.
2. **Working Codebase:** Runnable Python modules starting with DB auto-detection/setup wizard, backup service, pricing/QR service, box-split inventory service, **50+ per-stage automatic demo data seeder script**, and modern `PySide6` screens.
3. **Setup & Run Instructions:** Step-by-step setup guide for PostgreSQL, `.env`, running the automatic 50+ per-stage demo data script, sample FMCG verification, and execution.

Start with **Deliverable 1 (Architecture, Folder Structure, Box-to-Piece QR Logic, PostgreSQL Schema, and Key SQL Queries)** clearly and thoroughly, then proceed systematically to the implementation code.

## DealerFlow — ক্লায়েন্টের উত্তর ও অনুমোদিত সম্প্রসারণ

তোমার বিশ্লেষণে যেই চারটা পয়েন্ট উঠে আসছে, ওই চারটা পয়েন্টকেও তুমি অবশ্যই ইনক্লুড করবা সফটওয়্যারের তৈরি সময়

SR-এর স্টক ও টাকা মেলানো। সকালে কত মাল দেওয়া হলো, দিনে কত বিক্রি ও আদায় হলো, আর শেষে কত মাল ও টাকা ফেরত এলো—এই হিসাব একসঙ্গে দেখা দরকার। সেই সঙ্গে কার্টন খুলে পিস বিক্রি, ক্ষতিগ্রস্ত বা মেয়াদোত্তীর্ণ পণ্য এবং স্টক ঘাটতির হিসাব ধরতে হবে।
QR-এ দাম আর চালানে দাম। প্রম্পটে QR-এ দাম রাখার কথা আছে। আমার প্রস্তাব, QR-এ লেবেল ছাপার সময়কার দাম থাকুক এবং চালান তৈরির সময় অনুমোদিত বর্তমান দাম প্রযোজ্য হোক। এতে পুরোনো কার্টনের লেবেল রেখেও নতুন দামে বিক্রি করা যাবে।
দাম নির্ধারণ ও দৈনিক লাভের হিসাব। মূল্য প্রস্তাবের সময় বেতন, ফুয়েল ও গুদাম খরচ বিবেচনা করা যায়। দৈনিক লাভ-ক্ষতিতে কোন খরচ পণ্যের খরচে গেছে আর কোনটি আলাদা ব্যয়, সেই নিয়ম আগে ঠিক করা দরকার। একই খরচ দুইবার ধরা পড়লে লাভ কম দেখাবে।
ইউনিভার্সাল ডিজাইন। ক্রয়, স্টক, বিক্রি ও আদায় হবে DealerFlow-এর মূল অংশ। ব্যাচ, মেয়াদ, কার্টন থেকে পিস এবং বক্স-QR থাকবে FMCG মডিউলে। এতে প্রথম ক্লায়েন্টের কাজ শেখার পর অন্য ধরনের ডিলারশিপ যোগ করা সহজ হবে।





1. **প্রথম ক্লায়েন্ট কে?** তিনি কী ধরনের FMCG পণ্য ডিস্ট্রিবিউট করেন? কয়টি গুদাম, কয়জন SR এবং দিনে আনুমানিক কতটি চালান হয়?

নিত্য প্রয়োজনীয় সকল ধরনের  প্রোডাক্ট গোডাউন আছে ধরা দুইটি এছাড়া আছে পাঁচজন দিনে মিনিমাম দুইশো চালান আসে
খাবার ও পানীয়: বিস্কুট, নুডলস, তেল, চাল/ডাল, চা-কফি, চকলেট, জুস, কোমল পানীয়।

পার্সোনাল কেয়ার: সাবান, শ্যাম্পু, টুথপেস্ট, ফেসওয়াশ, লোশন, ডিওডোরেন্ট।

হোম কেয়ার / গৃহস্থালি: ডিটারজেন্ট/ওয়াশিং পাউডার, ডিশওয়াশ, ফ্লোর ক্লিনার, টিস্যু পেপার।

2. SR মাঠে কীভাবে কাজ করেন? সঙ্গে মাল নিয়ে সরাসরি বিক্রি করেন, নাকি অর্ডার নিয়ে পরে ডেলিভারি হয়? প্রথম দিন থেকেই মাঠে মোবাইল এন্ট্রি বা QR স্ক্যান দরকার, নাকি অফিসে এন্ট্রি দিলেই চলবে?

মাল সঙ্গে নিয়ে সরাসরি বিক্রি করে কিছু এসআর আবার কেউ কেউ আছে অর্ডার নিয়ে এসে পরবর্তীতে ডেলিভারি দেয় প্রথম দিন থেকে আমরা মোবাইল অ্যাপটি আপাতত এখন করব না। অফিসে এন্ট্রি দিলেই চলবে

3. ফেরত ও স্টক কীভাবে সামলান? দোকান থেকে ফেরত, ড্যামেজ ও মেয়াদোত্তীর্ণ মাল আলাদা করে কোথায় যায়? দিন শেষে SR-এর অবিক্রীত মাল গুদামে ফেরে, নাকি তার কাছেই থাকে?

 দোকান থেকে ফেরত ড্যামেজ মেয়াদোত্তীর্ণ মাল প্রথমে গোডাউনে আসে, পরবর্তীতে সাপ্লায়ারকে দিয়ে দেওয়া হয়। আর এসআর দিন শেষে অবিক্রিত মালকে গোডাউনে জমা দেয়
আবার মাঝে মাঝে সাপ্লায়ার প্রাইস অ্যাডজাস্টমেন্ট করে দেয় ফেরত না নিয়ে

4. দাম ও অফারের নিয়ম কী? একই পণ্যে দোকানভেদে দাম, ডিসকাউন্ট বা ‘১০ কিনলে ১ ফ্রি’ আছে? সফটওয়্যারের প্রস্তাবিত দাম কে অনুমোদন করবেন?
CEO প্রাথমিকভাবে অনুমোদন দেওয়া হবে অফার এবং দামের অনুমোদন দেওয়ার জন্যে

5. বাকির সীমা ও অ্যাকাউন্টিং কতদূর যাবে? বাকি, আংশিক আদায় ও অগ্রিমের পাশাপাশি কিস্তির ঋণ, ব্যাংক/মোবাইল পেমেন্ট হিসাব বা পূর্ণ অ্যাকাউন্টিং প্রথম রিলিজেই দরকার কি?

হ্যাঁ অবশ্যই দরকার।

6. কে কোন পরিবর্তন অনুমোদন করবেন? চালান বাতিল, স্টক সংশোধন বা বাকি সীমা ছাড়িয়ে বিক্রির অনুমতি কার থাকবে? ক্যাশ বন্ধ করার পর সংশোধনের নিয়ম কী হবে?

প্রাথমিকভাবে তুমি admin কাছে সব ধরনের পারমিশন থাকবে। সে পরবর্তীতে ইউজার ক্রিয়েট করে সেটার পারমিশন গুলো দিবে কে কোনটা অনুমোদন দিবে


7. ক্লায়েন্টের অফিসে সেটআপ কেমন হবে? একটি কম্পিউটার, একই অফিসে কয়েকটি কম্পিউটার, নাকি আলাদা শাখা থেকে ব্যবহার হবে? চালান ও QR লেবেলের জন্য কী ধরনের প্রিন্টার আছে?

প্রাথমিকভাবে  তিনটা কম্পিউটার থাকবে। দুইটা, দুইটা গোডাউনে আর একটা অফিসের মধ্যে আর কিউআর কোড প্রিন্টের জন্য পজ প্রিন্টার থাকবে সাথে এডিসি পেপারও যেন প্রিন্ট করতে পারে সেই ব্যবস্থাও থাকতে হবে। প্রাথমিকভাবে এডিসি পেপার প্রিন্টের ব্যবস্থা রাখতে হবে। দুইটা অপশনে থাকতে হবে

8. চালুর দিন কী কী লাগবে? বর্তমান স্টক, গ্রাহকের বাকি ও সরবরাহকারীর পাওনা কি Excel থেকে আনতে হবে? বর্তমান চালান, স্টক রিপোর্ট বা দৈনিক ক্যাশ রিপোর্টের ফরম্যাট রাখতে হবে? Employee KPI/ID card, customer rewards ও loan—এর মধ্যে কোনটি ক্লায়েন্টের প্রথম দিনেই দরকার?

এখানে তুমি যতগুলো অপশন উল্লেখ করেছ, চালুর দিন কী কী লাগবে, সবগুলো অপশনের জন্যই তুমি এক্সেল হোক আর ওপেনিং হোক, সবগুলো তুমি ডেমো তৈরি করে রাখবা এবং সফটওয়্যার যখন রান করব অটোমেটিক যেন সেগুলো আপলোড হয়ে যায় ডাটাবেজে। সেই ব্যবস্থা করে রাখবা

## ইন্টারফেসের ভাষা ও থিম

- বাংলা ও ইংরেজি ভাষায় সফটওয়্যার ব্যবহার করা যাবে। চলমান অ্যাপ থেকে ভাষা বদলানো যাবে এবং নির্বাচিত ভাষা পরেরবার চালুর সময় বহাল থাকবে।
- ব্যবহারকারী Light, Dark বা System থিম বেছে নিতে পারবেন। পছন্দটি স্থানীয় কম্পিউটারে সংরক্ষিত থাকবে।
- প্রথম ক্লায়েন্টের প্রিন্টিংয়ের জন্য POS (৫৮/৮০ মিমি) ও A4 অপশন রাখা হবে। উত্তরপত্রের “এডিসি পেপার” আপাতত A4 হিসেবে ধরা হয়েছে।

## ম্যানেজমেন্ট ড্যাশবোর্ড ও কোম্পানি প্রোফাইল

- লগইনের পর ম্যানেজমেন্ট ইউজার প্রথম স্ক্রিনে কোম্পানি প্রোফাইল, লাভ-ক্ষতি, বিক্রি ও আদায়, স্টক ও গুদাম, বাকি-পাওনা, এসআর কার্যক্রম এবং নজর দেওয়ার বিষয়গুলো দেখতে পারবেন। সময়সীমা বদলানো, সংশ্লিষ্ট রিপোর্ট খোলা, Excel ও PDF নেওয়ার ব্যবস্থা থাকবে।
- নতুন লাইভ ডেটাবেসে বা কোম্পানি প্রোফাইল থেকে অ্যাডমিন নিজের ব্যবসার নাম দিতে পারবেন। সংরক্ষিত নাম লগইন, অ্যাপ, চালান, QR লেবেল, কর্মীর আইডি কার্ড ও রিপোর্টে ব্যবহার হবে। কোম্পানি প্রোফাইলে ঠিকানা, যোগাযোগ ও কর নিবন্ধন রেফারেন্স থাকবে।

### ব্যবহারকারীর সর্বশেষ ড্যাশবোর্ড প্রম্পট

> আচ্ছা তুমি আমি একটা জিনিস বলতে ভুলে গেছি। সেটা হচ্ছে তুমি প্রথমে একটা ড্যাশবোর্ড অ্যাড করবা। যেটার মধ্যে আমার এভরিথিং অ্যাট এ গ্লান্স একজন ম্যানেজমেন্টের লোক দেখতে পারবে। সেরকম আই ক্যাচিং এবং ওয়ান্ডারফুল একটা ড্যাশবোর্ড ডিজাইন করো। আর কমপ্লিটলি যেন সলিউশন হয় জিনিসটা। ড্যাশবোর্ডটাতে যেন কমপ্লিট ভিউ থাকে। ফুল একেবারে এভরিথিং, লাভ, লস থেকে শুরু করে এভরিথিং যেন থাকে ওই ড্যাশবোর্ডটাতে। ফুল কোম্পানির যেন প্রোফাইলটা থাকে। আর ইউজার চাইলে যে কোম্পানিকে আমি দিবো বা যাদেরকে যারা বিজনেস করে তাদেরকে দিবো। তাদের তারা যেন তাদের সফটওয়্যারে তাদের নামটা নিজেরা বসাইতে পারে, লিখতে পাবে। সফটওয়্যারে যেন সেই নামটাই শো করে সব জায়গায়। সেই ব্যবস্থাটা অ্যাড করে দাও

### ড্যাশবোর্ডের কার্যপ্রবাহ

- রিপোর্ট দেখার অনুমতি থাকলে ড্যাশবোর্ড লগইনের প্রথম স্ক্রিন। বিক্রি, লাভ-ক্ষতি ও আদায়ের জন্য নির্বাচিত সময়সীমা প্রযোজ্য। স্টক, বাকি-পাওনা, ক্যাশ–ব্যাংক–মোবাইল ব্যালেন্স ও অপেক্ষমাণ কাজ রিফ্রেশের সময়ের অবস্থা দেখায়।
- কোম্পানি, গুদাম, পণ্য, গ্রাহক, সরবরাহকারী ও কর্মীর সারাংশ একই স্ক্রিনে থাকে। গুদামভিত্তিক স্টক, এসআর শিফট, বিক্রির শীর্ষ পণ্য ও গ্রাহকের মার্জিন র‍্যাঙ্কিং থেকে সংশ্লিষ্ট রিপোর্ট খোলা যায়।
- অ্যাডমিন **Dashboard → Edit company profile** থেকে কোম্পানির নাম পরিবর্তন করতে পারেন। চালান, QR লেবেল, কর্মীর আইডি কার্ড, PDF ও Excel-এ সংরক্ষিত নাম ব্যবহৃত হয়। একই ডেটাবেসে থাকা অন্য পিসির খোলা স্ক্রিনে **Refresh** দিলে নতুন নাম দেখা যায়।

## প্রথম চালুতে স্বয়ংক্রিয় PostgreSQL সেটআপ

1. PostgreSQL সার্ভার চালু রেখে [Start-DealerFlow.cmd](Start-DealerFlow.cmd) খুলুন। প্রথমবার অ্যাপ সার্ভারের ঠিকানা, পোর্ট, PostgreSQL ইউজার, ডেটাবেসের নাম এবং নতুন অ্যাপ অ্যাডমিনের পাসওয়ার্ড চাইবে।
2. প্রথম সেটআপে **ডেটাবেস না থাকলে তৈরি করুন** আগে থেকেই নির্বাচিত থাকে। PostgreSQL ইউজারের ডেটাবেস তৈরি করার অনুমতি থাকলে অ্যাপ নির্ধারিত ডেটাবেস তৈরি করে। ডেটাবেস আগেই বরাদ্দ থাকলে ওই অপশনের টিক তুলে বিদ্যমান ডেটাবেসের নাম দিন। স্কিমা বসানোর জন্য সেখানে অবজেক্ট তৈরির অনুমতি প্রয়োজন।
3. নতুন DealerFlow ডেটাবেসে অ্যাপ [schema.sql](dealerflow/schema.sql) নিজে চালায়। এক লেনদেনে স্কিমা, টেবিল, ভিউ, ইনডেক্স, ট্রিগার, প্রাথমিক চার্ট অব অ্যাকাউন্টস ও অ্যাডমিন তৈরি হয়। পরেরবার অ্যাপ বিদ্যমান স্কিমা শনাক্ত করে।
4. **Demo database** বেছে নিলে প্রথম লগইন স্ক্রিনের আগে ডেমো ও প্রারম্ভিক তথ্য নিজে লোড হয়। পরেরবার একই ডেমো দ্বিতীয়বার ঢোকে না। **Live database**-এ ক্লায়েন্টের প্রকৃত প্রারম্ভিক তথ্য **Finance → Import opening workbook** থেকে পোস্ট করুন।
5. [queries.sql](dealerflow/queries.sql)-এর রিপোর্ট কুয়েরি অ্যাপ সংশ্লিষ্ট ড্যাশবোর্ড বা রিপোর্ট খোলার সময় চালায়। PostgreSQL সার্ভার স্থাপন ও চালু রাখা, এবং অ্যাপের ডেটাবেস বসানো আলাদা সেটআপ ধাপ।


## ড্যাশবোর্ডের SQL কুয়েরি

নিচের ১১টি কুয়েরি থেকে ড্যাশবোর্ডের সূচক আসে। চলমান SQL-এর উৎস [dealerflow/queries.sql](dealerflow/queries.sql)। সময়সীমার জন্য অ্যাপ `start` ও `end` এবং বর্তমান অবস্থার জন্য `today` প্যারামিটার পাঠায়।

<details>
<summary>১১টি SQL কুয়েরি দেখুন</summary>

```sql
-- name: profit
SELECT
  COALESCE(sum(l.credit-l.debit) FILTER (WHERE account_code='4000'),0) AS gross_sales,
  COALESCE(sum(l.debit-l.credit) FILTER (WHERE account_code='4010'),0) AS returns,
  COALESCE(sum(l.debit-l.credit) FILTER (WHERE account_code='5000'),0) AS cogs,
  COALESCE(sum(l.debit-l.credit) FILTER (WHERE account_code='5100'),0) AS write_off,
  COALESCE(sum(l.debit-l.credit) FILTER (WHERE account_code IN ('5200','5210','5220','5290')),0) AS opex,
  COALESCE(sum(l.credit-l.debit) FILTER (WHERE account_code IN ('4100','4200')),0) AS other_income,
  COALESCE(sum(l.credit-l.debit) FILTER (WHERE a.kind IN ('revenue','expense')),0) AS net_profit
FROM journal j JOIN journal_line l ON l.journal_id=j.id JOIN account a ON a.code=l.account_code
WHERE j.business_date BETWEEN %(start)s AND %(end)s;

-- name: dashboard_period
SELECT
    (SELECT count(*) FROM invoice i
        WHERE i.business_date BETWEEN %(start)s AND %(end)s
          AND (i.cancelled_at IS NULL OR COALESCE(
              (SELECT j.business_date FROM journal j WHERE j.source='invoice_void' AND j.source_id=i.id::text),
              (i.cancelled_at AT TIME ZONE 'Asia/Dhaka')::date) > %(end)s)) AS invoices,
    (SELECT COALESCE(sum(amount),0) FROM payment
        WHERE business_date BETWEEN %(start)s AND %(end)s AND kind='collection') AS collection,
    (SELECT COALESCE(sum(amount),0) FROM payment
        WHERE business_date BETWEEN %(start)s AND %(end)s AND kind='advance') AS advances_received,
    (SELECT count(*) FROM sales_order WHERE business_date BETWEEN %(start)s AND %(end)s) AS orders,
    (SELECT count(*) FROM receipt WHERE NOT opening AND business_date BETWEEN %(start)s AND %(end)s) AS grns,
    (SELECT COALESCE(sum(rl.unit_landed*rl.quantity),0) FROM receipt_line rl JOIN receipt r ON r.id=rl.receipt_id
        WHERE NOT r.opening AND r.business_date BETWEEN %(start)s AND %(end)s) AS purchases,
    (SELECT count(*) FROM sales_return WHERE business_date BETWEEN %(start)s AND %(end)s) AS return_lines,
    (SELECT count(*) FROM supplier_claim WHERE business_date BETWEEN %(start)s AND %(end)s
        AND kind IN ('return','adjustment')) AS supplier_claims,
    (SELECT count(*) FROM sr_shift WHERE business_date BETWEEN %(start)s AND %(end)s) AS shifts,
    (SELECT COALESCE(sum(abs(counted_cash-expected_cash)),0) FROM sr_shift
        WHERE closed_at IS NOT NULL AND business_date BETWEEN %(start)s AND %(end)s) AS sr_cash_variance;

-- name: dashboard_trend
WITH chart_range AS (
    SELECT %(start)s::date AS start_on, %(end)s::date AS end_on,
           greatest(1, (%(end)s::date-%(start)s::date+12)/12) AS step
), activity AS (
    SELECT (j.business_date-r.start_on)/r.step AS bucket,
           COALESCE(sum(l.credit-l.debit) FILTER (WHERE a.code IN ('4000','4010')),0) AS net_sales,
           COALESCE(sum(l.credit-l.debit) FILTER (WHERE a.kind IN ('revenue','expense')),0) AS net_profit
    FROM chart_range r JOIN journal j ON j.business_date BETWEEN r.start_on AND r.end_on
    JOIN journal_line l ON l.journal_id=j.id JOIN account a ON a.code=l.account_code
    GROUP BY (j.business_date-r.start_on)/r.step
)
SELECT r.start_on + slots.bucket*r.step AS start_on,
       least(r.start_on+(slots.bucket+1)*r.step-1,r.end_on) AS end_on,
       COALESCE(a.net_sales,0) AS net_sales, COALESCE(a.net_profit,0) AS net_profit
FROM chart_range r CROSS JOIN LATERAL generate_series(0,(r.end_on-r.start_on)/r.step) slots(bucket)
LEFT JOIN activity a USING (bucket) ORDER BY slots.bucket;

-- name: dashboard_balances
WITH account_balances AS (
    SELECT account_code,sum(debit-credit) AS debit_balance FROM journal_line
    WHERE account_code IN ('1000','1010','1020','1100','1110','1250','2000','2100','2200')
    GROUP BY account_code
)
SELECT
    COALESCE(max(debit_balance) FILTER (WHERE account_code='1000'),0) AS cash,
    COALESCE(max(debit_balance) FILTER (WHERE account_code='1010'),0) AS bank,
    COALESCE(max(debit_balance) FILTER (WHERE account_code='1020'),0) AS mobile,
    COALESCE(max(debit_balance) FILTER (WHERE account_code='1100'),0) AS trade_due,
    COALESCE(max(-debit_balance) FILTER (WHERE account_code='2000'),0) AS supplier_due,
    COALESCE(max(-debit_balance) FILTER (WHERE account_code='2100'),0) AS advance,
    COALESCE(max(debit_balance) FILTER (WHERE account_code='1110'),0) AS loan_principal,
    COALESCE(max(-debit_balance) FILTER (WHERE account_code='2200'),0)
       - COALESCE(max(debit_balance) FILTER (WHERE account_code='1250'),0) AS net_tax,
    (SELECT COALESCE(sum(balance),0) FROM invoice_due WHERE due_date<%(today)s AND balance>0) AS overdue
FROM account_balances;

-- name: dashboard_stock
SELECT
    COALESCE(sum(remaining) FILTER (WHERE kind='warehouse' AND (expiry IS NULL OR expiry>=%(today)s)),0) AS sellable,
    COALESCE(sum(remaining * unit_landed),0) AS stock_value,
    COALESCE(sum(remaining) FILTER (WHERE kind='sr'),0) AS sr_pieces,
    COALESCE(sum(remaining) FILTER (WHERE kind='quarantine'),0) AS quarantine_pieces,
    COALESCE(sum(remaining) FILTER (WHERE expiry BETWEEN %(today)s::date AND %(today)s::date + 30),0) AS near_expiry_pieces,
    COALESCE(sum(remaining) FILTER (WHERE expiry<%(today)s),0) AS expired_pieces,
    (SELECT count(*) FROM product) - count(DISTINCT product_id) FILTER (
        WHERE kind='warehouse' AND (expiry IS NULL OR expiry>=%(today)s)) AS out_of_stock
FROM stock_detail WHERE remaining>0;

-- name: dashboard_warehouses
SELECT w.code,w.name,
    COALESCE(sum(s.remaining) FILTER (WHERE s.kind='warehouse'
        AND (s.expiry IS NULL OR s.expiry>=%(today)s)),0) AS sellable,
    COALESCE(sum(s.remaining) FILTER (WHERE s.kind='quarantine'),0) AS quarantine_pieces,
    COALESCE(sum(s.remaining*s.unit_landed),0) AS stock_value
FROM location w LEFT JOIN location q ON q.warehouse_id=w.id
LEFT JOIN stock_detail s ON (s.location_id=w.id OR s.location_id=q.id) AND s.remaining>0
WHERE w.kind='warehouse' GROUP BY w.id ORDER BY w.code;

-- name: dashboard_attention
SELECT
    (SELECT count(*) FROM sales_order WHERE status='open') AS open_orders,
    (SELECT count(*) FROM sr_shift WHERE closed_at IS NULL) AS open_shifts,
    (SELECT count(*) FROM price_version WHERE approved_at IS NULL) AS pending_prices,
    (SELECT count(*) FROM offer WHERE approved_at IS NULL AND end_on>=%(today)s) AS pending_offers,
    (SELECT count(*) FROM loan_installment WHERE due_on<%(today)s
        AND principal+fee>principal_paid+fee_paid) AS overdue_installments,
    (SELECT count(*) FROM day_close WHERE business_date=%(today)s)>0 AS day_closed,
    (SELECT max(started_at) FROM backup_job WHERE status='success') AS last_backup;

-- name: dashboard_company_counts
SELECT (SELECT count(*) FROM product) AS product_count,
       (SELECT count(*) FROM employee) AS employee_count,
       (SELECT count(*) FROM location WHERE kind='sr') AS sr_count,
       (SELECT count(*) FROM location WHERE kind='warehouse') AS warehouse_count,
       (SELECT count(*) FROM customer) AS customer_count,
       (SELECT count(*) FROM supplier) AS supplier_count;

-- name: dashboard_srs
SELECT e.name, count(*) AS shifts, count(*) FILTER (WHERE s.closed_at IS NOT NULL) AS closed_shifts,
       (count(*) FILTER (WHERE s.closed_at IS NOT NULL))::text || '/' || count(*)::text AS shift_close_ratio,
       COALESCE(sum(m.sold),0) AS sold, COALESCE(sum(m.returned),0) AS returned,
       COALESCE(sum(p.collected),0) AS collection
FROM sr_shift s JOIN employee e ON e.id=s.employee_id
LEFT JOIN LATERAL (
    SELECT COALESCE(sum(quantity) FILTER (WHERE reason='sale'),0)
               - COALESCE(sum(quantity) FILTER (WHERE reason='void'),0) AS sold,
           sum(quantity) FILTER (WHERE reason='return_sr') AS returned
    FROM stock_event WHERE shift_id=s.id
) m ON true
LEFT JOIN LATERAL (
    SELECT sum(amount) AS collected FROM payment WHERE shift_id=s.id AND kind='collection'
) p ON true
WHERE s.business_date BETWEEN %(start)s AND %(end)s
GROUP BY e.id ORDER BY collection DESC,e.name LIMIT 8;

-- name: dashboard_products
WITH activity AS (
    SELECT i.business_date AS day,il.box_id,il.quantity-il.free_qty AS pieces,
           (il.quantity-il.free_qty)*il.unit_price AS net_sales
    FROM invoice i JOIN invoice_line il ON il.invoice_id=i.id
    WHERE i.business_date BETWEEN %(start)s AND %(end)s
    UNION ALL
    SELECT r.business_date,il.box_id,-r.paid_qty,-r.net_credit
    FROM sales_return r JOIN invoice_line il ON il.id=r.invoice_line_id
    WHERE r.business_date BETWEEN %(start)s AND %(end)s
    UNION ALL
    SELECT j.business_date,il.box_id,-(il.quantity-il.free_qty),-(il.quantity-il.free_qty)*il.unit_price
    FROM journal j JOIN invoice i ON j.source='invoice_void' AND j.source_id=i.id::text
    JOIN invoice_line il ON il.invoice_id=i.id
    WHERE j.business_date BETWEEN %(start)s AND %(end)s
)
SELECT p.sku,p.name,sum(a.pieces) AS pieces,sum(a.net_sales) AS net_sales
FROM activity a JOIN stock_box b ON b.id=a.box_id JOIN receipt_line r ON r.id=b.receipt_line_id
JOIN product p ON p.id=r.product_id GROUP BY p.id HAVING sum(a.pieces)>0
ORDER BY pieces DESC,p.sku LIMIT 5;

-- name: rewards
WITH contributions AS (
    SELECT i.customer_id,sum(l.quantity-l.free_qty) AS volume,
           sum((l.quantity-l.free_qty)*l.unit_price) AS net_sales,
           sum(l.quantity*l.unit_cost) AS cogs
    FROM invoice i JOIN invoice_line l ON l.invoice_id=i.id
    WHERE i.business_date BETWEEN %(start)s AND %(end)s
    GROUP BY i.customer_id
    UNION ALL
    SELECT i.customer_id,-sum(r.paid_qty),-sum(r.net_credit),-sum(r.quantity*l.unit_cost)
    FROM sales_return r JOIN invoice_line l ON l.id=r.invoice_line_id JOIN invoice i ON i.id=l.invoice_id
    WHERE r.business_date BETWEEN %(start)s AND %(end)s GROUP BY i.customer_id
    UNION ALL
    SELECT i.customer_id,-sum(l.quantity-l.free_qty),-sum((l.quantity-l.free_qty)*l.unit_price),
           -sum(l.quantity*l.unit_cost)
    FROM journal j JOIN invoice i ON j.source='invoice_void' AND j.source_id=i.id::text
    JOIN invoice_line l ON l.invoice_id=i.id
    WHERE j.business_date BETWEEN %(start)s AND %(end)s GROUP BY i.customer_id
)
SELECT c.code,c.name,sum(v.volume) AS volume,sum(v.net_sales) AS net_sales,
       sum(v.net_sales-v.cogs) AS contribution,
       dense_rank() OVER (ORDER BY sum(v.volume) DESC) AS volume_rank,
       dense_rank() OVER (ORDER BY sum(v.net_sales-v.cogs) DESC) AS margin_rank
FROM contributions v JOIN customer c ON c.id=v.customer_id
GROUP BY c.id ORDER BY margin_rank,volume_rank,c.code;
```

</details>

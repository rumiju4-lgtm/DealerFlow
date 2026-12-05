"""Integration checks. Set DEALERFLOW_TEST_PORT to an isolated PostgreSQL server."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
import os
from pathlib import Path
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql

from dealerflow.backups import backup, restore
from dealerflow.catalog import Catalog, company_profile
from dealerflow.db import BusinessError, Database, DatabaseSettings, prepare_database
from dealerflow.demo import seed_demo
from dealerflow.domain import ReceiptItem, SaleItem, today
from dealerflow.finance import Finance
from dealerflow.inventory import Inventory
from dealerflow.reports import ACCESS, Reports
from dealerflow.sales import Sales


@unittest.skipUnless(os.getenv("DEALERFLOW_TEST_PORT"), "An isolated PostgreSQL test server is required")
class WorkflowChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Path(os.getenv("DEALERFLOW_TEST_OUTPUT", ".verification"))
        cls.base.mkdir(parents=True, exist_ok=True)
        cls.day = today()
        cls.output = cls.base / f"run-{uuid4().hex[:8]}"
        cls.output.mkdir()
        cls.settings = DatabaseSettings(
            host=os.getenv("DEALERFLOW_TEST_HOST","127.0.0.1"),
            port=int(os.environ["DEALERFLOW_TEST_PORT"]),
            dbname="dealerflow_test_" + uuid4().hex[:12],
            user=os.getenv("DEALERFLOW_TEST_USER","dealerflow_test"),
        )
        cls.password = os.getenv("DEALERFLOW_TEST_PASSWORD")
        cls.admin_password = "test-only-" + uuid4().hex
        prepare_database(cls.settings,cls.password,cls.admin_password,create=True)
        cls.db = Database(cls.settings,cls.password)
        cls.session = cls.db.authenticate("admin",cls.admin_password)
        cls.stock = Inventory(cls.db,cls.session)
        cls.catalog = Catalog(cls.db,cls.session)
        cls.sales = Sales(cls.db,cls.session)
        cls.finance = Finance(cls.db,cls.session)
        cls.reports = Reports(cls.db,cls.session)
        cls.seeded = seed_demo(cls.db,cls.output/"opening-demo.xlsx")

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        print(f"Verification files: {cls.output.resolve()}")

    def count(self, table):
        with self.db.transaction() as connection:
            return connection.execute(sql.SQL("SELECT count(*) AS total FROM {}").format(
                sql.Identifier(table))).fetchone()["total"]

    def test_01_demo_opening_and_reports(self):
        self.assertTrue(self.seeded)
        self.assertFalse(seed_demo(self.db))
        for table in ("product","supplier","customer","employee","kpi","receipt","stock_box",
                      "sales_order","invoice","invoice_line","payment","loan","journal"):
            self.assertGreaterEqual(self.count(table),50,table)
        self.assertEqual(self.count("sr_shift"),5)
        with self.db.transaction() as connection:
            total = connection.execute(
                """SELECT sum(debit) AS debit,sum(credit) AS credit FROM journal_line"""
            ).fetchone()
            self.assertEqual(total["debit"],total["credit"])
            mismatch = connection.execute(
                "SELECT journal_id FROM journal_line GROUP BY journal_id HAVING sum(debit)<>sum(credit)"
            ).fetchall()
            self.assertEqual(mismatch,[])
        for key in ACCESS:
            with self.subTest(report=key):
                self.assertIsInstance(self.reports.table(key,self.day-timedelta(days=8),self.day),list)
        balances = self.reports.table("balance_sheet",end=self.day)
        self.assertEqual(sum(row["balance"] for row in balances),0)
        with self.assertRaises(BusinessError):
            self.db.authenticate("admin","wrong")
        fake_live = Database(self.settings.model_copy(update={"mode":"live"}),self.password)
        try:
            with self.assertRaises(BusinessError):
                seed_demo(fake_live)
        finally:
            fake_live.close()

    def test_02_price_snapshot_void_and_return(self):
        _, boxes = self.stock.receive("SUP001","WH2","TEST-SNAPSHOT",self.day,[
            ReceiptItem(sku="SKU001",batch="CHECK-SNAPSHOT",expiry=self.day+timedelta(days=90),
                        cartons=2,unit_purchase=Decimal("15.50"))])
        old_qr = next(row for row in self.reports.table("boxes") if str(row["box_id"])==boxes[0])
        proposal = self.catalog.propose_price("SKU001",20,2,5,25,20,15)
        self.catalog.approve("price_version",proposal)
        item = SaleItem(sku="SKU001",quantity=1,unit="carton",box=boxes[0])
        order = self.sales.order("CUS001","",self.day,[item])
        key = self.sales.invoice("CUS001","WH2",self.day,self.day,[item],order_id=order)
        with self.db.transaction() as connection:
            row = connection.execute("SELECT * FROM invoice_line WHERE invoice_id=%s",(key,)).fetchone()
            self.assertEqual(row["price_version_id"],proposal)
            self.assertEqual(row["quantity"],24)
            self.assertEqual(connection.execute("SELECT label_price FROM stock_box WHERE id=%s",(boxes[0],))
                .fetchone()["label_price"],old_qr["label_price"])
        self.sales.cancel(key,self.day,"Verification correction")
        key = self.sales.invoice("CUS001","WH2",self.day,self.day,[item],order_id=order)
        self.finance.payment("CUS001",self.day,"collection","cash",20,key,None,"Verification cash")
        self.finance.payment("CUS001",self.day,"apply_advance","advance",20,key,None,"Verification advance")
        with self.db.transaction() as connection:
            line = connection.execute("SELECT id FROM invoice_line WHERE invoice_id=%s",(key,)).fetchone()
        returned = self.sales.return_goods(line["id"],"WH2",self.day,1,1,"damage")
        self.stock.claim(returned,self.day,"adjustment",1,10,"VERIFICATION-CREDIT")
        self.stock.claim(returned,self.day,"writeoff",1,0,"VERIFICATION-DAMAGE")
        _, extra = self.stock.receive("SUP001","WH2","TEST-MULTIBOX",self.day,[
            ReceiptItem(sku="SKU001",batch="CHECK-MULTIBOX",expiry=self.day+timedelta(days=90),
                        cartons=2,unit_purchase=Decimal("15.50"))])
        promo = self.catalog.propose_offer("SKU001","CUS001",self.day,self.day,0,10,1)
        self.catalog.approve("offer",promo)
        combined = self.sales.invoice("CUS001","WH2",self.day,self.day,[
            SaleItem(sku="SKU001",quantity=6,box=extra[0]),SaleItem(sku="SKU001",quantity=4,box=extra[1]),
        ])
        with self.db.transaction() as connection:
            result = connection.execute("""SELECT sum(quantity-free_qty) AS sold,sum(free_qty) AS free
                                            FROM invoice_line WHERE invoice_id=%s""",(combined,)).fetchone()
            self.assertEqual(result,{"sold":10,"free":1})

    def test_03_concurrent_partial_sales_and_three_workstations(self):
        _, boxes = self.stock.receive("SUP002","WH1","TEST-CONCURRENCY",self.day,[
            ReceiptItem(sku="SKU002",batch="CHECK-CONCURRENT",expiry=self.day+timedelta(days=90),
                        cartons=1,unit_purchase=Decimal("15.25"))])
        def same_box(customer):
            try:
                self.sales.invoice(customer,"WH1",self.day,self.day,
                                   [SaleItem(sku="SKU002",quantity=20,box=boxes[0])])
                return True
            except BusinessError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(same_box,["CUS002","CUS003"])),[False,True])
        with self.db.transaction() as connection:
            row = connection.execute("SELECT remaining,opened FROM stock_box WHERE id=%s",(boxes[0],)).fetchone()
            self.assertEqual(row,{"remaining":4,"opened":True})
        def checkout(number):
            sku_id = number%54+1
            return self.sales.invoice(f"CUS{sku_id:03}",f"WH{1+sku_id%2}",self.day,self.day,
                                      [SaleItem(sku=f"SKU{sku_id:03}",quantity=1)])
        with ThreadPoolExecutor(max_workers=3) as pool:
            posted = list(pool.map(checkout,range(200)))
        self.assertEqual(len(set(posted)),200)

    def test_04_permissions_and_day_lock(self):
        secret = "test-cashier-" + uuid4().hex
        self.catalog.save_user("verification-cashier",secret,["money"])
        cashier = self.db.authenticate("verification-cashier",secret)
        with self.assertRaises(BusinessError):
            Reports(self.db,cashier).table("ledger")
        with self.assertRaises(BusinessError):
            Catalog(self.db,cashier).approve("price_version",1)
        old = self.day-timedelta(days=1)
        self.finance.close_day(old)
        with self.assertRaises(BusinessError):
            self.finance.cash("expense",old,10,"cash",expense="other",reference="closed test")

    def test_05_backup_restore(self):
        output = backup(self.db,self.output/"backups",session=self.session)
        self.assertGreater(output.stat().st_size,1000)
        restore_name = self.settings.dbname + "_restore"
        parameters = self.settings.parameters(self.password)
        with psycopg.connect(**(parameters|{"dbname":"postgres"}),autocommit=True) as connection:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(restore_name)))
        self.assertEqual(restore(self.db,self.session,output,restore_name),restore_name)
        with psycopg.connect(**(parameters|{"dbname":restore_name})) as connection:
            count = connection.execute("SELECT count(*) FROM dealerflow.invoice").fetchone()[0]
            self.assertEqual(count,self.count("invoice"))

    def test_06_bilingual_desktop_and_print_outputs(self):
        os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtWidgets import QApplication, QComboBox, QLabel
        from dealerflow.desktop import Window
        from dealerflow.dashboard import dashboard_export
        from dealerflow.localization import Language
        from dealerflow.preferences import Preferences
        from dealerflow.printing import (employee_card, export_card_png, export_pdf, export_table,
                                         invoice_document, labels_document, report_document)
        from dealerflow.theme import apply_theme
        from openpyxl import load_workbook

        app = QApplication.instance() or QApplication([])
        company = "পদ্মা & Delta Trading"
        self.catalog.company(company,"Dhaka, Bangladesh","+880 0000 000000","DEMO-TAX-001")
        self.assertEqual(company_profile(self.db),{"name":company})
        prefs = Preferences(self.output/"preferences")
        prefs.save(language="bn",theme="dark")
        apply_theme(app,"dark","bn")
        window = Window(self.db,self.session,Preferences(prefs.directory))
        window.show()
        app.processEvents()
        self.assertEqual(window.heading.text(),"ম্যানেজমেন্ট ড্যাশবোর্ড")
        self.assertEqual(window.windowTitle(),company)
        self.assertEqual(window.brand.text(),company)
        self.assertEqual(window.report_key,"dashboard")
        self.assertTrue(any("DEMO-TAX-001" in label.text() for label in window.findChildren(QLabel)))
        self.assertEqual(window.dashboard.data["profit"]["net_profit"],
                         self.reports.table("profit",*window.dashboard_dates)[0]["net_profit"])
        self.assertEqual(sum(row["net_sales"] for row in window.dashboard.data["trend"]),
                         window.dashboard.data["profit"]["net_sales"])
        self.assertEqual(len(window.dashboard.data["warehouses"]),2)
        window.dispatch("company",{"name":"Updated Trading","address":"Dhaka","contact":"","tax_reference":""})
        window.refresh()
        self.assertEqual(window.windowTitle(),"Updated Trading")
        self.assertEqual(company_profile(self.db)["name"],"Updated Trading")
        window.dispatch("company",{"name":company,"address":"Dhaka, Bangladesh",
                                   "contact":"+880 0000 000000","tax_reference":"DEMO-TAX-001"})
        window.refresh()
        self.assertTrue(window.findChildren(QLabel))
        self.assertTrue(window.grab().save(str(self.output/"desktop-bangla-dark.png")))
        window.change_preference("language","en")
        app.processEvents()
        self.assertEqual(window.heading.text(),"Management Dashboard")
        theme = next(box for box in window.findChildren(QComboBox) if box.accessibleName()=="Theme")
        theme.setCurrentIndex(theme.findData("light"))
        theme.activated.emit(theme.currentIndex())
        app.processEvents()
        self.assertEqual(Preferences(prefs.directory).get("theme"),"light")
        self.assertTrue(window.grab().save(str(self.output/"desktop-english-light.png")))
        day = window.dashboard
        day.scroll.verticalScrollBar().setValue(day.scroll.verticalScrollBar().maximum())
        app.processEvents()
        self.assertTrue(window.grab().save(str(self.output/"dashboard-detail-english.png")))
        day.period.setCurrentIndex(day.period.findData("today"))
        day.period.activated.emit(day.period.currentIndex())
        self.assertEqual(window.dashboard_dates,(self.day,self.day))
        self.assertEqual(len(day.data["trend"]),1)
        exported_dashboard = dashboard_export(day.data,window.profile,Language("en"))
        self.assertTrue(any(row["metric"] == "Net Profit" for row in exported_dashboard))
        self.assertTrue(any(row["metric"] == "Available Funds" for row in exported_dashboard))
        self.assertTrue(window.output_filename("summary","pdf").startswith(company))
        window.show_today_profit()
        self.assertEqual(window.report_key,"profit")
        window.show_profit_detail()
        self.assertEqual(window.report_key,"expenses")
        window.close()
        bengali = Language("bn")
        finance_rows = self.reports.table("profit",self.day,self.day)
        receipt = self.reports.table("receipts")[0]["id"]
        docs = {
            "daily-profit-a4": (report_document("আজকের লাভ-ক্ষতি",finance_rows,bengali,company=company),"a4"),
            "dashboard-a4": (report_document("Management Dashboard",exported_dashboard,Language("en"),company=company),"a4"),
            "invoice-a4": (invoice_document(self.reports.invoice(1),bengali,"a4"),"a4"),
            "invoice-pos58": (invoice_document(self.reports.invoice(1),Language("en"),"58"),"58"),
            "labels-a4": (labels_document(self.reports.labels(receipt),Language("en"),"a4",company=company),"a4"),
            "labels-pos80": (labels_document(self.reports.labels(receipt),bengali,"80",company=company),"80"),
        }
        for name, (content,paper) in docs.items():
            with self.subTest(document=name):
                path = self.output/(name+".pdf")
                export_pdf(content,path,paper)
                pdf = QPdfDocument()
                self.assertEqual(pdf.load(str(path)),QPdfDocument.Error.None_)
                self.assertGreaterEqual(pdf.pageCount(),1)
                width = pdf.pagePointSize(0).width()
                self.assertAlmostEqual(width,(210 if paper=="a4" else int(paper))*72/25.4,delta=2)
                self.assertGreater(len(pdf.getAllText(0).text()),10)
                self.assertIn("&DeltaTrading","".join(pdf.getAllText(0).text().split()))
                if name=="dashboard-a4":
                    for page in range(1,pdf.pageCount()):
                        self.assertIn("&DeltaTrading","".join(pdf.getAllText(page).text().split()))
                pdf.render(0,pdf.pagePointSize(0).toSize()).save(str(self.output/(name+".png")))
                pdf.close()
        card = employee_card(self.reports.employee("DF-EMP-1"),bengali,company=company)
        self.assertIn(company,card.toPlainText())
        export_card_png(card,self.output/"employee-card.png")
        prices = self.reports.table("prices")
        price_path = self.output/"price-list.xlsx"
        export_table(prices,bengali,"দাম",price_path,company=company)
        with price_path.open("rb") as file:
            sheet = load_workbook(file).active
            self.assertGreater(sheet.max_row,50)
            self.assertEqual(sheet["A1"].value,company)
        window.deleteLater()
        app.processEvents()

    def test_07_management_permissions_and_live_company_setup(self):
        secret = "test-viewer-" + uuid4().hex
        self.catalog.save_user("dashboard-reader",secret,["report"])
        viewer = self.db.authenticate("dashboard-reader",secret)
        self.assertTrue(Reports(self.db,viewer).dashboard(self.day,self.day)["stock"]["stock_value"]>0)
        with self.assertRaises(BusinessError):
            Catalog(self.db,viewer).company("Blocked","","","")
        cashier = self.db.authenticate("dashboard-reader",secret)
        self.catalog.save_user("dashboard-reader","",["money"])
        with self.assertRaises(BusinessError):
            Reports(self.db,cashier).dashboard(self.day,self.day)
        settings = self.settings.model_copy(update={
            "dbname":self.settings.dbname+"_live", "mode":"live",
        })
        prepare_database(settings,self.password,self.admin_password,create=True,company_name="Live Example Ltd")
        fresh = Database(settings,self.password)
        try:
            self.assertEqual(company_profile(fresh),{"name":"Live Example Ltd"})
            prepare_database(settings,self.password,company_name="Must not replace an existing profile")
            self.assertEqual(company_profile(fresh),{"name":"Live Example Ltd"})
            empty = Reports(fresh,fresh.authenticate("admin",self.admin_password)).dashboard(self.day,self.day)
            self.assertEqual(empty["profit"]["net_profit"],0)
            self.assertIsNone(empty["profit"]["margin"])
            self.assertEqual(empty["stock"]["out_of_stock"],0)
            admin = fresh.authenticate("admin",self.admin_password)
            Finance(fresh,admin).cash("expense",self.day,50,"cash",expense="other",reference="Dashboard loss case")
            loss = Reports(fresh,admin).dashboard(self.day,self.day)
            self.assertEqual(loss["profit"]["net_profit"],-50)
            self.assertEqual(loss["trend"][0]["net_profit"],-50)
        finally:
            fresh.close()


if __name__ == "__main__":
    unittest.main()

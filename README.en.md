# DealerFlow

[বাংলায় পড়ুন](README.md)

DealerFlow is a desktop dealership management system. Its first module serves FMCG distributors. It was designed around an initial deployment with two warehouses, five sales representatives (SRs), three workstations, and at least 200 invoices per day.

## Demo

[1 minute 58 second video with English narration and Bengali captions](DemoMedia/Video/DealerFlow-Demo-Voice-118s.mp4) · [Screenshots](DemoMedia/Screenshots/VoiceDemo) · [Sample Excel opening workbook](demo-output/DealerFlow-Opening-Demo.xlsx)

[Feedback video](DemoMedia/Feedback/WIN_20261206_19_48_49_Pro.mp4)

## Run on Windows

1. Start the PostgreSQL server. If the project's Python environment is ready, run **Start-DealerFlow.cmd**.
2. On a new workstation, open PowerShell in the project folder and run the commands below. Use Python 3.11 or later and PostgreSQL 15 or later.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\Start-DealerFlow.cmd
   ```

3. On first launch, enter the server address, port, PostgreSQL username, and database name. For a local server, use `127.0.0.1` and its configured port. From other workstations, use the central server's LAN hostname or IP address. Select **Test connection**.
4. For a demo, choose **Demo database** and enter `dealerflow_demo`. On the first setup, **Create database if it does not exist** is selected by default. DealerFlow creates the database if the PostgreSQL role has the required permission. To use a pre-provisioned database, clear the checkbox and enter its name. For a new live database, you can also enter the company name. Set a password of at least 10 characters for the new DealerFlow `admin` account.
5. Sign in as `admin`. Use the language and theme controls to switch between **English / বাংলা** and **System theme / Light / Dark**. DealerFlow saves these preferences in the current Windows user's `%LOCALAPPDATA%\DealerFlow` directory. For subsequent database connections, use PostgreSQL's `pgpass.conf` or set `DEALERFLOW_DB_PASSWORD`. You can create a local `.env` using [.env.example](.env.example) as a template.

### Automatic database setup

- On the first setup, DealerFlow runs [schema.sql](dealerflow/schema.sql) to create the tables, views, indexes, triggers, chart of accounts, and administrator account. The PostgreSQL role needs permission to create the schema and tables in the target database.
- Demo mode loads sample records and opening stock, receivables, advances, and payables before the first login. In live mode, use **Finance → Import opening workbook** to post actual opening figures.
- DealerFlow runs the dashboard and reporting queries in [queries.sql](dealerflow/queries.sql) when needed. The setup wizard handles SQL execution.

## Explore the demo

- **Management Dashboard** is the first screen for users with reporting access. Use today, the last seven days, the current month, or a custom period to see sales, profit and loss, collections, business activity, and top products and customers. Stock, cash, outstanding balances, expiry alerts, and open work show the position at refresh time. Open the related reports or export the dashboard to Excel or PDF.
- **Dashboard → Today's P&L** shows sales, returns, cost of goods sold, damage, operating expenses, and net profit or loss. Select **P&L entries** to review the underlying transactions.
- **Inventory & SR** covers goods receipt notes (GRNs), sealed and opened boxes, batch and expiry tracking, warehouse transfers, stock issued to or returned by an SR, and end-of-day stock and cash reconciliation. Paste one box ID or QR value per line. Invoices can also allocate stock by SKU in expiry order.
- **Sales & orders** lets you sell directly from stock assigned to an SR or record an order for later delivery. For the same SKU taken from multiple boxes, enter each scanned box on its own line. Offers apply to the total SKU quantity. Carton, inner-pack, and piece conversions follow the product setup.
- **Prices & offers** lets authorized users propose and approve prices and promotions. Enter a customer code for a store-specific offer or leave it blank for all customers. QR labels retain the price recorded at receiving. New invoices use the approved price, VAT, and applicable offers.
- **Finance** covers receivable collections, advances, advance applications, refunds, supplier payments, cash, bank and mobile wallet movements, installments, trial balance, balance sheet, and the general ledger. Stock returns and invoice reversals can be traced in the journal.
- **Team** shows employee ID cards, reviews, and recommendations. The demo's monthly KPI weights are sales 40%, collections 25%, accuracy 10%, attendance 10%, supervisor assessment 10%, and damage 5%. A score of 85 or higher recommends a 10% bonus. A score of 90 or higher recommends a 5% raise. These are the initial demo rules.
- Admins can set the dealership name, address, contact details, and tax registration reference in **Dashboard → Edit company profile** or **Master data → Dealership profile**. Workstations that share a database use the saved name on the login screen, in the app, and on invoices, QR labels, employee ID cards, and reports. Use **Refresh** on another workstation to update an open screen. Set user access in **Master data** and give the CEO account **Approve prices and offers** permission.
- **Print invoice** and **Print GRN QR labels** offer A4 and 58 mm or 80 mm POS formats. Reports support Excel and PDF. Employee ID cards support PDF and PNG. This build uses A4 for the paper format requested during project planning.

The standalone demo seeder can be run repeatedly without duplicating records. Its `--reset` option is available for demo databases and requires typing the database name to confirm.

```powershell
.\.venv\Scripts\python.exe scripts\seed_demo_data.py --database dealerflow_demo --create
```

## Set up the first client

1. Provision a separate **Live database** on the central server and configure all three workstations to use it. Restrict PostgreSQL connections to the designated workstations. Use `verify-full` when TLS is configured on the server. The desktop clients connect to PostgreSQL directly. Manage PostgreSQL login roles and DealerFlow user permissions separately, and keep a dedicated database administration account where appropriate.
2. Add the dealership profile, two warehouses and their quarantine locations, five SRs and their stock locations, customers, suppliers, and approved prices. The live database starts with an empty business catalog.
3. Download the template from **Finance → Opening workbook template**. Fill the `Stock`, `Customers`, `Suppliers`, and `Cash` sheets with the actual codes, quantities, and amounts. Keep the template's sheet and column names. Under **Import opening workbook**, enter the date and a unique reference, then post the workbook. The import posts within one transaction and detects repeated files or references.
4. Select the client's A4 and POS printers and print sample documents. On the first day, verify the opening balances and run a full cycle from issuing stock to an SR through sales, stock returns, and cash reconciliation.
5. In **Backup & audit**, set the daily time, destination folder, and retention period. Scheduled desktop backups require a signed-in app on the designated workstation. To run backups while the app is closed, schedule the script below on the server using Windows Task Scheduler. Use versions of `pg_dump` and `pg_restore` that are compatible with the PostgreSQL server.

   ```powershell
   .\.venv\Scripts\python.exe scripts\backup_database.py --database dealerflow_live --user dealerflow_backup --mode live --folder 'D:\DealerFlowBackups' --due 20:00 --retain 14
   ```

To restore a backup, first create an empty PostgreSQL database with a different name. Select a verified backup and restore it to that database. Review the restored records before switching the application connection under **Database settings** on the login screen.

## Architecture and accounting rules

| Component | Responsibility |
| --- | --- |
| `dealerflow/desktop.py`, `actions.py`, `widgets.py` | PySide6 desktop interface, language and theme controls, forms, and reports |
| `dealerflow/db.py`, `schema.sql` | Connection pooling, schema, permissions, audit records, and double-entry journal |
| `dealerflow/catalog.py`, `sales.py`, `finance.py` | Customer, pricing, promotions, sales, and financial services |
| `dealerflow/inventory.py` | Batch and date tracking, QR-labelled boxes, carton-to-piece conversions, and SR stock |
| `dealerflow/queries.sql`, `reports.py` | Named SQL report queries with `start` and `end` bind parameters where applicable |
| `dealerflow/dashboard.py` | Management metrics, company profile, charts, and links to reports |
| `dealerflow/demo.py`, `opening.py` | Demo data and Excel opening imports |
| `dealerflow/printing.py`, `backups.py` | Report and label output, plus PostgreSQL backup and restore |

- Each business uses its own PostgreSQL database. Purchase, sales, catalog, and finance workflows are implemented as services separate from the desktop interface. A future SR application can call the same services through an API.
- Inventory is valued at batch purchase cost plus direct costs of bringing the goods into stock. Recoverable input VAT goes to a separate account. Payroll, transport, and warehouse overhead can inform proposed prices. Their journal entries record them once as operating expenses.
- Loan principal is recorded in the double-entry ledger. Installment charges are recorded as income when collected. Confirm the client's VAT settings, invoice layout, and lending terms before live setup.
- Returns go to quarantine. Inventory decreases when the supplier takes the goods back. A supplier price adjustment reduces the payable. An approved write-off can then remove the remaining stock.
- PostgreSQL locks prevent overselling when two transactions draw from the same QR-tracked box. The database checks that each journal entry has matching debit and credit totals.
- The app bundles two fonts for English and Bengali rendering. Their license files are in `dealerflow/fonts/`. [Noto Sans](https://github.com/google/fonts/tree/main/ofl/notosans) · [Noto Sans Bengali](https://github.com/google/fonts/tree/main/ofl/notosansbengali)

## Run local integration tests

Use a separate PostgreSQL test server with a role that can create temporary databases. The tests create randomly named databases and restore a backup into a separate, empty test database.

```powershell
$env:DEALERFLOW_TEST_PORT = '56432'
$env:DEALERFLOW_TEST_USER = 'dealerflow_test'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

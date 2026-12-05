CREATE SCHEMA IF NOT EXISTS dealerflow;
SET LOCAL search_path TO dealerflow, public;

CREATE TABLE IF NOT EXISTS installation (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    mode text NOT NULL CHECK (mode IN ('demo', 'live')),
    currency text NOT NULL DEFAULT 'BDT',
    timezone text NOT NULL DEFAULT 'Asia/Dhaka',
    schema_version integer NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS company_profile (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    name text NOT NULL,
    address text NOT NULL DEFAULT '',
    contact text NOT NULL DEFAULT '',
    tax_reference text NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS app_user (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username text NOT NULL UNIQUE CHECK (username = lower(username)),
    password_hash text NOT NULL,
    administrator boolean NOT NULL DEFAULT false,
    active boolean NOT NULL DEFAULT true
);
CREATE TABLE IF NOT EXISTS app_grant (
    user_id bigint NOT NULL REFERENCES app_user,
    permission text NOT NULL,
    PRIMARY KEY (user_id, permission)
);
CREATE TABLE IF NOT EXISTS audit_event (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    happened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    user_id bigint NOT NULL REFERENCES app_user,
    operation text NOT NULL,
    entity text NOT NULL,
    reference text NOT NULL,
    detail jsonb NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS supplier (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    name text NOT NULL,
    phone text NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS customer (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    name text NOT NULL,
    phone text NOT NULL DEFAULT '',
    tier text NOT NULL CHECK (tier IN ('retail', 'wholesale', 'sr')),
    credit_limit numeric(14,4) NOT NULL CHECK (credit_limit >= 0)
);
CREATE TABLE IF NOT EXISTS employee (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text GENERATED ALWAYS AS ('DF-EMP-' || id::text) STORED UNIQUE,
    name text NOT NULL,
    department text NOT NULL,
    designation text NOT NULL,
    joined date NOT NULL,
    salary numeric(14,4) NOT NULL CHECK (salary >= 0),
    phone text NOT NULL DEFAULT '',
    emergency text NOT NULL DEFAULT '',
    blood_group text NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS kpi (
    employee_id bigint NOT NULL REFERENCES employee,
    period date NOT NULL,
    sales_target numeric(14,4) NOT NULL CHECK (sales_target > 0),
    sales_actual numeric(14,4) NOT NULL CHECK (sales_actual >= 0),
    collection_pct numeric(5,2) NOT NULL CHECK (collection_pct BETWEEN 0 AND 100),
    accuracy_pct numeric(5,2) NOT NULL CHECK (accuracy_pct BETWEEN 0 AND 100),
    attendance_pct numeric(5,2) NOT NULL CHECK (attendance_pct BETWEEN 0 AND 100),
    supervisor_pct numeric(5,2) NOT NULL CHECK (supervisor_pct BETWEEN 0 AND 100),
    damage_pct numeric(5,2) NOT NULL CHECK (damage_pct BETWEEN 0 AND 100),
    salary_snapshot numeric(14,4) NOT NULL CHECK (salary_snapshot >= 0),
    PRIMARY KEY (employee_id, period)
);
CREATE TABLE IF NOT EXISTS location (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    name text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('warehouse', 'quarantine', 'sr')),
    employee_id bigint UNIQUE REFERENCES employee,
    warehouse_id bigint UNIQUE REFERENCES location,
    CHECK ((kind = 'sr') = (employee_id IS NOT NULL)),
    CHECK ((kind = 'quarantine') = (warehouse_id IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS product (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku text NOT NULL UNIQUE,
    name text NOT NULL,
    category text NOT NULL,
    piece_unit text NOT NULL DEFAULT 'pcs',
    carton_qty integer NOT NULL CHECK (carton_qty > 0),
    inner_qty integer CHECK (inner_qty > 0 AND mod(carton_qty, inner_qty) = 0),
    batch_tracking boolean NOT NULL DEFAULT true,
    expiry_tracking boolean NOT NULL DEFAULT true,
    CHECK (batch_tracking OR NOT expiry_tracking)
);
CREATE TABLE IF NOT EXISTS price_version (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id bigint NOT NULL REFERENCES product,
    purchase_cost numeric(14,4) NOT NULL CHECK (purchase_cost >= 0),
    overhead numeric(14,4) NOT NULL CHECK (overhead >= 0),
    tax_pct numeric(7,4) NOT NULL CHECK (tax_pct >= 0),
    margin_pct numeric(7,4) NOT NULL CHECK (margin_pct >= 0 AND margin_pct < 100),
    retail numeric(14,4) NOT NULL CHECK (retail > 0),
    wholesale numeric(14,4) NOT NULL CHECK (wholesale > 0),
    sr numeric(14,4) NOT NULL CHECK (sr > 0),
    approved_by bigint REFERENCES app_user,
    approved_at timestamptz,
    CHECK ((approved_by IS NULL) = (approved_at IS NULL))
);
CREATE INDEX IF NOT EXISTS price_current_idx ON price_version (product_id, approved_at DESC, id DESC)
    WHERE approved_at IS NOT NULL;
CREATE TABLE IF NOT EXISTS offer (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id bigint NOT NULL REFERENCES product,
    customer_id bigint REFERENCES customer,
    start_on date NOT NULL,
    end_on date NOT NULL CHECK (end_on >= start_on),
    discount_pct numeric(7,4) NOT NULL CHECK (discount_pct >= 0 AND discount_pct <= 100),
    buy_qty integer NOT NULL DEFAULT 0 CHECK (buy_qty >= 0),
    free_qty integer NOT NULL DEFAULT 0 CHECK (free_qty >= 0),
    approved_by bigint REFERENCES app_user,
    approved_at timestamptz,
    CHECK ((buy_qty = 0) = (free_qty = 0)),
    CHECK ((approved_by IS NULL) = (approved_at IS NULL))
);
CREATE INDEX IF NOT EXISTS offer_product_idx ON offer (product_id, start_on, end_on);

CREATE TABLE IF NOT EXISTS day_close (
    business_date date PRIMARY KEY,
    closed_by bigint NOT NULL REFERENCES app_user,
    closed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE IF NOT EXISTS account (
    code text PRIMARY KEY,
    name text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('asset', 'liability', 'equity', 'revenue', 'expense'))
);
INSERT INTO account VALUES
    ('1000','Cash','asset'), ('1010','Bank','asset'), ('1020','Mobile wallet','asset'),
    ('1100','Trade receivables','asset'), ('1110','Loan receivables','asset'),
    ('1200','Stock','asset'), ('1250','Input VAT','asset'),
    ('2000','Trade payables','liability'), ('2100','Customer advances','liability'),
    ('2200','Output VAT','liability'), ('3000','Opening balance equity','equity'),
    ('4000','Sales','revenue'), ('4010','Sales returns','revenue'),
    ('4100','Loan fee income','revenue'), ('4200','Supplier claims','revenue'),
    ('5000','Cost of goods sold','expense'), ('5100','Damage and write-offs','expense'),
    ('5200','Salary','expense'), ('5210','Transport','expense'), ('5220','Warehouse','expense'),
    ('5290','Other operating expenses','expense')
ON CONFLICT (code) DO NOTHING;
CREATE TABLE IF NOT EXISTS journal (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    business_date date NOT NULL,
    source text NOT NULL,
    source_id text NOT NULL,
    memo text NOT NULL,
    posted_by bigint NOT NULL REFERENCES app_user,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (source, source_id)
);
CREATE TABLE IF NOT EXISTS journal_line (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    journal_id bigint NOT NULL REFERENCES journal,
    account_code text NOT NULL REFERENCES account,
    debit numeric(14,4) NOT NULL DEFAULT 0,
    credit numeric(14,4) NOT NULL DEFAULT 0,
    customer_id bigint REFERENCES customer,
    supplier_id bigint REFERENCES supplier,
    CHECK ((debit > 0 AND credit = 0) OR (credit > 0 AND debit = 0)),
    CHECK (customer_id IS NULL OR supplier_id IS NULL),
    CHECK ((account_code IN ('1100','1110','2100')) = (customer_id IS NOT NULL)),
    CHECK ((account_code = '2000') = (supplier_id IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS journal_date_idx ON journal (business_date, id);
CREATE INDEX IF NOT EXISTS journal_line_journal_idx ON journal_line (journal_id);
CREATE INDEX IF NOT EXISTS journal_line_customer_idx ON journal_line (customer_id, account_code)
    WHERE customer_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS journal_line_supplier_idx ON journal_line (supplier_id, account_code)
    WHERE supplier_id IS NOT NULL;

CREATE OR REPLACE FUNCTION assert_journal_balance() RETURNS trigger LANGUAGE plpgsql
SET search_path = dealerflow, pg_temp AS $$
DECLARE
    entry_id bigint;
BEGIN
    IF TG_TABLE_NAME = 'journal' THEN
        entry_id := NEW.id;
    ELSE
        entry_id := NEW.journal_id;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM journal_line WHERE journal_id = entry_id
        HAVING count(*) >= 2 AND sum(debit) = sum(credit)
    ) THEN
        RAISE EXCEPTION 'Unbalanced or empty journal %', entry_id;
    END IF;
    RETURN NULL;
END;
$$;
DROP TRIGGER IF EXISTS journal_balance ON journal;
CREATE CONSTRAINT TRIGGER journal_balance AFTER INSERT ON journal
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION assert_journal_balance();
DROP TRIGGER IF EXISTS journal_line_balance ON journal_line;
CREATE CONSTRAINT TRIGGER journal_line_balance AFTER INSERT ON journal_line
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION assert_journal_balance();

CREATE OR REPLACE FUNCTION immutable_entry() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Posted entries are immutable; post a correction';
END;
$$;
DROP TRIGGER IF EXISTS journal_immutable ON journal;
CREATE TRIGGER journal_immutable BEFORE UPDATE OR DELETE ON journal
    FOR EACH ROW EXECUTE FUNCTION immutable_entry();
DROP TRIGGER IF EXISTS journal_line_immutable ON journal_line;
CREATE TRIGGER journal_line_immutable BEFORE UPDATE OR DELETE ON journal_line
    FOR EACH ROW EXECUTE FUNCTION immutable_entry();

CREATE TABLE IF NOT EXISTS receipt (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    supplier_id bigint NOT NULL REFERENCES supplier,
    warehouse_id bigint NOT NULL REFERENCES location,
    supplier_ref text NOT NULL,
    business_date date NOT NULL,
    opening boolean NOT NULL DEFAULT false,
    UNIQUE (supplier_id, supplier_ref)
);
CREATE TABLE IF NOT EXISTS receipt_line (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    receipt_id bigint NOT NULL REFERENCES receipt,
    product_id bigint NOT NULL REFERENCES product,
    batch text NOT NULL,
    expiry date,
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_purchase numeric(14,4) NOT NULL CHECK (unit_purchase >= 0),
    unit_landed numeric(14,4) NOT NULL CHECK (unit_landed >= 0),
    input_tax numeric(14,4) NOT NULL CHECK (input_tax >= 0)
);
CREATE TABLE IF NOT EXISTS sr_shift (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    employee_id bigint NOT NULL REFERENCES employee,
    warehouse_id bigint NOT NULL REFERENCES location,
    business_date date NOT NULL,
    closed_at timestamptz,
    counted_cash numeric(14,4),
    expected_cash numeric(14,4),
    note text NOT NULL DEFAULT '',
    UNIQUE (employee_id, business_date)
);
CREATE UNIQUE INDEX IF NOT EXISTS sr_one_open_shift_idx ON sr_shift (employee_id)
    WHERE closed_at IS NULL;
CREATE TABLE IF NOT EXISTS stock_box (
    id uuid PRIMARY KEY,
    receipt_line_id bigint NOT NULL REFERENCES receipt_line,
    capacity integer NOT NULL CHECK (capacity > 0),
    remaining integer NOT NULL CHECK (remaining BETWEEN 0 AND capacity),
    opened boolean NOT NULL,
    location_id bigint NOT NULL REFERENCES location,
    label_version_id bigint REFERENCES price_version,
    label_price numeric(14,4),
    CHECK (remaining = capacity OR opened)
);
CREATE INDEX IF NOT EXISTS stock_box_location_idx ON stock_box (location_id, receipt_line_id)
    WHERE remaining > 0;
CREATE TABLE IF NOT EXISTS stock_event (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    box_id uuid NOT NULL REFERENCES stock_box,
    business_date date NOT NULL,
    reason text NOT NULL,
    ref text NOT NULL,
    quantity integer NOT NULL CHECK (quantity > 0),
    from_location bigint REFERENCES location,
    to_location bigint REFERENCES location,
    shift_id bigint REFERENCES sr_shift,
    actor_id bigint NOT NULL REFERENCES app_user,
    CHECK (from_location IS NOT NULL OR to_location IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS stock_event_box_idx ON stock_event (box_id, id);
CREATE INDEX IF NOT EXISTS stock_event_shift_idx ON stock_event (shift_id, reason);
CREATE TABLE IF NOT EXISTS sales_order (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id bigint NOT NULL REFERENCES customer,
    employee_id bigint REFERENCES employee,
    business_date date NOT NULL,
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','fulfilled','cancelled'))
);
CREATE TABLE IF NOT EXISTS sales_order_line (
    order_id bigint NOT NULL REFERENCES sales_order,
    product_id bigint NOT NULL REFERENCES product,
    quantity integer NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (order_id, product_id)
);
CREATE TABLE IF NOT EXISTS invoice (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id bigint NOT NULL REFERENCES customer,
    location_id bigint NOT NULL REFERENCES location,
    shift_id bigint REFERENCES sr_shift,
    order_id bigint REFERENCES sales_order,
    business_date date NOT NULL,
    due_date date NOT NULL CHECK (due_date >= business_date),
    subtotal numeric(14,4) NOT NULL CHECK (subtotal >= 0),
    tax numeric(14,4) NOT NULL CHECK (tax >= 0),
    total numeric(14,4) GENERATED ALWAYS AS (subtotal + tax) STORED,
    cancelled_at timestamptz
);
CREATE INDEX IF NOT EXISTS invoice_customer_idx ON invoice (customer_id, due_date);
CREATE INDEX IF NOT EXISTS invoice_shift_idx ON invoice (shift_id);
CREATE UNIQUE INDEX IF NOT EXISTS invoice_active_order_idx ON invoice (order_id)
    WHERE cancelled_at IS NULL AND order_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS invoice_line (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    invoice_id bigint NOT NULL REFERENCES invoice,
    box_id uuid NOT NULL REFERENCES stock_box,
    quantity integer NOT NULL CHECK (quantity > 0),
    free_qty integer NOT NULL DEFAULT 0 CHECK (free_qty BETWEEN 0 AND quantity),
    unit_price numeric(14,4) NOT NULL CHECK (unit_price >= 0),
    unit_cost numeric(14,4) NOT NULL CHECK (unit_cost >= 0),
    tax numeric(14,4) NOT NULL CHECK (tax >= 0),
    price_version_id bigint NOT NULL REFERENCES price_version,
    offer_id bigint REFERENCES offer,
    was_opened boolean NOT NULL,
    UNIQUE (invoice_id, box_id)
);
CREATE TABLE IF NOT EXISTS payment (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id bigint NOT NULL REFERENCES customer,
    invoice_id bigint REFERENCES invoice,
    shift_id bigint REFERENCES sr_shift,
    business_date date NOT NULL,
    kind text NOT NULL CHECK (kind IN ('collection','advance','apply_advance','refund')),
    method text NOT NULL CHECK (method IN ('cash','bank','mobile','advance')),
    amount numeric(14,4) NOT NULL CHECK (amount > 0),
    reference text NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS payment_invoice_idx ON payment (invoice_id, kind);
CREATE INDEX IF NOT EXISTS payment_shift_idx ON payment (shift_id, method);
CREATE TABLE IF NOT EXISTS sales_return (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    invoice_line_id bigint NOT NULL REFERENCES invoice_line,
    stock_box_id uuid NOT NULL UNIQUE REFERENCES stock_box,
    business_date date NOT NULL,
    quantity integer NOT NULL CHECK (quantity > 0),
    paid_qty integer NOT NULL CHECK (paid_qty BETWEEN 0 AND quantity),
    reason text NOT NULL CHECK (reason IN ('customer_return','damage','expired')),
    net_credit numeric(14,4) NOT NULL CHECK (net_credit >= 0),
    tax_credit numeric(14,4) NOT NULL CHECK (tax_credit >= 0)
);
CREATE INDEX IF NOT EXISTS sales_return_line_idx ON sales_return (invoice_line_id);
CREATE TABLE IF NOT EXISTS supplier_claim (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    box_id uuid NOT NULL REFERENCES stock_box,
    business_date date NOT NULL,
    kind text NOT NULL CHECK (kind IN ('return','adjustment','writeoff')),
    quantity integer NOT NULL CHECK (quantity > 0),
    credit_amount numeric(14,4) NOT NULL CHECK (credit_amount >= 0),
    reference text NOT NULL,
    UNIQUE (box_id, kind, reference)
);
CREATE TABLE IF NOT EXISTS loan (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id bigint NOT NULL REFERENCES customer,
    issued_on date NOT NULL,
    principal numeric(14,4) NOT NULL CHECK (principal > 0),
    agreed_fee numeric(14,4) NOT NULL CHECK (agreed_fee >= 0)
);
CREATE TABLE IF NOT EXISTS loan_installment (
    loan_id bigint NOT NULL REFERENCES loan,
    number integer NOT NULL CHECK (number > 0),
    due_on date NOT NULL,
    principal numeric(14,4) NOT NULL CHECK (principal >= 0),
    fee numeric(14,4) NOT NULL CHECK (fee >= 0),
    principal_paid numeric(14,4) NOT NULL DEFAULT 0 CHECK (principal_paid BETWEEN 0 AND principal),
    fee_paid numeric(14,4) NOT NULL DEFAULT 0 CHECK (fee_paid BETWEEN 0 AND fee),
    PRIMARY KEY (loan_id, number)
);
CREATE TABLE IF NOT EXISTS loan_payment (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loan_id bigint NOT NULL REFERENCES loan,
    business_date date NOT NULL,
    principal numeric(14,4) NOT NULL CHECK (principal >= 0),
    fee numeric(14,4) NOT NULL CHECK (fee >= 0)
);
CREATE TABLE IF NOT EXISTS cash_operation (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    business_date date NOT NULL,
    kind text NOT NULL,
    amount numeric(14,4) NOT NULL CHECK (amount > 0),
    reference text NOT NULL
);
CREATE TABLE IF NOT EXISTS opening_batch (
    reference text PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE IF NOT EXISTS backup_job (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scheduled_for date UNIQUE,
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    status text NOT NULL CHECK (status IN ('running','success','failed')),
    path text NOT NULL DEFAULT '',
    detail text NOT NULL DEFAULT ''
);

CREATE OR REPLACE VIEW stock_detail AS
SELECT b.id AS box_id, p.id AS product_id, p.sku, p.name AS product,
       r.batch, r.expiry, b.capacity, b.remaining, b.opened, b.location_id,
       l.code AS location, l.kind, r.unit_landed, b.label_price, recv.supplier_id
FROM stock_box b
JOIN receipt_line r ON r.id = b.receipt_line_id
JOIN receipt recv ON recv.id = r.receipt_id
JOIN product p ON p.id = r.product_id
JOIN location l ON l.id = b.location_id;

CREATE OR REPLACE VIEW invoice_due AS
SELECT i.*, greatest(i.total - COALESCE(p.paid, 0) - COALESCE(r.credited, 0), 0) AS balance
FROM invoice i
LEFT JOIN LATERAL (
    SELECT sum(amount) AS paid FROM payment
    WHERE invoice_id = i.id AND kind IN ('collection','apply_advance')
) p ON true
LEFT JOIN LATERAL (
    SELECT sum(sr.net_credit + sr.tax_credit) AS credited
    FROM sales_return sr JOIN invoice_line il ON il.id = sr.invoice_line_id
    WHERE il.invoice_id = i.id
) r ON true
WHERE i.cancelled_at IS NULL;

CREATE OR REPLACE VIEW trial_balance AS
SELECT a.code, a.name, a.kind, COALESCE(sum(jl.debit), 0) AS debit,
       COALESCE(sum(jl.credit), 0) AS credit, COALESCE(sum(jl.debit - jl.credit), 0) AS balance
FROM account a LEFT JOIN journal_line jl ON jl.account_code = a.code
GROUP BY a.code, a.name, a.kind;

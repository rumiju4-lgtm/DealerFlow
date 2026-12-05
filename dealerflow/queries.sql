-- name: overview
SELECT
  (SELECT count(*) FROM invoice WHERE business_date=%(start)s AND cancelled_at IS NULL) AS invoices,
  (SELECT COALESCE(sum(total),0) FROM invoice WHERE business_date=%(start)s AND cancelled_at IS NULL) AS sales_total,
  (SELECT COALESCE(sum(debit-credit),0) FROM journal_line WHERE account_code='1100') AS trade_due,
  (SELECT COALESCE(sum(remaining),0) FROM stock_detail WHERE kind='warehouse') AS warehouse_pieces,
  (SELECT count(*) FROM sr_shift WHERE closed_at IS NULL) AS open_shifts,
  (SELECT count(*) FROM stock_detail WHERE kind='warehouse' AND remaining>0
    AND expiry BETWEEN %(start)s::date AND %(start)s::date + 30) AS near_expiry;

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

-- name: stock
SELECT sku, product, location, kind, batch, expiry,
       count(*) FILTER (WHERE NOT opened AND remaining=capacity) AS intact_cartons,
       COALESCE(sum(remaining) FILTER (WHERE opened),0) AS loose,
       sum(remaining) AS pieces, sum(remaining * unit_landed) AS stock_value
FROM stock_detail WHERE remaining>0
GROUP BY sku,product,location,kind,batch,expiry
ORDER BY location,sku,expiry NULLS LAST;

-- name: boxes
SELECT box_id, sku, product, location, batch, expiry, capacity, remaining, opened, label_price
FROM stock_detail WHERE remaining>0 ORDER BY location,sku,expiry NULLS LAST,box_id;

-- name: shifts
SELECT s.id, s.business_date, e.code, e.name, l.code AS warehouse, s.closed_at, s.counted_cash,
       COALESCE(m.issued,0) AS issued, COALESCE(m.sold,0) AS sold, COALESCE(m.returned,0) AS returned,
       COALESCE(p.cash,0) AS expected_cash, COALESCE(p.bank,0) AS bank, COALESCE(p.mobile,0) AS mobile,
       s.counted_cash - COALESCE(p.cash,0) AS cash_variance, s.note
FROM sr_shift s JOIN employee e ON e.id=s.employee_id JOIN location l ON l.id=s.warehouse_id
LEFT JOIN LATERAL (
   SELECT sum(quantity) FILTER (WHERE reason='issue') AS issued,
          COALESCE(sum(quantity) FILTER (WHERE reason='sale'),0)
              - COALESCE(sum(quantity) FILTER (WHERE reason='void'),0) AS sold,
          sum(quantity) FILTER (WHERE reason='return_sr') AS returned
   FROM stock_event e WHERE e.shift_id=s.id
) m ON true
LEFT JOIN LATERAL (
   SELECT sum(CASE WHEN kind='refund' THEN -amount ELSE amount END) FILTER (WHERE method='cash') AS cash,
          sum(CASE WHEN kind='refund' THEN -amount ELSE amount END) FILTER (WHERE method='bank') AS bank,
          sum(CASE WHEN kind='refund' THEN -amount ELSE amount END) FILTER (WHERE method='mobile') AS mobile
   FROM payment p WHERE p.shift_id=s.id
) p ON true
WHERE s.business_date BETWEEN %(start)s AND %(end)s ORDER BY s.business_date DESC,s.id DESC;

-- name: customers
SELECT c.code,c.name,c.tier,c.credit_limit,
       COALESCE(sum(l.debit-l.credit) FILTER (WHERE l.account_code='1100'),0) AS trade_due,
       COALESCE(sum(l.credit-l.debit) FILTER (WHERE l.account_code='2100'),0) AS advance,
       COALESCE(sum(l.debit-l.credit) FILTER (WHERE l.account_code='1110'),0) AS loan_principal,
       COALESCE(a.overdue,0) AS overdue, a.oldest_due
FROM customer c LEFT JOIN journal_line l ON l.customer_id=c.id
LEFT JOIN LATERAL (
   SELECT sum(balance) AS overdue,min(due_date) AS oldest_due FROM invoice_due
   WHERE customer_id=c.id AND balance>0 AND due_date<%(end)s
) a ON true
GROUP BY c.id,a.overdue,a.oldest_due ORDER BY c.code;

-- name: suppliers
SELECT s.code,s.name,COALESCE(sum(l.credit-l.debit),0) AS supplier_due
FROM supplier s LEFT JOIN journal_line l ON l.supplier_id=s.id GROUP BY s.id ORDER BY s.code;

-- name: aging
SELECT c.code,c.name,i.id,i.business_date,i.due_date,i.total,i.balance,
       greatest(%(end)s::date-i.due_date,0) AS days_overdue,
       CASE WHEN i.due_date>= %(end)s::date THEN 'current'
            WHEN %(end)s::date-i.due_date<=30 THEN '1–30'
            WHEN %(end)s::date-i.due_date<=60 THEN '31–60' ELSE '60+' END AS aging
FROM invoice_due i JOIN customer c ON c.id=i.customer_id
WHERE i.balance>0 ORDER BY i.due_date,i.id;

-- name: loans
SELECT l.id,c.code,c.name,l.issued_on,i.number,i.due_on,i.principal,i.fee,
       i.principal_paid,i.fee_paid,i.principal+i.fee-i.principal_paid-i.fee_paid AS balance
FROM loan l JOIN customer c ON c.id=l.customer_id JOIN loan_installment i ON i.loan_id=l.id
ORDER BY l.id DESC,i.number;

-- name: prices
SELECT v.id,p.sku,p.name,v.purchase_cost,v.overhead,v.purchase_cost+v.overhead AS full_cost,
       v.tax_pct,v.margin_pct,v.retail,v.wholesale,v.sr,
       round(v.retail*(1+v.tax_pct/100),4) AS new_price, v.approved_at
FROM price_version v JOIN product p ON p.id=v.product_id ORDER BY p.sku,v.id DESC;

-- name: offers
SELECT o.id,p.sku,c.code,o.start_on,o.end_on,o.discount_pct,o.buy_qty,o.free_qty,o.approved_at
FROM offer o JOIN product p ON p.id=o.product_id LEFT JOIN customer c ON c.id=o.customer_id
ORDER BY o.id DESC;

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

-- name: performance
WITH score AS (
    SELECT e.code,e.name,k.period,k.salary_snapshot,k.sales_target,k.sales_actual,k.collection_pct,
           k.accuracy_pct,k.attendance_pct,k.supervisor_pct,k.damage_pct,
           round(least(100,k.sales_actual*100/k.sales_target)*0.40 + k.collection_pct*0.25 +
                 k.accuracy_pct*0.10 + k.attendance_pct*0.10 + k.supervisor_pct*0.10 +
                 (100-k.damage_pct)*0.05,2) AS score
    FROM kpi k JOIN employee e ON e.id=k.employee_id
    WHERE k.period BETWEEN date_trunc('month',%(start)s::date)::date AND %(end)s
)
SELECT *, score>=85 AS bonus_eligible,
       round(salary_snapshot * CASE WHEN score>=85 THEN 0.10 ELSE 0 END,4) AS bonus,
       round(salary_snapshot * CASE WHEN score>=90 THEN 0.05 ELSE 0 END,4) AS increment
FROM score ORDER BY period DESC,score DESC,code;

-- name: trial
SELECT * FROM trial_balance ORDER BY code;

-- name: balance_sheet
SELECT a.code,a.name,a.kind,COALESCE(sum(l.debit-l.credit),0) AS balance
FROM account a LEFT JOIN journal_line l ON l.account_code=a.code
  AND EXISTS (SELECT 1 FROM journal j WHERE j.id=l.journal_id AND j.business_date<=%(end)s)
WHERE a.kind IN ('asset','liability','equity') GROUP BY a.code,a.name,a.kind
UNION ALL
SELECT '3999','Cumulative earnings','equity',COALESCE(sum(l.debit-l.credit),0)
FROM journal_line l JOIN journal j ON j.id=l.journal_id JOIN account a ON a.code=l.account_code
WHERE a.kind IN ('revenue','expense') AND j.business_date<=%(end)s
ORDER BY code;

-- name: cashbook
WITH cash_entries AS (
    SELECT j.id,j.business_date,j.memo,l.account_code,a.name,l.debit,l.credit,l.id AS line_id,
           sum(l.debit-l.credit) OVER (PARTITION BY l.account_code ORDER BY j.business_date,j.id,l.id) AS balance
    FROM journal_line l JOIN journal j ON j.id=l.journal_id JOIN account a ON a.code=l.account_code
    WHERE l.account_code IN ('1000','1010','1020') AND j.business_date<=%(end)s
)
SELECT id,business_date,memo,account_code,name,debit,credit,balance FROM cash_entries
WHERE business_date>=%(start)s ORDER BY business_date DESC,id DESC,line_id DESC;

-- name: ledger
SELECT j.id,j.business_date,j.source,j.source_id,j.memo,a.code AS account_code,a.name,l.debit,l.credit,
       c.code AS customer,s.code AS supplier
FROM journal j JOIN journal_line l ON l.journal_id=j.id JOIN account a ON a.code=l.account_code
LEFT JOIN customer c ON c.id=l.customer_id LEFT JOIN supplier s ON s.id=l.supplier_id
WHERE j.business_date BETWEEN %(start)s AND %(end)s ORDER BY j.id DESC,l.id;

-- name: receipts
SELECT r.id,r.business_date,r.supplier_ref,s.code AS supplier,l.code AS warehouse,
       sum(rl.quantity) AS pieces,sum(rl.unit_landed * rl.quantity) AS stock_value,r.opening
FROM receipt r JOIN receipt_line rl ON rl.receipt_id=r.id
JOIN supplier s ON s.id=r.supplier_id JOIN location l ON l.id=r.warehouse_id
WHERE r.business_date BETWEEN %(start)s AND %(end)s GROUP BY r.id,s.code,l.code ORDER BY r.id DESC;

-- name: invoices
SELECT i.id,i.business_date,i.due_date,c.code AS customer,c.name,l.code AS location,
       i.subtotal,i.tax,i.total,coalesce(d.balance,0) AS balance,i.cancelled_at
FROM invoice i JOIN customer c ON c.id=i.customer_id JOIN location l ON l.id=i.location_id
LEFT JOIN invoice_due d ON d.id=i.id
WHERE i.business_date BETWEEN %(start)s AND %(end)s ORDER BY i.id DESC;

-- name: invoice_lines
SELECT il.id,il.invoice_id,p.sku,p.name,il.box_id,il.quantity,il.free_qty,il.unit_price,il.tax
FROM invoice_line il JOIN invoice i ON i.id=il.invoice_id JOIN stock_box b ON b.id=il.box_id
JOIN receipt_line rl ON rl.id=b.receipt_line_id JOIN product p ON p.id=rl.product_id
WHERE i.business_date BETWEEN %(start)s AND %(end)s ORDER BY il.invoice_id DESC,il.id;

-- name: orders
SELECT o.id,o.business_date,c.code AS customer,e.code AS employee,o.status,p.sku,ol.quantity
FROM sales_order o JOIN customer c ON c.id=o.customer_id LEFT JOIN employee e ON e.id=o.employee_id
JOIN sales_order_line ol ON ol.order_id=o.id JOIN product p ON p.id=ol.product_id
WHERE o.business_date BETWEEN %(start)s AND %(end)s ORDER BY o.id DESC,p.sku;

-- name: movement
SELECT e.id,e.business_date,e.box_id,e.reason,e.ref,e.quantity,src.code AS source,dst.code AS destination,e.shift_id
FROM stock_event e LEFT JOIN location src ON src.id=e.from_location LEFT JOIN location dst ON dst.id=e.to_location
WHERE e.business_date BETWEEN %(start)s AND %(end)s ORDER BY e.id DESC;

-- name: expenses
SELECT j.business_date,j.source,j.memo,l.account_code,a.name,l.debit-l.credit AS amount
FROM journal j JOIN journal_line l ON l.journal_id=j.id JOIN account a ON a.code=l.account_code
WHERE a.kind IN ('revenue','expense') AND j.business_date BETWEEN %(start)s AND %(end)s ORDER BY j.id DESC,l.id;

-- name: backups
SELECT id,scheduled_for,started_at,status,path,detail FROM backup_job ORDER BY id DESC;

-- name: audit
SELECT e.id,e.happened_at,u.username,e.operation,e.entity,e.reference,e.detail
FROM audit_event e JOIN app_user u ON u.id=e.user_id ORDER BY e.id DESC;

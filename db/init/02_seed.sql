-- Deterministic synthetic data (setseed) so demo answers are reproducible.
SELECT setseed(0.42);

INSERT INTO customers (full_name, city, segment, signup_date)
SELECT
    'Customer ' || g,
    (ARRAY['Karachi', 'Lahore', 'Islamabad', 'Rawalpindi', 'Faisalabad', 'Peshawar', 'Multan', 'Quetta'])
        [1 + floor(random() * 8)::int],
    (ARRAY['retail', 'retail', 'retail', 'premium', 'business'])[1 + floor(random() * 5)::int],
    DATE '2022-01-01' + floor(random() * 1095)::int
FROM generate_series(1, 500) AS g;

INSERT INTO accounts (customer_id, account_type, status, opened_at)
SELECT
    c.customer_id,
    CASE WHEN c.segment = 'business' THEN 'business'
         WHEN random() < 0.6 THEN 'level1' ELSE 'level2' END,
    (ARRAY['active', 'active', 'active', 'active', 'dormant', 'closed'])[1 + floor(random() * 6)::int],
    c.signup_date + floor(random() * 30)::int
FROM customers c
-- "+ c.customer_id * 0" correlates the call so random() is re-evaluated per customer.
CROSS JOIN LATERAL generate_series(1, 1 + floor(random() * 2)::int + c.customer_id * 0) AS n;

INSERT INTO merchants (name, category)
SELECT
    m.category_name || ' Merchant ' || m.n,
    m.category_name
FROM (
    SELECT n, (ARRAY['grocery', 'fuel', 'utilities', 'telecom', 'food', 'travel', 'fashion', 'electronics'])
                [1 + ((n - 1) % 8)] AS category_name
    FROM generate_series(1, 40) AS n
) AS m;

INSERT INTO transactions (account_id, merchant_id, amount_pkr, channel, status, created_at)
SELECT
    a.account_id,
    CASE WHEN ch IN ('card', 'bill_payment') THEN 1 + floor(random() * 40)::int END,
    round((CASE ch
        WHEN 'raast' THEN 500 + random() * 50000
        WHEN 'ibft' THEN 1000 + random() * 80000
        WHEN 'card' THEN 200 + random() * 15000
        WHEN 'bill_payment' THEN 800 + random() * 12000
        ELSE 100 + random() * 5000 END)::numeric, 2),
    ch,
    (ARRAY['completed', 'completed', 'completed', 'completed', 'completed', 'completed',
           'completed', 'completed', 'failed', 'reversed'])[1 + floor(random() * 10)::int],
    -- UTC anchor + 364 days keeps every row inside calendar-year 2025 in any session time zone east of UTC.
    TIMESTAMPTZ '2025-01-01 00:00:00+00' + (random() * interval '364 days')
FROM (
    SELECT
        1 + floor(random() * (SELECT count(*) FROM accounts))::int AS account_id,
        (ARRAY['raast', 'raast', 'raast', 'ibft', 'card', 'card', 'bill_payment', 'wallet'])
            [1 + floor(random() * 8)::int] AS ch
    FROM generate_series(1, 20000) AS g
) AS t
JOIN accounts a ON a.account_id = t.account_id;

ANALYZE;

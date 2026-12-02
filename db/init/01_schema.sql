-- Demo analytics schema for a fictional digital bank ("NovaPay").
-- Table/column comments are introspected by the agent and used for schema linking,
-- so they double as documentation for the LLM.

CREATE TABLE customers (
    customer_id  SERIAL PRIMARY KEY,
    full_name    TEXT NOT NULL,
    city         TEXT NOT NULL,
    segment      TEXT NOT NULL CHECK (segment IN ('retail', 'premium', 'business')),
    signup_date  DATE NOT NULL
);
COMMENT ON TABLE customers IS 'Bank customers (one row per person or business)';
COMMENT ON COLUMN customers.city IS 'Home city, e.g. Karachi, Lahore, Islamabad';
COMMENT ON COLUMN customers.segment IS 'Customer segment: retail | premium | business';
COMMENT ON COLUMN customers.signup_date IS 'Date the customer joined the bank';

CREATE TABLE accounts (
    account_id    SERIAL PRIMARY KEY,
    customer_id   INT NOT NULL REFERENCES customers (customer_id),
    account_type  TEXT NOT NULL CHECK (account_type IN ('level1', 'level2', 'business')),
    status        TEXT NOT NULL CHECK (status IN ('active', 'dormant', 'closed')),
    opened_at     DATE NOT NULL
);
COMMENT ON TABLE accounts IS 'Customer bank accounts; a customer can hold several accounts';
COMMENT ON COLUMN accounts.account_type IS 'Account level: level1 | level2 | business';
COMMENT ON COLUMN accounts.status IS 'Account status: active | dormant | closed';

CREATE TABLE merchants (
    merchant_id  SERIAL PRIMARY KEY,
    name         TEXT NOT NULL,
    category     TEXT NOT NULL
);
COMMENT ON TABLE merchants IS 'Merchants / billers that receive card and bill payments';
COMMENT ON COLUMN merchants.category IS 'Merchant category: grocery, fuel, utilities, telecom, food, travel, fashion, electronics';

CREATE TABLE transactions (
    transaction_id  BIGSERIAL PRIMARY KEY,
    account_id      INT NOT NULL REFERENCES accounts (account_id),
    merchant_id     INT REFERENCES merchants (merchant_id),
    amount_pkr      NUMERIC(12, 2) NOT NULL CHECK (amount_pkr > 0),
    channel         TEXT NOT NULL CHECK (channel IN ('raast', 'ibft', 'card', 'bill_payment', 'wallet')),
    status          TEXT NOT NULL CHECK (status IN ('completed', 'failed', 'reversed', 'pending')),
    created_at      TIMESTAMPTZ NOT NULL
);
COMMENT ON TABLE transactions IS 'Payments and transfers (spend, volume, revenue) made from accounts';
COMMENT ON COLUMN transactions.merchant_id IS 'Set for card and bill payments; NULL for person-to-person transfers';
COMMENT ON COLUMN transactions.amount_pkr IS 'Transaction amount in Pakistani rupees (PKR)';
COMMENT ON COLUMN transactions.channel IS 'Payment channel: raast | ibft | card | bill_payment | wallet';
COMMENT ON COLUMN transactions.status IS 'Outcome: completed | failed | reversed | pending';
COMMENT ON COLUMN transactions.created_at IS 'Timestamp when the transaction was initiated';

CREATE INDEX idx_transactions_created_at ON transactions (created_at);
CREATE INDEX idx_transactions_account ON transactions (account_id);
CREATE INDEX idx_transactions_merchant ON transactions (merchant_id);
CREATE INDEX idx_accounts_customer ON accounts (customer_id);

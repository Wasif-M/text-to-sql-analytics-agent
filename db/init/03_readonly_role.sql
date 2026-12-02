-- Least-privilege role used by the agent. Even if every application-level check failed,
-- this role cannot modify data.
-- NOTE: demo credentials for local docker only — use a secret manager in real deployments.
CREATE ROLE analyst_ro LOGIN PASSWORD 'analyst_ro_pw';
GRANT CONNECT ON DATABASE analytics TO analyst_ro;
GRANT USAGE ON SCHEMA public TO analyst_ro;
GRANT SELECT ON customers, accounts, merchants, transactions TO analyst_ro;
ALTER ROLE analyst_ro SET default_transaction_read_only = on;
ALTER ROLE analyst_ro SET statement_timeout = '10s';

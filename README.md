# Text-to-SQL Analytics Agent

A LangGraph agent that lets non-technical teams ask business questions in plain English.
It retrieves the relevant schema and generates SQL, then statically validates the query
before running it read-only on PostgreSQL. If the query fails, it repairs itself. It
returns the rows, a Pandas summary, an automatic Matplotlib chart and a short narrative,
all through a FastAPI endpoint.

[![CI](https://github.com/Wasif-M/text-to-sql-analytics-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Wasif-M/text-to-sql-analytics-agent/actions/workflows/ci.yml)

## Features

| Capability | Implementation |
|---|---|
| Agent loop | **LangGraph**: schema retrieval → generate → validate → execute → analyse, with bounded retries |
| Schema linking | BM25 over table/column names and DB comments, plus foreign-key neighbours, so only relevant DDL goes into the prompt |
| Few-shot prompting | Most similar verified question→SQL pairs chosen per question |
| Self-correction | Guard rejections and database errors go back to the LLM along with the failed SQL |
| SQL safety | **sqlglot** AST guard: single SELECT only, no DML/DDL (even inside CTEs), table allow-list, denied functions, enforced `LIMIT` |
| Database hardening | SELECT-only Postgres role, `READ ONLY` transactions, `statement_timeout`, row cap |
| Analytics | Pandas summaries (type coercion, stats) and Matplotlib line/bar charts returned as base64 PNG |
| API | **FastAPI** with API-key auth, `/v1/query`, `/v1/schema`, request IDs and JSON logs |
| Deployment | Docker image (non-root, healthcheck) and docker-compose with a seeded Postgres |
| Quality | 46 tests (unit, graph-loop and real PostgreSQL integration), ruff, GitHub Actions running against a Postgres service |

## Architecture

```mermaid
flowchart LR
    Q([POST /v1/query]) --> S[retrieve_schema<br/>BM25 schema linking<br/>+ few-shot selection]
    S --> G[generate_sql<br/>LLM structured output]
    G -- unanswerable --> R([refused])
    G --> V[validate_sql<br/>sqlglot AST guard]
    V -- error, retries left --> G
    V --> E[execute_sql<br/>read-only txn + timeout]
    E -- DB error, retries left --> G
    V -- retries exhausted --> F([failed])
    E -- retries exhausted --> F
    E --> A[analyze<br/>Pandas summary + chart + narrative]
    A --> OK([ok])
```

### Why it's safe to point at a production replica

An LLM-written query has three independent layers between it and your data:

1. **Static AST guard** (`validation/sql_guard.py`). The SQL is parsed, not regex-matched, so
   comments, casing or a `DELETE` hidden inside a CTE cannot get through. Only allow-listed
   tables can be read, and the result is always row-limited.
2. **Least-privilege role** (`db/init/03_readonly_role.sql`). `analyst_ro` has SELECT grants
   only and `default_transaction_read_only = on`.
3. **Per-query sandbox** (`db/executor.py`). Each query runs inside `SET TRANSACTION READ ONLY`
   with `SET LOCAL statement_timeout`, and is always rolled back.

The integration tests check layers 2 and 3 *without* the guard, so each layer holds up on
its own.

## Project layout

```
src/sql_agent/
├── analytics/     # summarizer (Pandas), charts (Matplotlib)
├── api/           # FastAPI app factory, routes, schemas, auth
├── db/            # engine, schema catalog (introspection), read-only executor
├── graph/         # LangGraph state, prompts, LLM services, nodes, builder
├── retrieval/     # BM25 schema linking, few-shot selection
├── validation/    # sqlglot SQL guard
├── config.py      # pydantic-settings
├── container.py   # composition root
├── llm.py         # Groq / OpenAI / Ollama factory
└── service.py     # application service
db/init/           # schema (with comments), deterministic seed data, read-only role
data/              # few-shot examples
tests/             # guard, retrieval, analytics, graph loop, API, Postgres integration
```

## Quick start

```bash
cp .env.example .env            # set GROQ_API_KEY
docker compose up --build       # Postgres (seeded) + API on :8000
```

Local development:

```bash
python -m venv .venv && source .venv/bin/activate
make install
make db                         # seeded Postgres in Docker
make run                        # http://localhost:8000/docs
```

## API

```bash
curl -s localhost:8000/v1/query -H 'Content-Type: application/json' \
  -d '{"question": "Which 5 merchant categories had the highest card spend?"}'
```

```jsonc
{
  "status": "ok",
  "answer": "Electronics led card spend with PKR …, followed by …",
  "sql": "SELECT m.category, SUM(t.amount_pkr) AS total_spend_pkr FROM transactions t JOIN merchants m … LIMIT 5",
  "attempts": 1,
  "columns": ["category", "total_spend_pkr"],
  "rows": [{"category": "electronics", "total_spend_pkr": 1234567.89}, …],
  "summary": {"row_count": 5, "numeric_stats": {…}},
  "chart": {"kind": "bar", "x": "category", "y": "total_spend_pkr", "png_base64": "iVBORw0…"}
}
```

Set `APP_API_KEY` to require an `X-API-Key` header. `GET /v1/schema` lists the tables and
columns the agent can query.

## Testing

```bash
make test               # unit + graph tests on SQLite (no API keys needed)
make test-integration   # adds PostgreSQL tests: read-only role, timeout, real queries
```

## Extending

- **Add a table:** create it with `COMMENT`s, grant SELECT to `analyst_ro`, and add it to
  `APP_ALLOWED_TABLES`.
- **Better accuracy:** add verified pairs to `data/few_shot_examples.json`. The selector picks
  them up automatically.
- **Row-level security:** combine with Postgres RLS policies to scope data per business unit.

## License

MIT

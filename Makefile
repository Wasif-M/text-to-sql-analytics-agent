.PHONY: install db run test test-integration lint format typecheck docker-up

TEST_DATABASE_URL ?= postgresql+psycopg://analyst_ro:analyst_ro_pw@localhost:5432/analytics

install:
	pip install -e ".[postgres,groq,dev]"

db:
	docker compose up -d db

run:
	uvicorn sql_agent.api.main:app --reload --port 8000

test:
	pytest --cov=sql_agent --cov-report=term-missing

test-integration: db
	TEST_DATABASE_URL=$(TEST_DATABASE_URL) pytest tests/test_postgres_integration.py -v

lint:
	ruff check .
	ruff format --check .

format:
	ruff format .
	ruff check --fix .

typecheck:
	mypy src

docker-up:
	docker compose up --build

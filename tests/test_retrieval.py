from __future__ import annotations

from sql_agent.db import SchemaCatalog
from sql_agent.retrieval import FewShotExample, FewShotSelector, SchemaRetriever, tokenize


def test_catalog_only_exposes_allowed_tables(catalog: SchemaCatalog) -> None:
    assert set(catalog.tables) == {"customers", "accounts", "merchants", "transactions"}
    assert "audit_log" not in catalog.render(list(catalog.tables))


def test_catalog_records_foreign_keys(catalog: SchemaCatalog) -> None:
    txn = catalog.get("transactions")
    assert txn is not None
    assert ("account_id", "accounts", "account_id") in txn.foreign_keys
    assert {"accounts", "merchants"} <= txn.related_tables
    assert "FOREIGN KEY (account_id) REFERENCES accounts(account_id)" in txn.to_ddl()


def test_tokenize_singularises_and_expands_synonyms() -> None:
    tokens = tokenize("Top merchants by spend")
    assert "merchant" in tokens
    assert "amount" in tokens


def test_schema_retriever_links_tables_and_neighbours(catalog: SchemaCatalog) -> None:
    tables = SchemaRetriever(catalog, top_k=1).retrieve("which merchant category has most spend")
    assert tables[0] == "transactions"
    assert "merchants" in tables  # FK neighbour pulled in for the join


def test_schema_retriever_falls_back_to_all_tables(catalog: SchemaCatalog) -> None:
    assert len(SchemaRetriever(catalog).retrieve("hello there")) == 4


def test_few_shot_selects_most_similar() -> None:
    selector = FewShotSelector(
        [
            FewShotExample("monthly transaction volume", "SELECT 1"),
            FewShotExample("active customers per city", "SELECT 2"),
        ],
        k=1,
    )
    assert selector.select("customers in each city")[0].sql == "SELECT 2"

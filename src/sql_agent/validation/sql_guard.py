"""AST-based SQL guard (sqlglot).

Parsing into an AST — rather than regex-matching keywords — means comments, casing tricks,
string literals and nested CTEs cannot smuggle a write past the check.

Rules
  * exactly one statement, and it must be a query (SELECT / set operation)
  * no DML/DDL/command nodes anywhere in the tree (incl. inside CTEs)
  * no ``SELECT ... INTO`` and no dangerous server-side functions
  * every referenced table must be on the allow-list
  * the result is always row-limited (missing LIMIT added, oversized LIMIT capped)
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

_FORBIDDEN_NODES: tuple[type[exp.Expression], ...] = tuple(
    node
    for node in (
        getattr(exp, name, None)
        for name in (
            "Insert",
            "Update",
            "Delete",
            "Merge",
            "Drop",
            "Create",
            "Alter",
            "TruncateTable",
            "Command",
            "Grant",
            "Copy",
            "Into",
            "Set",
            "Transaction",
            "Commit",
            "Rollback",
            "Pragma",
        )
    )
    if isinstance(node, type)
)

_DENIED_FUNCTIONS: frozenset[str] = frozenset(
    {
        "pg_sleep",
        "pg_read_file",
        "pg_read_binary_file",
        "pg_ls_dir",
        "pg_terminate_backend",
        "pg_cancel_backend",
        "lo_import",
        "lo_export",
        "dblink",
        "dblink_exec",
        "set_config",
        "current_setting",
        "load_extension",
    }
)

_FENCE = re.compile(r"^```(?:sql)?\s*|\s*```$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ValidationResult:
    ok: bool
    sql: str | None = None
    error: str | None = None

    @classmethod
    def fail(cls, error: str) -> ValidationResult:
        return cls(ok=False, error=error)


class SQLGuard:
    def __init__(
        self, allowed_tables: tuple[str, ...], *, dialect: str = "postgres", max_rows: int = 500
    ) -> None:
        self._allowed = {t.lower() for t in allowed_tables}
        self._dialect = dialect
        self._max_rows = max_rows

    def validate(self, sql: str) -> ValidationResult:
        cleaned = _FENCE.sub("", sql.strip()).strip().rstrip(";").strip()
        if not cleaned:
            return ValidationResult.fail("Empty query.")

        try:
            statements = [s for s in sqlglot.parse(cleaned, read=self._dialect) if s is not None]
        except ParseError as exc:
            return ValidationResult.fail(f"SQL syntax error: {str(exc).splitlines()[0]}")

        if len(statements) != 1:
            return ValidationResult.fail("Exactly one SQL statement is allowed.")
        stmt = statements[0]

        if not isinstance(stmt, exp.Query):
            return ValidationResult.fail("Only read-only SELECT queries are allowed.")

        for node in stmt.walk():
            if isinstance(node, _FORBIDDEN_NODES):
                return ValidationResult.fail(f"Forbidden operation: {type(node).__name__.upper()}.")
            if isinstance(node, exp.Func):
                fname = (node.name if isinstance(node, exp.Anonymous) else node.sql_name()).lower()
                if fname in _DENIED_FUNCTIONS:
                    return ValidationResult.fail(f"Function {fname} is not allowed.")

        cte_names = {cte.alias_or_name.lower() for cte in stmt.find_all(exp.CTE)}
        for table in stmt.find_all(exp.Table):
            name = table.name.lower()
            if not name or name in cte_names:
                continue
            if table.db and table.db.lower() not in {"public", "main"}:
                return ValidationResult.fail(f"Schema {table.db} is not allowed.")
            if name not in self._allowed:
                allowed = ", ".join(sorted(self._allowed))
                return ValidationResult.fail(
                    f"Table {name} is not available. Allowed tables: {allowed}."
                )

        limited = self._enforce_limit(stmt)
        return ValidationResult(ok=True, sql=limited.sql(dialect=self._dialect, pretty=True))

    def _enforce_limit(self, stmt: exp.Query) -> exp.Query:
        if isinstance(stmt, exp.Select):
            limit = stmt.args.get("limit")
            if limit is None:
                return stmt.limit(self._max_rows)
            value = limit.expression
            if isinstance(value, exp.Literal) and value.is_int:
                if int(value.name) > self._max_rows:
                    return stmt.limit(self._max_rows)
                return stmt
        # Set operations or non-literal limits: wrap so the cap is always applied.
        return exp.select("*").from_(stmt.subquery("capped")).limit(self._max_rows)

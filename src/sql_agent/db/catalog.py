"""Schema catalog: introspects allow-listed tables once and renders compact DDL for prompts."""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import Engine, inspect


@dataclass(frozen=True, slots=True)
class ColumnInfo:
    name: str
    type: str
    nullable: bool
    comment: str | None = None


@dataclass(frozen=True, slots=True)
class TableInfo:
    name: str
    columns: tuple[ColumnInfo, ...]
    primary_key: tuple[str, ...] = ()
    foreign_keys: tuple[tuple[str, str, str], ...] = ()  # (column, ref_table, ref_column)
    comment: str | None = None
    related_tables: frozenset[str] = field(default_factory=frozenset)

    def to_ddl(self) -> str:
        """Compact CREATE TABLE with comments — the format LLMs read most reliably."""
        lines = []
        for col in self.columns:
            line = f"  {col.name} {col.type}{'' if col.nullable else ' NOT NULL'}"
            if col.comment:
                line += f"  -- {col.comment}"
            lines.append(line)
        if self.primary_key:
            lines.append(f"  PRIMARY KEY ({', '.join(self.primary_key)})")
        for col, ref_table, ref_col in self.foreign_keys:
            lines.append(f"  FOREIGN KEY ({col}) REFERENCES {ref_table}({ref_col})")
        header = f"-- {self.comment}\n" if self.comment else ""
        return f"{header}CREATE TABLE {self.name} (\n" + ",\n".join(lines) + "\n);"

    def search_text(self) -> str:
        parts = [self.name, self.comment or ""]
        for col in self.columns:
            parts.extend([col.name, col.comment or ""])
        return " ".join(parts)


class SchemaCatalog:
    def __init__(self, tables: dict[str, TableInfo]) -> None:
        self._tables = tables

    @classmethod
    def from_engine(cls, engine: Engine, allowed_tables: tuple[str, ...]) -> SchemaCatalog:
        insp = inspect(engine)
        existing = {t.lower() for t in insp.get_table_names()}
        allowed = [t for t in allowed_tables if t in existing]

        raw: dict[str, TableInfo] = {}
        for name in allowed:
            columns = tuple(
                ColumnInfo(
                    name=c["name"],
                    type=str(c["type"]),
                    nullable=bool(c.get("nullable", True)),
                    comment=c.get("comment"),
                )
                for c in insp.get_columns(name)
            )
            pk = tuple(insp.get_pk_constraint(name).get("constrained_columns") or ())
            fks = tuple(
                (col, fk["referred_table"], ref)
                for fk in insp.get_foreign_keys(name)
                if fk["referred_table"] in allowed
                for col, ref in zip(fk["constrained_columns"], fk["referred_columns"], strict=False)
            )
            try:
                comment = insp.get_table_comment(name).get("text")
            except NotImplementedError:  # e.g. SQLite
                comment = None
            raw[name] = TableInfo(name, columns, pk, fks, comment)

        return cls(cls._link_relations(raw))

    @staticmethod
    def _link_relations(tables: dict[str, TableInfo]) -> dict[str, TableInfo]:
        """Record FK neighbours in both directions so retrieval can include join tables."""
        neighbours: dict[str, set[str]] = {name: set() for name in tables}
        for name, info in tables.items():
            for _, ref_table, _ in info.foreign_keys:
                neighbours[name].add(ref_table)
                neighbours.setdefault(ref_table, set()).add(name)
        return {
            name: TableInfo(
                info.name,
                info.columns,
                info.primary_key,
                info.foreign_keys,
                info.comment,
                frozenset(neighbours.get(name, set())),
            )
            for name, info in tables.items()
        }

    @property
    def tables(self) -> dict[str, TableInfo]:
        return dict(self._tables)

    def get(self, name: str) -> TableInfo | None:
        return self._tables.get(name)

    def render(self, names: list[str]) -> str:
        return "\n\n".join(self._tables[n].to_ddl() for n in names if n in self._tables)

"""Syntax-check db/schema.sql with PostgreSQL's own parser (not run against a server)."""

from pathlib import Path

import pytest

pglast = pytest.importorskip("pglast")

SCHEMA = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def test_schema_parses_and_has_core_tables():
    statements = pglast.parse_sql(SCHEMA.read_text(encoding="utf-8"))
    created = {s.stmt.relation.relname for s in statements if type(s.stmt).__name__ == "CreateStmt"}
    assert {
        "package",
        "document",
        "page",
        "entity",
        "evidence",
        "finding",
        "finding_evidence",
        "review_action",
        "sheet",
        "cell",
        "cell_edge",
    } <= created

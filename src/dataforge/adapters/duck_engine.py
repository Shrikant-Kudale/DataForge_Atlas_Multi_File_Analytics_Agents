"""DuckDB wrapper. The only module that imports duckdb (R2). Returns plain Python values (R3)."""
from __future__ import annotations

import math
from typing import Any, Sequence

import duckdb

_SQL_TYPES = {"int": "BIGINT", "float": "DOUBLE", "bool": "BOOLEAN", "date": "DATE", "string": "VARCHAR"}


def _q(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def engine_version() -> str:
    return duckdb.__version__


class QueryError(RuntimeError):
    """A SQL statement failed; the message is the engine's own and contains no user rows."""


class DuckEngine:
    def __init__(self) -> None:
        self._con = duckdb.connect(":memory:")

    def load_table(self, name: str, columns: Sequence[str], dtypes: Sequence[str], rows: list[tuple[Any, ...]]) -> None:
        ddl = ", ".join(f"{_q(c)} {_SQL_TYPES[d]}" for c, d in zip(columns, dtypes))
        self._con.execute(f"CREATE TABLE {_q(name)} ({ddl})")
        selects = ", ".join(f"unnest(CAST(? AS {_SQL_TYPES[d]}[]))" for d in dtypes)
        for i in range(0, len(rows), 50_000):  # columnar insert: far faster than row-by-row executemany
            chunk = rows[i:i + 50_000]
            self._con.execute(f"INSERT INTO {_q(name)} SELECT {selects}", [list(col) for col in zip(*chunk)])

    def execute(self, sql: str) -> None:
        try:
            self._con.execute(sql)
        except duckdb.Error as exc:
            raise QueryError(str(exc)[:300]) from exc

    def lock_down(self) -> None:
        """After loading, forbid file and network access from SQL."""
        try:
            self._con.execute("SET enable_external_access=false")
        except duckdb.Error:
            pass

    def query(self, sql: str, limit: int = 1000) -> tuple[list[str], list[tuple[Any, ...]]]:
        try:
            cur = self._con.execute(sql)
            cols = [d[0] for d in cur.description]
            rows = cur.fetchmany(limit)
        except duckdb.Error as exc:
            raise QueryError(str(exc)[:300]) from exc
        clean = [tuple(None if isinstance(v, float) and not math.isfinite(v) else v for v in r) for r in rows]
        return cols, clean

    def scalar(self, sql: str) -> Any:
        try:
            return self._con.execute(sql).fetchone()[0]
        except duckdb.Error as exc:
            raise QueryError(str(exc)[:300]) from exc

    def close(self) -> None:
        self._con.close()

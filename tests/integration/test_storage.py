from dataforge.storage.database import AuditStore, NullAuditStore
from dataforge.storage.models import RunRecord


def rec(i):
    return RunRecord(f"run{i}", f"2026-12-0{i}T00:00:00", "executive", 3, 5, 4, 1000 * i, 12.5, "template", "ok")


def test_roundtrip_wal_and_restart_persistence(tmp_path):
    path = str(tmp_path / "audit.db")
    s = AuditStore(path)
    s.record_run(rec(1)); s.record_run(rec(2)); s.record_run(rec(2))  # idempotent on run_id
    assert [r["run_id"] for r in AuditStore(path).list_runs()] == ["run2", "run1"]
    import sqlite3
    assert sqlite3.connect(path).execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert sqlite3.connect(path).execute("PRAGMA user_version").fetchone()[0] == 1


def test_delete_all_really_deletes(tmp_path):
    s = AuditStore(str(tmp_path / "a.db"))
    s.record_run(rec(1))
    assert s.delete_all() == 1 and s.list_runs() == [] and AuditStore(s.path).list_runs() == []


def test_null_store_is_inert():
    n = NullAuditStore()
    n.record_run(rec(1))
    assert n.list_runs() == [] and n.ping() and not n.enabled


def test_no_user_data_is_stored(tmp_path):
    import sqlite3
    s = AuditStore(str(tmp_path / "a.db"))
    s.record_run(rec(1))
    cols = [r[1] for r in sqlite3.connect(s.path).execute("PRAGMA table_info(runs)")]
    assert not {"goal", "data", "email", "filename"} & set(cols)

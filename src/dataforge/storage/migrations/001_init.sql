CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    persona TEXT NOT NULL,
    n_files INTEGER NOT NULL,
    n_tables INTEGER NOT NULL,
    n_links INTEGER NOT NULL,
    rows_total INTEGER NOT NULL,
    total_ms REAL NOT NULL,
    narrative_source TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_runs_created ON runs(created_at);

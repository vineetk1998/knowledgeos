CREATE TABLE IF NOT EXISTS activity_segments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    start_time TEXT NOT NULL,
    end_time TEXT,
    app_name TEXT NOT NULL,
    app_bundle_id TEXT NOT NULL,
    window_title TEXT,
    url TEXT,
    url_domain TEXT,
    is_idle INTEGER DEFAULT 0,
    is_excluded INTEGER DEFAULT 0,
    project_hint TEXT,
    file_path TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_segments_time ON activity_segments(start_time, end_time);
CREATE INDEX IF NOT EXISTS idx_segments_app ON activity_segments(app_bundle_id);
CREATE INDEX IF NOT EXISTS idx_segments_domain ON activity_segments(url_domain);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT DEFAULT (datetime('now'))
);

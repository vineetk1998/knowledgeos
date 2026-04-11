-- Full-text search virtual table
CREATE VIRTUAL TABLE IF NOT EXISTS segments_fts USING fts5(
    window_title,
    url,
    content_title,
    content_body,
    content=''  -- external content, we'll manage sync ourselves
);

-- Highlights / bookmarks
CREATE TABLE IF NOT EXISTS highlights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    segment_id INTEGER REFERENCES activity_segments(id) ON DELETE SET NULL,
    highlighted_text TEXT,
    source_app TEXT,
    source_url TEXT,
    source_title TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_highlights_time ON highlights(created_at);

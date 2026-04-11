CREATE TABLE IF NOT EXISTS extracted_content (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    segment_id INTEGER NOT NULL REFERENCES activity_segments(id) ON DELETE CASCADE,
    content_type TEXT NOT NULL,  -- 'transcript', 'article', 'ocr', 'ide_context', 'metadata_only'
    title TEXT,
    body TEXT,
    metadata_json TEXT,
    extraction_status TEXT DEFAULT 'pending',  -- 'pending', 'complete', 'failed', 'skipped'
    extracted_at TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_content_segment ON extracted_content(segment_id);
CREATE INDEX IF NOT EXISTS idx_content_status ON extracted_content(extraction_status);

CREATE TABLE IF NOT EXISTS screenshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    segment_id INTEGER NOT NULL REFERENCES activity_segments(id) ON DELETE CASCADE,
    file_path TEXT NOT NULL,
    ocr_text TEXT,
    width INTEGER,
    height INTEGER,
    file_size_bytes INTEGER,
    captured_at TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_screenshots_segment ON screenshots(segment_id);

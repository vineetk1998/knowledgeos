# KnowledgeOS

A personal activity journal and context engine for macOS. It passively records what you're doing on your Mac throughout the day — not just which apps you used, but *what* you were working on — and lets you browse, search, and query your activity history.

## What it does

- **Records your activity** every 2 seconds — active app, window title, browser URL
- **Extracts content** from what you view — YouTube transcripts, article text, IDE file/project context, OCR for everything else
- **Groups related activities** — visiting the same GitHub repo at 10am and 2pm shows up as one activity row with two time bars
- **Timeline UI** — a ribbon overview of your whole day at a glance, with a zoomable swimlane view below showing each activity as a row
- **Search** across window titles, URLs, and extracted content
- **Highlight hotkey** (Cmd+Shift+H) — bookmark whatever's on your clipboard with full context
- **Configurable privacy** — exclude apps, URLs, and control what data the AI can access

## Quick start

```bash
# Install uv if you don't have it
curl -LsSf https://astral.sh/uv/install.sh | sh

# Clone and install
cd knowledgeos
uv sync

# Run
uv run python -m knowledgeos
```

The app runs as a menu bar icon ("KOS"). Click it to pause recording, open the timeline, or quit.

### Requirements

- macOS (uses native APIs for window detection, AppleScript, OCR)
- Python 3.12–3.13
- **Accessibility permission** — macOS will prompt on first run (needed for window titles + idle detection)
- **Screen Recording permission** — needed if you enable screenshot/OCR fallback

### Timeline UI

Once running, open `http://localhost:5555` or click "Open Timeline" in the KOS menu bar.

The timeline has two layers:
- **Ribbon** (top) — your entire day as a colored strip. Drag the brush handles to zoom into a time range.
- **Swimlane** (below) — each row is a distinct activity (a specific page, file, chat). Bars show when you were on it.

Mouse wheel zooms in/out. Double-click the ribbon to reset to full day.

## Configuration

Config lives at `~/.knowledge-os/config.yaml`. Created automatically on first run.

```yaml
enabled: true

daemon:
  poll_interval_seconds: 2
  idle_threshold_seconds: 300

recording:
  excluded_apps:
    - com.1password.1password
    - com.apple.keychainaccess
  excluded_url_patterns:
    - "^https://.*\\.bank\\.com"
    - "^https://accounts\\.google\\.com"

screenshots:
  enabled: false
  ocr_fallback_enabled: true

hotkey:
  highlight: "<cmd>+<shift>+h"
```

See `docs/plan.md` for the full config spec.

## Data

All data is stored locally at `~/.knowledge-os/`:

```
~/.knowledge-os/
  config.yaml          # your config
  data/
    knowledge.db       # SQLite database (WAL mode)
    screenshots/       # OCR screenshots (if enabled)
  logs/
    daemon.log         # rotating log file
```

## Project structure

```
knowledgeos/
  app.py               # entry point — wires everything together
  config.py            # YAML config loading
  daemon/
    observer.py        # 2-second poll loop, deduplication, exclusions
    idle.py            # keyboard/mouse idle detection
    hotkey.py          # global Cmd+Shift+H highlight capture
  capture/
    window.py          # active app + window title (pyobjc + Quartz)
    browser.py         # Chrome tab URL/title (AppleScript)
    screenshot.py      # screenshot capture (mss)
  extraction/
    pipeline.py        # background worker, processes closed segments
    youtube.py         # YouTube transcript extraction
    article.py         # article text extraction (trafilatura)
    ide.py             # VS Code / Cursor context parsing
    ocr.py             # screenshot OCR fallback (ocrmac)
  storage/
    database.py        # SQLite with migrations, thread-safe
    migrations/        # SQL migration files
  ui/
    menubar.py         # macOS menu bar app (rumps)
    web/
      app.py           # Flask API (localhost:5555)
      templates/       # HTML
      static/          # CSS + JS
```

## Roadmap

See `docs/milestones.md` for the full sprint plan.

- [x] Sprint 1 — Passive recording daemon + menu bar
- [x] Sprint 2 — Content extraction (YouTube, articles, IDE, OCR)
- [x] Sprint 3 — Timeline UI + search + highlights
- [ ] Sprint 4 — Auto-grouping + semantic search (ChromaDB)
- [ ] Sprint 5 — AI layer (journals, Q&A, unfinished threads)
- [ ] Sprint 6 — Sharing, context restoration, privacy polish

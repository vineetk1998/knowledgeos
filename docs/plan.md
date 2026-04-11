# KnowledgeOS — Technical Plan

## Architecture Overview

```
┌─────────────────────────────────────┐
│        Menu Bar UI (rumps)          │
│   Status / Pause / Settings / Quit  │
└──────────────┬──────────────────────┘
               │ control signals
               v
┌──────────────────────┐    ┌──────────────────────────┐
│   Recording Daemon   │───>│  Content Extraction       │
│   (2s poll loop)     │    │  Pipeline (background)    │
│                      │    │  - YouTube transcripts    │
│  - Active app/window │    │  - Article text           │
│  - Browser URL/title │    │  - IDE context            │
│  - Idle detection    │    │  - Screenshot + OCR       │
│  - Hotkey listener   │    └────────────┬─────────────┘
└──────────┬───────────┘                 │
           │                             │
           v                             v
┌──────────────────────────────────────────────────────┐
│                   Storage Layer                       │
│  SQLite (events, content, highlights, threads)        │
│  ChromaDB (embeddings for semantic search)            │
│  Filesystem (screenshots, exports, backups)           │
└──────────────────────┬───────────────────────────────┘
                       │
                       v
┌──────────────────────────────────────────────────────┐
│              AI Layer (on-demand)                      │
│  - Journal generation (narrative + time breakdowns)   │
│  - Q&A over activity data                             │
│  - Thread/connection discovery                        │
│  - Auto note generation                               │
│  - Access controlled by user permissions              │
└──────────────────────┬───────────────────────────────┘
                       │
                       v
┌──────────────────────────────────────────────────────┐
│            Web UI (localhost)                          │
│  - Timeline with swim lanes per activity thread       │
│  - Search (keyword + semantic)                        │
│  - Journal view                                       │
│  - AI chat interface                                  │
│  - Privacy / access control settings                  │
└──────────────────────────────────────────────────────┘
```

---

## Configuration System

A YAML config at `~/.knowledge-os/config.yaml` controls all recording behavior. This file is central to the product — it defines what gets captured, how, and what the AI can see.

```yaml
enabled: true  # master kill switch

daemon:
  poll_interval_seconds: 2
  idle_threshold_seconds: 300

recording:
  # Never record these apps (by bundle ID)
  excluded_apps:
    - com.1password.1password
    - com.apple.keychainaccess

  # Never record URLs matching these patterns
  excluded_url_patterns:
    - "^https://.*\\.bank\\.com"
    - "^https://accounts\\.google\\.com"

  # Per-app behavior overrides
  app_behaviors:
    com.google.Chrome:
      capture_url: true
      extract_content: true    # fetch article text, transcripts
      capture_screenshots: false
    com.microsoft.VSCode:
      capture_url: false
      extract_content: true    # parse file path from window title
      capture_screenshots: false
    default:
      capture_url: false
      capture_screenshots: false
      extract_content: false
      ocr_fallback: false      # screenshot+OCR when nothing else works

screenshots:
  enabled: false               # off by default
  ocr_fallback_enabled: true
  jpeg_quality: 60
  retention_days: 30

extraction:
  youtube_transcripts: true
  article_extraction: true
  min_segment_duration_seconds: 5  # don't extract for fleeting visits

hotkey:
  highlight: "<cmd>+<shift>+h"

# AI access — separate from recording
ai:
  # AI is invoked via locally installed CLI tools (no API keys needed)
  cli_tool: "claude"           # "claude", "codex", "gemini", or custom command
  cli_command_template: "{cli} --prompt {prompt_file}"
  fallback_cli: null

  # Future: direct API key integration
  # api_provider: "anthropic"
  # api_key_env: "ANTHROPIC_API_KEY"

  access:
    default_allowed: true
    denied_apps:
      - com.tinyspeck.slackmacgap
    denied_domains:
      - "mail.google.com"

# Journal sharing
journal:
  default_visibility: "private"
  periods:
    - daily
    - weekly
    - monthly
  share_format: "markdown"

data:
  db_path: "~/.knowledge-os/data/knowledge.db"
  backup_frequency: "daily"
```

**Two-layer privacy model:**
1. **Recording exclusions** — what gets captured at all (apps, URLs, incognito)
2. **AI access permissions** — what the LLM can see, independent of recording

---

## Data Model

### SQLite tables

- **`activity_segments`** — core table. Each row = a continuous period in one app/window. Fields: `start_time`, `end_time`, `app_name`, `app_bundle_id`, `window_title`, `url`, `url_domain`, `is_idle`, `is_excluded`, `project_hint`, `file_path`
- **`extracted_content`** — 1:1 with segments. Fields: `content_type` (transcript/article/ocr/ide_context), `title`, `body`, `metadata_json`, `extraction_status`
- **`screenshots`** — only when taken. Fields: `segment_id`, `file_path`, `ocr_text`, `captured_at`
- **`highlights`** — user bookmarks. Fields: `segment_id`, `highlighted_text`, `source_app`, `source_url`
- **`auto_notes`** — AI-generated notes from captured content. Fields: `segment_id` or `thread_id`, `note_text`, `source_summary`, `generated_at`
- **`threads`** + **`thread_memberships`** — groups of related segments (temporal, semantic, or LLM-detected)
- **`ai_permissions`** — per-app/domain/time-range access rules for the AI layer
- **`journals`** — AI-generated narratives (daily, weekly, monthly, custom range). Fields: `period_type`, `start_date`, `end_date`, `narrative`, `visibility` (private/public), `share_token`
- **`shared_exports`** — tracks what's been shared. Fields: `journal_id` or `thread_id`, `share_token`, `created_at`, `expires_at`

### Filesystem

```
~/.knowledge-os/
  config.yaml
  data/
    knowledge.db
    chroma/                  # vector embeddings
    screenshots/2026/04/11/  # organized by date
  logs/
    daemon.log
```

---

## Package Structure

```
journal_app/
  pyproject.toml
  docs/
    idea.md
    plan.md
    milestones.md
  src/knowledgeos/
    __init__.py
    __main__.py
    config.py                      # YAML loading + validation
    daemon/
      observer.py                  # poll loop, active window detection
      idle.py                      # pynput idle detection
      hotkey.py                    # global hotkey for highlights
    capture/
      window.py                    # CGWindowListCopyWindowInfo wrapper
      browser.py                   # AppleScript browser integration
      screenshot.py                # mss screenshot capture
    extraction/
      pipeline.py                  # queue + worker thread
      base.py                      # BaseExtractor interface
      youtube.py                   # youtube-transcript-api
      article.py                   # trafilatura
      ide.py                       # window title parser
      ocr.py                       # Apple Vision OCR
    storage/
      database.py                  # SQLite schema, migrations, queries
      migrations/001_initial.sql
      files.py                     # screenshot file management
      vectors.py                   # ChromaDB wrapper
    ai/
      provider.py                  # CLI tool abstraction (claude/codex/gemini CLIs; later API keys)
      access_control.py            # filter data by AI permissions
      journal.py                   # journal + narrative generation
      notes.py                     # auto note generation from captured content
      qa.py                        # Q&A + semantic search
    ui/
      menubar.py                   # rumps menu bar app
      web/
        app.py                     # Flask/FastAPI server on localhost
        static/                    # timeline.js, styles.css
        templates/                 # HTML templates
  tests/
```

### Key dependencies

`pyobjc-framework-Cocoa`, `pyobjc-framework-Quartz`, `rumps`, `pynput`, `mss`, `pyyaml`, `youtube-transcript-api`, `trafilatura`, `chromadb`, `flask`, `ocrmac`

---

## Technical Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| macOS permissions break on Python upgrades | Daemon silently stops | Package as `.app` via py2app; first-run wizard checks permissions |
| AppleScript browser calls are slow (~100ms) | Blocks poll loop | Run in separate thread; fallback to metadata-only |
| Incognito mode undetectable | Privacy expectation mismatch | Document clearly; user manages exclusions via config |
| Storage growth | Disk fills up | Deduplication, content length limits, screenshot pruning, VACUUM job |
| Content extraction queue backlog | Rapid tab switching floods queue | Debounce: only extract for segments > 5 seconds; bounded queue |
| AI CLI tool availability | User may not have any AI CLI installed | Detect available CLIs at startup; show clear error if none found; document setup |
| AI CLI output parsing | Different CLIs have different output formats | Normalize output; handle streaming vs batch; timeout for long responses |
| Firefox has no AppleScript support | Can't capture Firefox URLs | Document limitation; browser extension in v2 |

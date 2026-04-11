# KnowledgeOS — Milestones

## Sprint 1 (Weeks 1-2): "The Observer" — Passive Recording

**Build:**
- Recording daemon with 2s poll loop (pyobjc + Quartz for active app/window)
- Browser URL/title capture via AppleScript (Chrome + Safari)
- Deduplication (extend segments when nothing changes)
- Idle detection (pynput)
- SQLite database with `activity_segments` table
- Config system (YAML, excluded apps, master toggle)
- `rumps` menu bar app (recording/paused indicator, pause/resume, quit)
- `launchd` plist for auto-start

**Value:** You can query your SQLite DB and see exactly what apps/pages you used and when. Menu bar confirms it's running.

**Critical files:** `config.py`, `daemon/observer.py`, `storage/database.py`, `capture/window.py`, `capture/browser.py`, `ui/menubar.py`

**Verify:** Run daemon for 30 minutes. Switch between apps, browsers, idle. Query SQLite — confirm segments are correct, deduplication works, excluded apps are skipped, idle periods are detected.

---

## Sprint 2 (Weeks 3-4): "The Reader" — Content Extraction + Auto Notes

**Build:**
- Extraction pipeline (background worker thread + queue)
- YouTube transcript extractor
- Article/webpage text extractor (trafilatura)
- IDE context extractor (parse file path, project, language from window titles)
- Screenshot + OCR fallback
- `extracted_content` and `screenshots` tables
- Per-app recording behavior in config
- Screenshot retention/pruning
- Auto note generation — as content is extracted, generate structured notes (key points, summaries) from articles, transcripts, and captured text

**Value:** Your log now contains *what* you read and watched, not just which app was open. The YouTube lecture transcript is stored. The article text is searchable. Notes are being built automatically as you browse.

**Verify:** Visit a YouTube video, read an article, work in VS Code. Check `extracted_content` — transcript stored, article text stored, IDE file path parsed. Trigger OCR fallback on an app with no extractor. Check auto-generated notes capture key content.

---

## Sprint 3 (Weeks 5-6): "The Timeline" — Visual UI

**Build:**
- Local web app (Flask on localhost)
- Timeline visualization: horizontal time axis, vertical swim lanes per app/thread
- Day picker / date navigation
- Segment detail view (click to see title, URL, extracted content, auto notes)
- Full-text search (SQLite FTS5)
- Highlight/bookmark feature (global hotkey captures selection)
- Menu bar "Open Timeline" action

**Value:** Visual browsing of your day. "What was I doing at 2pm?" is a glance. Text search finds that article you forgot the name of.

**Verify:** Open web UI, browse timeline for the day. Click segments, verify details. Search for text from an article. Use highlight hotkey, confirm it appears.

---

## Sprint 4 (Weeks 7-8): "The Connector" — Auto Grouping + Semantic Search

**Build:**
- ChromaDB integration (local vector store)
- Embedding generation (batch worker over extracted content)
- Temporal threading (group segments within 30min windows)
- Semantic similarity linking (cosine similarity between embeddings)
- `threads` and `thread_memberships` tables
- Auto-grouping — related activities are automatically detected and labeled (e.g., "algae research" groups a Google search, 3 articles, a YouTube video, and Notion notes)
- Thread visualization in timeline (color-coded, labeled)
- Semantic search ("that article about algae" finds it by meaning)

**Value:** Activities are automatically grouped into threads. You can see "I researched algae across Chrome, YouTube, and Notion over 3 hours" without doing anything. Search by meaning, not just keywords.

**Verify:** Check that related activities (same topic, different apps) are grouped into threads. Search "that article about [topic]" and confirm semantic search finds it. Verify auto-generated thread labels make sense.

---

## Sprint 5 (Weeks 9-10): "The Brain" — AI Layer

**Build:**
- **CLI tool abstraction** — detect and shell out to locally installed AI CLIs (Claude CLI, Codex, Gemini CLI, etc.). No API keys needed. The app writes a prompt file with relevant context, invokes the CLI, reads the response.
- AI access control layer (filter data by `ai.access` config before building prompts)
- **Journal generation for any period** — daily, weekly, monthly, or custom date range. Both narrative and time breakdowns.
- On-demand Q&A ("What was that article about algae?" — natural language answer with sources)
- Thread/connection discovery ("What themes have I been researching?")
- "Unfinished threads" detection — surface abandoned research trails
- Chat interface in web UI
- Future: optional API key integration for direct API calls

**Value:** Generate a narrative journal for any time period. Ask questions in natural language. System surfaces unfinished work and connections you didn't notice. Works with whatever AI CLI you already have installed.

**Verify:** Generate a daily journal via CLI tool. Generate a weekly summary. Ask questions via chat UI. Verify AI access control blocks denied apps/domains. Check "unfinished threads" surfaces an abandoned research trail.

---

## Sprint 6 (Weeks 11-12): "The Vault" — Sharing, Privacy, Polish

**Build:**
- **Private/public journal** — journals are private by default. Mark specific journals or threads as "public" (shareable).
- **Share via link** — generate a shareable link (or markdown/HTML export) for a journal entry or research thread. Others can view the summary without accessing your raw data.
- **Context restoration** — "Resume this thread" reopens the tabs/files/pages from a thread via AppleScript/`open` commands.
- Delete time ranges (UI + API to purge segments, content, screenshots, embeddings)
- Export data (JSON, CSV, Markdown)
- Database backup automation
- Privacy audit log (when AI accessed what)
- Onboarding wizard (permissions, config, excluded apps)
- Performance optimization

**Value:** Share your research trails and summaries with others. Resume abandoned work with one click. Full trust: delete anything, export everything, see what AI accessed.

**Verify:** Share a journal entry, verify the link/export works. Use "resume thread" to reopen tabs. Delete a time range, confirm data is gone. Export data. Check backup exists.

---

## Summary

| Sprint | Name | Weeks | Core Deliverable |
|--------|------|-------|-----------------|
| 1 | The Observer | 1-2 | Passive recording daemon + menu bar + config |
| 2 | The Reader | 3-4 | Content extraction + auto notes |
| 3 | The Timeline | 5-6 | Web UI with timeline visualization + search |
| 4 | The Connector | 7-8 | Auto grouping + semantic search (ChromaDB) |
| 5 | The Brain | 9-10 | AI via local CLIs + journals + Q&A + unfinished threads |
| 6 | The Vault | 11-12 | Sharing, context restoration, privacy, polish |

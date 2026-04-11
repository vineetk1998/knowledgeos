# KnowledgeOS — Personal Activity Journal for macOS

## Original Idea

I'm planning on making this application where the users' activities are recorded throughout the day on this particular device. Later on, maybe we will combine it across devices, but right now only this particular device.

What do I mean by recording activities? Things like:
- I go to a browser, I go to a YouTube video, I'm watching a YouTube video.
- I open two different tabs.
- I go to my Notion, I take some notes.
- I come back.
- I go to my IDE, I take some more notes.
- I go to a WhatsApp chat with few people.

Store all of this data, basically along with the metadata that I did all of these things. Now, along with the metadata, that means:
- What was the video that I was watching?
- What was the URL?
- Metadata so that I am able to link it.

Then what was the page? What was the thing that I researched? Maybe they were related. Maybe they were not. Did I come back to the terminal? The journey goes like this: what was active on my screen and what was open in the background, things like that. The most important thing here is there is a concept of a timeline, so I can go exactly and see what I was doing at 10:00.

The UI, sort of in my head, looks like there is a timeline down there and, on the vertical scale, there are different activities. The same activity can be resumed, like a page in Notion, and accessed and worked on at different times of the day.

---

## What This IS

A **personal context engine and time tracker** — but one that goes beyond "3 hours in VS Code." It tracks time *and* understands what you were doing with that time: "You read about algae for three hours — these were your search tabs, you watched this lecture, you added notes in Notion."

Core capabilities:

1. **Time tracking with meaning** — tracks how long you spent on things, but the unit of value is the *topic/activity*, not the app. "2 hours researching algae" not "2 hours in Chrome."
2. **Stores your context and lets you reference it when needed** — query your own history like a second brain.
3. **Generates narrative journals** — summaries for any period (daily, weekly, monthly, custom range). Both time breakdowns and narrative stories.
4. **Acts as a private and public journal** — everything is private by default. You decide what to share. Others (including yourself) can view summaries for different periods.
5. **Automatically groups related activities** — the app detects that your Google search, 3 browser tabs, a YouTube video, and Notion notes are all part of "algae research" and groups them together without you doing anything.
6. **Automatically takes notes** — as you browse, read, and watch, the app captures key content (article text, video transcripts, page titles, your highlights) and builds structured notes from them. You end up with notes you never had to write.
7. **Resurfaces unfinished work** — detects abandoned research trails and nudges you back. "You started researching WebRTC on Tuesday but never came back."
8. **Restores context** — "Resume the algae research" reopens the tabs/files from that thread.

---

## What to Record and How

### Content capture by type:
- **Videos (YouTube etc.):** Capture URL, title, and fetch the transcript. Get an idea of what's in the video.
- **Web pages / articles:** Capture what is visible on the screen. Try to get the whole article text, but also keep track of what was actually read (scroll position, time spent).
- **IDE / code editors:** Capture file paths, project name, language from window titles.
- **Other apps with text:** Capture URL, heading, window title, and all available metadata.
- **Screens we can't understand:** Fall back to screenshots + OCR to extract what's on screen.

### User interactions:
- **Highlighting:** The user can highlight text anywhere, and it gets bookmarked in the app automatically (global hotkey).
- **Incognito / private browsing:** Never recorded. (Can't detect it reliably, so this is managed via config.)
- **Disable recording:** User can pause/disable at any time. Can also permanently exclude specific apps or URL patterns.

### Linking activities together:
- **Temporal proximity** — things done within ~30 minutes are likely related
- **Semantic similarity** — embed content into vectors; "algae" content clusters together even across days
- **Explicit signals** — user highlights, copy-paste between apps = direct links
- **LLM-powered thread detection** — AI looks at the stream of events and detects when you shifted intent

---

## AI Layer

### How AI is invoked:
- Uses **locally installed CLI tools** (Claude CLI, Codex, Gemini CLI, etc.) — no API keys needed in v1
- The app shells out to whatever AI tool the user has installed
- API key integration comes later as an optional feature

### What AI does:
- **Journal generation** — narrative summaries for any time period (daily, weekly, monthly, custom)
- **On-demand Q&A** — "What was that article about algae?" returns a natural language answer with sources from your activity data
- **Thread/connection discovery** — "What themes have I been researching this week?"
- **Unfinished threads** — surfaces abandoned research trails
- **Meeting prep** — "What did I do related to Project X?" generates a briefing

### AI access control:
- **Separate from recording** — data may be recorded but the AI can't see it unless you allow it
- The user checkmarks what content the AI is allowed to access
- Can deny access per-app (e.g., block Slack, Messages) or per-domain (e.g., block mail.google.com)
- Per-query access: when you ask a question, the app shows which sources it wants to search — you can uncheck any

---

## Privacy Model

Two-layer system:

1. **Recording exclusions** — what gets captured at all
   - Excluded apps (by bundle ID, e.g., 1Password, Keychain Access)
   - Excluded URL patterns (regex, e.g., bank sites, Google accounts)
   - Incognito/private browsing never recorded
   - Master enable/disable toggle
   - User can pause recording at any time

2. **AI access permissions** — what the LLM can see (independent of recording)
   - You may record Slack activity for your timeline but block AI from reading it
   - Default can be allow-all or deny-all, configured per preference
   - Denied apps, domains, and time ranges
   - Delete any time range — purges segments, content, screenshots, and embeddings

---

## Sharing

- Journals are **private by default**
- Mark specific journals or threads as "public" (shareable)
- Generate a shareable link or markdown/HTML export for a journal entry or research thread
- Others see the summary without accessing your raw data
- Export formats: Markdown, HTML, JSON

---

## Configuration

All behavior controlled via a YAML config file. This file defines:
- What apps to exclude from recording
- What URL patterns to exclude
- Per-app recording behavior (what to capture and how)
- Screenshot settings (enabled, quality, retention)
- Content extraction settings
- AI CLI tool to use and its invocation
- AI access permissions (what data the LLM can see)
- Journal settings (visibility, periods, share format)
- Highlight hotkey
- Daemon settings (poll interval, idle threshold)

This config is a living document — whenever features are developed, their recording behavior is defined here.

---

## User Journeys

### "What was that thing I read last week?"
You're in a meeting. Someone mentions carbon capture. You vaguely remember reading something relevant. You open the app, type: "that article about algae and carbon capture." The app finds: the Nature article you read on Tuesday, the YouTube lecture you watched Wednesday, your 4 highlights, and the Notion notes you wrote. You never bookmarked anything. The system just knew.

### End-of-day reflection
It's 6pm. You hit "Generate journal." You get a narrative: Morning — debugged a memory leak (Stack Overflow, VS Code). Afternoon — researched algae biofuels (3 articles, 1 video, Notion notes). Key highlight: "yield increases 40% under UV spectrum." Late afternoon — WhatsApp with friends (not analyzed, personal chat).

### "Prepare me for this meeting"
Meeting about Project X in 10 minutes. You ask: "What have I done related to Project X this week?" The app pulls your Jira tickets, Slack threads, code changes, and doc edits into a briefing.

### "Connect the dots I missed"
A month of passive capture. You ask: "What themes have I been researching?" The app finds clusters: distributed systems (12 visits), team management (4 articles), sourdough bread (small thread). It might even notice: "You read about backpressure in message queues on March 3. On March 8, you hit a related bug. Want to see them side by side?"

### Selective sharing
A colleague asks for resources on topic X. You find your research thread, selectively share it: "Here are the 5 articles I read, with my highlights." Your trail becomes shareable knowledge.

### Resume abandoned work
The app nudges: "You started researching WebRTC 3 days ago but never came back." You click "Resume" and it reopens the tabs and files from that thread.

---

## Ideas for Future Versions

- **Rabbit hole detection** — flag when you opened 15 tabs on a tangent within 20 minutes
- **Knowledge decay** — spaced-repetition reminders: "You haven't revisited topic X in 3 weeks"
- **Smart clipboard** — context-aware clipboard history built from highlights
- **Weekly patterns** — "You do deep work Tuesday mornings, context-switch on Fridays"
- **Browser extension** — replaces AppleScript, enables all-tabs tracking, reading progress, native highlights
- **"Prepare me" mode** — auto-generate a briefing before a meeting from all related activity
- **Calendar overlay** — show Google Calendar events alongside the activity timeline
- **Cross-device sync** — combine activity across multiple Macs (or eventually other platforms)

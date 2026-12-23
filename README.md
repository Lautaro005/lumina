<p align="center">
  <img src="assets/banner.png" alt="Lumina: your short notes on the left of a red margin line, the enhanced notes on the right" width="100%">
</p>

<p align="center">
  <b>Lumina listens to your meetings and classes, writes the notes you meant to take, and answers questions from your own files.<br>
  Everything runs on your computer. No account, no cloud.</b>
</p>

<p align="center">
  <a href="https://lautaro005.github.io/lumina/">Website</a> ·
  <a href="https://lautaro005.github.io/lumina/docs/">Docs</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="SECURITY.md">Security</a>
  <br><br>
  <img alt="Version 0.3.0" src="https://img.shields.io/badge/version-0.3.0-111111">
  <img alt="macOS, Windows, Linux" src="https://img.shields.io/badge/macOS%20·%20Windows%20·%20Linux-111111">
  <img alt="Runs on CPU" src="https://img.shields.io/badge/runs%20on-any%20CPU-111111">
  <img alt="License: Apache-2.0 with Commons Clause" src="https://img.shields.io/badge/license-Apache--2.0%20%2B%20Commons%20Clause-111111">
</p>

---

## Install

**macOS or Linux** — open Terminal and paste:

```bash
curl -fsSL https://lautaro005.github.io/lumina/install.sh | sh
```

**Windows** — open PowerShell and paste:

```powershell
irm https://lautaro005.github.io/lumina/install.ps1 | iex
```

Then type **`lumina`** to open it in your browser, or **`lumina app`** for the desktop app. The first time, Lumina asks
what language your meetings are in and which model should write your notes, and downloads what it needs (about 1.5 GB
plus the notes model). After that it works offline.

> [!NOTE]
> Lumina 0.1 installers are not signed by Apple or Microsoft yet. macOS may ask you to confirm the first launch; Windows
> SmartScreen may show a warning.

## What it does

| | |
|---|---|
| 🎙️ **Listens** | Records your microphone (**You**) and your computer's audio (**Others**: Zoom, Meet, Teams…) and transcribes both live, on the CPU. |
| ✍️ **Writes your notes** | You type short cues while you listen. Lumina writes the full note for each one, automatically while the meeting runs. Three views: side by side, Cornell rows, or one at a time. |
| 🔄 **Updates itself** | Lumina looks for new versions and updates from a button inside the app (Settings → About), keeping your data. Before you update it shows what is new. |
| 📋 **Sums it up** | When the meeting ends you get an overview, decisions, action items and open questions, and an automatic title. Pick the layout in Settings → Summary (Executive brief, Class notes, Detailed minutes, Action plan, or your own). Tell Lumina how you want it ("as an email to the team", "only decisions, in English") and regenerate, or use **Expand**, **Shorten**, **Simplify**, **More formal** and **Action items first**. Imported recordings get a page with the player, summary and transcript. |
| 🧩 **Works with your apps** | [brain](https://lautaro005.github.io/brain/): save a meeting to your vault (or every meeting, automatically) and search brain from Ask Lumina. [OpenBlocks](https://lautaro005.github.io/openblocks/): save a meeting (action items as tasks) or any answer as a page in your vault and search your pages from Ask Lumina. [OpenCue](https://lautaro005.github.io/opencue/): send a meeting to an agent and read its reply under the summary. [AI WorkStudio](https://lautaro005.github.io/workstudio/): it opens Lumina inside and gives your agents Lumina's tools. The **Apps** button in the sidebar opens any of them in one click; Settings → Connected apps. |
| 💡 **Helps live** | When someone asks a real question on the meeting's subject, a short answer appears beside your notes, from your documents or, when they do not have it, from the web (only the question is searched). A switch next to the title turns it off. |
| 📚 **Knows your files** | Add PDFs, Word, PowerPoint, Excel, Markdown, text, HTML or code, whole folders it keeps up to date, or web pages (their text or a summary). A progress bar shows the indexing, a folder opens like a dropdown to list its files, and your finished meetings are listed there too. |
| 💬 **Answers questions** | Ask "what did we decide about pricing?" across every meeting and file. Every answer cites its sources. Attach files (PDF, Office, text, audio) to ask about them or have them summarized, and ask it to create, edit or delete notes in Sources or rewrite a meeting's summary. Web search in the chat is optional and off by default. |
| 🤖 **Works with your agents** | Claude, Cursor, Codex or any MCP client can search your meetings and files through Lumina's MCP server. |
| 🔊 **Reads aloud** | Notes and answers can be read with a natural voice (Kokoro) or your system voice. |

**Meeting notes views** (Settings → General): **Cornell rows** (default) follows the Cornell note-taking method, your words to the
left of the red margin and Lumina's beside each one, with the key phrase highlighted; **Side by side** puts your shorthand
on the left and the live enhanced notes on the right; **One at a time** gives you a wide
page with a switch. The summary always sits at the foot.

## Private by design

- Audio, transcripts, notes, embeddings and answers never leave your computer.
- The server listens only on `127.0.0.1` and refuses requests from websites and other machines. Access by URL for AIs in
  the cloud is off until you turn it on.
- No telemetry, no account, no sign-in.
- Only a few things ever touch the internet: downloading models, web search and access by URL (if you turn them on), a model server you
  point Lumina at yourself, and a version check against this repository (switch it off in Settings → About).
- Hardened like a service even though it is not one: constant-time MCP token check, cross-site and DNS-rebinding
  protection, a strict Content Security Policy, web sources limited to public pages, upload limits and a local
  security log (`logs/security.log`). Dependencies and secrets are scanned in CI. Details in [SECURITY.md](SECURITY.md).
- Connected apps (brain, OpenBlocks, OpenCue, AI WorkStudio) are reached only on this computer, and only when you save
  or send something (or turn on automatic saving to brain or OpenBlocks). An OpenCue agent that uses an online model shares what you send it
  with that provider.

## Models

Lumina picks small, open models that run on an ordinary laptop. Each shows its size, license and memory needs before it
downloads.

| Job | Model | Size | Why |
|---|---|---|---|
| Transcription (default) | **Parakeet TDT 0.6B v3** (NVIDIA, 8-bit) | 670 MB | Very fast on any CPU, 25 European languages including English and Spanish, detects the language by itself. |
| Transcription, fixed language | **Canary 1B v2** (NVIDIA, 8-bit) | 1.0 GB | Same 25 languages, but follows the language you choose, so it never guesses wrong. |
| Transcription, any language | **Whisper** tiny → large-v3-turbo | 75 MB – 1.6 GB | 99 languages; `tiny` for very small machines. |
| Transcription, experimental | **EmbeddingGemma 2 speech** (community reader on EmbeddingGemma 2's audio encoder) | 980 MB | English only, about 4 % WER on read speech, no punctuation, CPU through `ai-edge-litert`. Opt-in; "Automatic" never picks it. |
| Speech detection | **Silero VAD** | 2 MB | Knows when someone is speaking. |
| Search | **EmbeddingGemma 2** (Google, 8-bit) | 350 MB | The same embedding model Google Foresight uses, 100+ languages. |
| Notes and answers | **Gemma 4 E2B / E4B / 12B** (Google, 4-bit) | 2.8 / 4.6 / 7.2 GB | Choose by how much memory you have. Or use **Ollama**, **LM Studio** or **llama.cpp** instead. |
| Read aloud (optional) | **Kokoro 82M** | 120 MB | Natural voices in 8 languages. |

**Transcription language.** Settings → Transcription has **Automatic** and the full list of languages the chosen model
supports. If you know the language, choose it: automatic detection can guess wrong on short or mixed audio. With the
default "Automatic" model setting, Lumina uses Parakeet for automatic detection, Canary when you pick a European language,
and Whisper for any other language.

**Live transcript in the notch** (desktop app, Settings → Transcription): while you record, a black island grows out of the notch (or the top edge of the screen) with the last three lines of the transcript. Click it to return to the meeting.

**Delete data** (Settings → Delete data): delete all chats, all sources, all meetings or everything, passages included. Settings and models stay.

Settings → Models lists everything grouped by what it does: chat and notes, transcription, embeddings and read aloud, and a **Running now** panel with a Stop button to free the memory of the local model whenever you want.

**Already use Ollama, LM Studio or llama.cpp?** Lumina finds them on their usual ports and lists their models; for
llama.cpp that is the [Llama](https://llama.app) desktop app (`127.0.0.1:9931`) or a plain `llama-server` (`127.0.0.1:8080`).
Any other OpenAI-compatible server works too.

## Connect your agents (MCP)

Lumina exposes ten tools: `search_knowledge`, `list_sources`, `get_document`, `add_note`, `add_web_page`, `query_meetings`,
`get_meeting`, `rewrite_summary` (a meeting's summary the way you ask, or with a preset), `save_meeting_to_brain` and
`save_meeting_to_openblocks`.
If you use [AI WorkStudio](https://lautaro005.github.io/workstudio/), its single MCP server already includes them as
`lumina__*`.

**Claude Code**

```bash
claude mcp add lumina -- lumina mcp
```

**Claude Desktop, Cursor and others** (stdio):

```json
{ "mcpServers": { "lumina": { "command": "lumina", "args": ["mcp"] } } }
```

Clients that connect to a URL can use `http://127.0.0.1:47770/mcp` with the token from Settings → Agents, where you can
also copy these snippets with the full path filled in.

**AIs in the cloud** (Claude.ai, ChatGPT, Manus...): Settings → Agents → **By URL** gives you an address to paste as a custom
connector. It is off by default, read-only unless you say otherwise, and carries a secret you can renew. Choose how it is
published: Tailscale Funnel (recommended: free, and the URL never changes), ngrok, or Cloudflare with or without an account.
Tailscale gives one URL per computer, so brain, OpenBlocks, Spaces, AI WorkStudio and Lumina take turns: when one takes it,
the one that had it turns its own off. If you use AI WorkStudio, connect through its URL, which already includes Lumina.

## Commands

| Command | What it does |
|---|---|
| `lumina` | Open Lumina in your browser |
| `lumina app` | Open the desktop app (window + tray icon) |
| `lumina mcp` | MCP server for agents (stdio) |
| `lumina update` | Update to the latest version |
| `lumina doctor` | Check microphones, models and model servers |
| `lumina models` | List models · `lumina models download <id>` |
| `lumina uninstall` | Remove the command and the app (keeps your data) |

Your data lives in `~/.lumina/data` (`%USERPROFILE%\.lumina\data` on Windows).

## How it works

```mermaid
flowchart LR
  mic[Microphone] --> vad[Silero VAD]
  sys[Computer audio] --> vad
  vad --> stt[Parakeet · Canary · Whisper]
  stt --> tr[(Transcript)]
  cues[Your cues] --> llm[Gemma 4 / Ollama / LM Studio / llama.cpp]
  tr --> llm
  llm --> notes[Enhanced notes + summary]
  files[Files and folders] --> emb[EmbeddingGemma 2]
  notes --> emb
  tr --> emb
  emb --> db[(ChromaDB)]
  db --> chat[Chat · Live assistance]
  db --> mcp[MCP server]
```

- **Backend:** Python (FastAPI) on `127.0.0.1:47770`, SQLite for meetings, ChromaDB for the vector index,
  onnxruntime for Parakeet, Canary, EmbeddingGemma 2 and Silero, CTranslate2 for Whisper, llama.cpp for Gemma 4.
- **Interface:** React + TypeScript, served by the backend; the same page runs in the browser and in the desktop app.
- **Desktop:** Tauri 2 (Rust), a window and a tray icon that start and stop the local server.
- **System audio:** a Core Audio process tap on macOS 14.2+ (ScreenCaptureKit on macOS 13), WASAPI loopback on Windows, the PulseAudio/PipeWire monitor on Linux.

## Build from source

You need [uv](https://docs.astral.sh/uv/), Node.js 22+ and, for the desktop app, Rust.

```bash
git clone https://github.com/Lautaro005/lumina && cd lumina
uv sync
(cd web && npm install && npm run build)   # builds the UI into lumina/ui
uv run lumina                               # opens http://127.0.0.1:47770
```

`uv.lock` is not committed (uv writes it on each computer).

Desktop app: `cd apps/desktop && npm install && npm run tauri build`. Or let the installer build it:
`curl -fsSL https://lautaro005.github.io/lumina/install.sh | sh -s -- --build-app`.

Tests: `uv run pytest` · `cd apps/desktop/src-tauri && cargo test`.

**Releasing:** bump the version in every file (`python3 scripts/check_version.py` lists any that disagree), add the
CHANGELOG entry and merge to `main`. The *Tag release* workflow creates `v<version>` and starts the release build.

## FAQ

**Does it need a GPU?** No. Every default runs on the CPU. On Apple Silicon, Gemma 4 uses the GPU automatically.

**How much memory?** Transcription and search fit in about 2 GB. Gemma 4 E2B wants 8 GB of RAM in total, E4B 12 GB,
12B 16 GB. With less, connect a smaller model through Ollama, LM Studio or llama.cpp.

**Does it identify who is speaking?** It separates **You** (your microphone) from **Others** (the computer's audio).
Telling apart several people in the same stream is planned.

**Why does macOS ask for permissions, and how often?** Once. The last step of the first-run setup has an **Allow**
button for the microphone and one for the computer's audio (also in Settings → Permissions). Starting a meeting never
opens a permission window: if one is missing, the meeting says so and links to Settings. macOS keeps the answer for
Lumina's small audio helper (`data/bin/LuminaAudio.app`), which updates do not replace, so updating does not ask again.
On macOS 14.2 and later the computer's audio needs only **System Audio Recording**, not screen recording.

**An update failed with an error about `uv.lock`.** Since 0.1.6 `uv.lock` is no longer part of the code: each computer
keeps its own, so a different version of uv cannot block `git pull`. Updating from 0.1.5 or earlier: if it fails, delete
`~/.lumina/uv.lock` one last time and run `lumina update`.

**Is it a Google product?** No. It is an independent, open alternative to Google AI Edge Foresight that needs no Google
account and runs on macOS, Windows and Linux.

## License

Lumina is **free to use, modify and share, but not to sell**: [Apache-2.0 with the Commons Clause](LICENSE). You may not
sell Lumina or a product or service (including hosting or paid support) whose value comes substantially from it. This makes
it source-available rather than OSI open source.

The models keep their own licenses (Apache-2.0, MIT, CC-BY-4.0), shown in the app before each download.

Security issues: please report them privately as described in [SECURITY.md](SECURITY.md).

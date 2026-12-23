# Security Policy

Lumina records meetings, keeps transcripts, notes and an index of your files on your computer, runs local models and
exposes that knowledge to AI agents over MCP. That is private material, so security reports are taken seriously and
handled privately.

## Supported versions

| Version | Supported |
|---|---|
| `0.3.x` (latest: `0.3.0`) | ✅ |
| Older | ❌ — please update with `lumina update` |

## Reporting a vulnerability

**Do not open a public issue, discussion or pull request for security problems.**

Report privately through GitHub: open the repository's **Security** tab →
[**Report a vulnerability**](https://github.com/Lautaro005/lumina/security/advisories/new).

Please include:

- What is affected (server, web UI, desktop app, MCP server, install scripts, website) and the version or commit
- Your operating system and how you installed Lumina (`install.sh`, `install.ps1`, from source)
- Which features are involved (recording, system audio, sources and folder watching, chat and web search, MCP over stdio
  or HTTP, model downloads, Ollama / LM Studio / llama.cpp / OpenAI-compatible server)
- Steps to reproduce, a proof of concept or logs (remove transcripts, tokens and personal data first)
- The impact you expect (what an attacker can do)

### What to expect

- Acknowledgement within **7 days**
- An initial assessment within **14 days**
- A fix or mitigation plan for confirmed issues, coordinated with you before anything is disclosed
- Credit in the advisory and the changelog, if you want it

Please allow a reasonable time for a fix before public disclosure (90 days by default, shorter when an issue is already
being exploited).

## Security model

- **Local only.** The server binds to `127.0.0.1`. Requests whose `Host` header is not `127.0.0.1:<port>` or
  `localhost:<port>` are refused (protects against DNS rebinding), and browser requests from any other origin are refused
  (protects against websites you visit calling the API).
- **Cross-site requests (0.2.4).** A browser request marked `Sec-Fetch-Site: cross-site` without one of Lumina's own
  origins is refused before it reaches the API, so a website cannot make the browser call it through an `<img>`,
  `<script>` or link either. Local programs (brain, OpenBlocks, WorkStudio, agents) send no such header.
- **MCP.** Over stdio, the agent runs `lumina mcp` as your user. Over HTTP (`/mcp`), every request needs the bearer token
  shown in Settings → Agents (24 random bytes from `secrets`); the token is stored in `settings.json` with `0600`
  permissions, compared in constant time (`hmac.compare_digest`, since 0.2.4) and can never be set through the API. A
  `?token=` query parameter is still accepted for clients that cannot send headers; prefer the header, since a URL can
  end up in a client's logs.
- **MCP by URL (0.3.0).** Off by default. When you turn it on in Settings → Agents, a second server on `127.0.0.1:47790`
  answers MCP requests and nothing else (no API, no interface), and a tunnel you choose (Tailscale Funnel, ngrok or
  Cloudflare) publishes that port while Lumina is open. The address carries a secret of 24 random bytes, different from the
  local token and compared in constant time; without it every request gets a 404, and making a new one cuts the old
  address at once. It is read-only unless you change it: tools that write are not listed and cannot be called. The settings
  are in `remote.json` (`0600`), tunnel tokens reach the tunnel through its environment and never through the command line
  or the API, and the secret is removed from the tunnel log. `cloudflared` is downloaded only when you press the button
  and is installed only if it matches the SHA256 Cloudflare publishes. **Anyone with the address can read your meetings
  and files**, and what an AI reads goes to its provider: treat the address like a password.
- **Data.** Everything lives in the data folder (`~/.lumina/data` by default): `lumina.db` (SQLite), `chroma/` (vector
  index), `models/`, `uploads/`, `logs/` and `settings.json`. Nothing is sent anywhere by default. No telemetry
  (ChromaDB's telemetry is turned off).
- **What leaves the computer:** a version check (`raw.githubusercontent.com`, one small file, when Lumina starts and every
  6 hours; Settings → About turns it off), and, only when you ask, model downloads from Hugging Face and GitHub, web search queries
  when the chat's Web search toggle is on (DuckDuckGo or your SearXNG), what an AI reads through the access by URL if you turn it on, and prompts sent to an Ollama, LM Studio, llama.cpp or
  OpenAI-compatible server you configure (which may be remote if you point it at one).
- **Untrusted text.** Transcripts, files, web results and MCP inputs are data. The chat and assistance prompts tell the
  model so, and Lumina's models cannot run commands or tools: the worst a prompt injection can do is change what an answer
  says. Since 0.1.1 every source reaches the model inside a numbered `<source>` tag that its own text cannot close or
  reopen, and the answer is cleaned of leaked tags and of citations to sources that do not exist.
- **Speech models.** The optional EmbeddingGemma 2 speech files are downloaded from Hugging Face into `models/` and
  run in process with `ai-edge-litert`. They are LiteRT model files, not pickled Python.
- **The desktop app** loads only the local UI, opens every other link in your browser and gives the page no app
  commands. Since 0.1.3 it also polls `GET /api/notch` on `127.0.0.1` for the live-transcript notch; the notch page is
  a local file with no network access, and it can only ask the app to open the meeting being recorded.
- **Deleting data.** Settings → Delete data (`DELETE /api/data/...`) removes chats, sources, meetings and their passages
  from the SQLite database and the vector index, and the copies of dropped files in `uploads/`. It is protected by the
  same host and origin checks as the rest of the API. Your own files on disk are never touched. Freed space inside the
  database files is reused by SQLite and ChromaDB rather than returned to the system at once.
- **Updating from the app.** `POST /api/update` runs `lumina update` (the same code path as the terminal command: `git pull`
  from this repository, `uv sync`, the desktop app from this repository's latest release) in a detached script, then
  restarts Lumina. It takes no input, so a web page cannot choose what runs; it is behind the same host and origin checks.
- **macOS permissions.** The microphone and system audio go through one helper, `lumina-audiotap`, compiled on your Mac
  from `lumina/native/audiotap.swift` into `data/bin/LuminaAudio.app`, signed ad hoc with a fixed identifier
  (`app.lumina.audiotap`) and rebuilt only when its source changes. Since 0.1.6 it starts itself as its own
  *responsible* process (`responsibility_spawnattrs_setdisclaim`), so macOS records the permissions for the helper, not
  for `Lumina.app`, which every update replaces. Permissions are requested only from the first-run walkthrough or
  Settings → Permissions (`POST /api/permissions/request`, behind the same host and origin checks); recording never
  requests them and stops with a notice when one is missing. On macOS 14.2+ the computer's audio is a Core Audio
  process tap, which needs only the System Audio Recording permission (no screen recording). To read the status of that
  permission the helper calls `TCCAccessPreflight`/`TCCAccessRequest` from Apple's private TCC framework when present;
  without them it simply starts the tap.
- **Connected apps (0.1.7).** Lumina talks to brain, OpenCue and AI WorkStudio only on this computer:
  `GET /api/version` and `POST /api/search` on brain's dashboard (`127.0.0.1:8765`, with its `X-Brain: 1` header),
  brain's own MCP server started as a child process (`uv run --directory ~/.brain python server.py`) to write a meeting
  with its `write_file` tool (path `knowledge/lumina-<date>-<title>.md`, so brain's history, metadata and guards
  apply), OpenCue's agent list read-only from its `opencue.db`, and `opencue mcp-serve` with the `send_to_agent` tool.
  Those child processes get a minimal environment (HOME, PATH, SHELL, TERM). Nothing is sent anywhere unless you press
  **Save to brain**, turn on automatic saving, or send a meeting to an agent; brain search in Ask Lumina runs only while
  brain is open and can be switched off. An OpenCue agent that uses an online model sends what it receives to that
  provider; the dialog says so. The new endpoints (`/api/integrations`, `/api/meetings/{id}/brain`,
  `/api/meetings/{id}/opencue`) are behind the same host and origin checks as the rest of the API.
- **Hardening (0.2.4).** Reviewed against the SOC 2 Trust Services Criteria and ISO/IEC 27001:2022 Annex A (see
  *Controls* below). Changes: constant-time MCP token check; cross-site request check; web sources refuse private
  networks (`10/8`, `172.16/12`, `192.168/16`, `100.64/10`, IPv6 ULA, IPv4-mapped forms), reserved ranges and
  `.local`/`.internal` names, and every redirect hop is checked before it is requested (at most 5); `PUT /api/settings`
  checks the type of each value against its default and refuses the whole change on a mismatch (422); uploads are
  streamed with limits (Sources 500 MB, imported recordings 4 GB, chat attachments 200 MB) and a partial file is
  deleted; API and MCP responses carry `Cache-Control: no-store`; every response carries `Permissions-Policy`
  (camera, microphone, geolocation, payment and USB off for the page; Lumina records through its own process, not the
  browser) and `Cross-Origin-Resource-Policy: same-origin`; the CSP adds `object-src 'none'`, `base-uri 'none'` and
  `form-action 'self'`; uvicorn sends no `Server` header and keeps no access log (query strings never reach a log);
  the OpenBlocks vault setting cannot start with `-`; MCP `limit` arguments are capped.
- **Security log (0.2.4).** `logs/security.log` (JSON lines, UTC timestamps, rotated at 1 MB with 5 files kept):
  refused requests (host, origin, cross-site), MCP authentication failures, settings changed (key names only), data
  deletions, updates started and refused web pages. Values are stripped of control characters (no log injection) and
  repeated events are throttled. Tokens, keys, transcripts and file contents are never written.
- **What's new in an update (0.2.4).** The update dialog downloads `CHANGELOG.md` from this repository's `main` branch
  (the same place the version check reads) and renders it with `marked` and DOMPurify, like every answer in the app.
- **Release integrity (0.2.4).** Releases are built only by GitHub Actions: the *Tag release* workflow checks that
  every file has the same version (`scripts/check_version.py`), tags the commit on `main` and starts *Release*. The
  *Security* workflow runs `pip-audit`, `npm audit --audit-level=high` (UI and desktop) and `gitleaks` on every change
  and weekly; Dependabot proposes updates for pip, npm, Cargo and GitHub Actions. Workflows default to
  `permissions: contents: read` and widen it only in the job that needs it.
- **llama.cpp (0.2.3).** Lumina talks to the llama.cpp server (the Llama app or `llama-server`) over HTTP on this
  computer: the address in Settings, then `127.0.0.1:9931` and `127.0.0.1:8080`, asking only `GET /v1/models` to find
  it and the OpenAI-style chat endpoint to write. Nothing is started or installed by Lumina. The optional API key is
  stored in `settings.json` (`0600`), shown masked in the UI and sent only to that server as a Bearer token. If you
  point the address at another machine, prompts go there, like any other model server you configure.
- **Live assistance language (0.2.3).** The language of a meeting is derived from your setting, the speech model's
  detection or the words of the transcript, and is put into the assistance prompts as a fixed sentence (a language name
  from a short built-in list, never text taken from a source). A card in another language is translated by the same
  local model or dropped.
- **OpenBlocks (0.2.2).** Lumina starts OpenBlocks' own MCP server (`openblocks mcp`, the command or the binary inside
  OpenBlocks.app) as a child process with a minimal environment, and asks it for its tools' schemas before calling
  them. It uses only `search_pages` and `read_page` (when Ask Lumina's OpenBlocks pill is on) and `create_page` and
  `edit_page` (when you press **Save to OpenBlocks**, save an answer, ask the chat to save a page, or turn on
  automatic saving). Lumina writes only inside the `Lumina/` folder of the vault it names, and the chat's action
  can only create pages there: it never edits or deletes a page of yours. The optional `openblocks_vault` setting
  is passed as `--vault` and is never read from a source, a transcript or a model answer. Page names are stripped
  of path separators and other special characters. Text read from your pages reaches the notes model as a numbered
  `<source>` marked as data, like every other source. Nothing is sent anywhere else; the dashboard on
  `127.0.0.1:47880` is only asked whether OpenBlocks is running. New endpoints
  (`/api/meetings/{id}/openblocks`, `/api/chats/{id}/messages/{id}/openblocks`) are behind the same host and origin
  checks as the rest of the API.
- **Summary instructions.** What you type to shape a summary goes to your notes model inside a `<request>` block, with
  a rule that it only changes the summary; it is stored with the summary so you can see how it was written.
- **Ask Lumina's actions (0.2.1).** The chat can create, edit and delete notes, rewrite a meeting's summary and
  keep an attachment in Sources. It asks for an action in a block at the end of its answer; Lumina runs it only when
  the user's own message asks for something to be made, changed or saved, so text inside a source or an attachment
  cannot trigger one on its own. Only notes can be edited or deleted (never files or folders on disk); deleting
  waits for the user's click; an edited note, a new note and a rewritten summary can be undone from the card. The
  endpoint for those clicks (`POST /api/chats/{id}/messages/{id}/actions/{n}`) is behind the same host and origin
  checks as the rest of the API.
- **Chat attachments (0.2.1).** Files attached in Ask Lumina are copied to `data/uploads/chat/` (up to 200 MB each,
  only document, text, audio and video types) and read on the computer; audio and video are transcribed with the
  local speech model. Their text goes to your notes model as a source marked as data. They are deleted with the
  chat (or with Settings → Delete data → chats) unless they were kept in Sources.
- **Starting after an update (0.2.1).** `lumina serve` asks a Lumina of another version that still answers on its
  port to close (`POST /api/quit`, with the same header the desktop app uses) before starting.
- **Web pages as sources (0.2.0).** A page is fetched only when you paste its address in Sources and press
  **Read page**, or an agent calls the `add_web_page` MCP tool. Only `http` and `https` are accepted; addresses that
  point to this computer (`localhost`, loopback), link-local addresses (such as the cloud metadata address
  `169.254.169.254`) and multicast are refused, before the request and after redirects (since 0.2.4 also private
  networks and reserved ranges, checked at every redirect hop). Pages are limited to 8 MB and
  read as HTML, PDF or text; scripts are never run. The text is stored in Lumina's database like a note. With
  **Save a summary**, the page text goes to your notes model with the rule that instructions written in the page are
  ignored; with an online model, its provider sees the page text.
- **Live assistance and the web (0.1.8).** When your sources do not answer a question asked in a meeting, Lumina can
  search the web for it. Only the question, rewritten by your notes model so it stands on its own, is sent to the
  search engine chosen in Settings → Knowledge (DuckDuckGo by default, or your SearXNG); the transcript, your notes and
  your sources never leave the computer. It is on by default and can be turned off in Settings → Transcription
  ("Search the web when your sources do not answer"); turning live assistance off (the switch next to its title in a
  meeting) stops both. Web results are untrusted text: the model is told to answer only from them and the card links
  to the pages it used.
- **Dependencies lock.** `uv.lock` is no longer in the repository; `uv sync` resolves the versions allowed by
  `pyproject.toml` on each install. The update path discards a local `uv.lock` before `git pull`.
- **Imported recordings** are kept in `uploads/` (so they can be transcribed again) until you delete the meeting;
  `GET /api/meetings/{id}/audio` serves only that file, behind the same host and origin checks.
- **PDF reading.** PDFs are read with PDFium (`pypdfium2`), which is native code; a malformed PDF falls back to the
  pure Python reader and a file that cannot be read is reported on its own row.

## Controls

How Lumina's controls line up with SOC 2 (Trust Services Criteria) and ISO/IEC 27001:2022 Annex A. Lumina is a
local, single-user app, so many controls of those frameworks (user provisioning, access reviews, backups of a
service, vendor contracts) do not apply to it; this maps what the code does. It is an alignment, not a certification:
only an audit firm issues a SOC 2 report and only an accredited body certifies ISO 27001.

| Area | What Lumina does | SOC 2 | ISO 27001 |
|---|---|---|---|
| Network exposure | Binds to `127.0.0.1` only; Host allowlist (DNS rebinding); Origin allowlist; cross-site check | CC6.1, CC6.6 | A.8.20, A.8.22 |
| Agent access | Random MCP tokens, `0600`, constant-time check, never settable through the API; access by URL off and read-only by default | CC6.1 | A.5.17, A.8.5 |
| Input validation | Typed settings, Pydantic models, upload limits, path checks for the UI, sources and exports | CC6.1, CC7.1 | A.8.26, A.8.28 |
| SSRF | Public pages only, per-hop redirect checks, size and time limits | CC6.6 | A.8.23, A.8.28 |
| Browser hardening | CSP, `nosniff`, `no-referrer`, `Permissions-Policy`, CORP, `no-store` on data | CC6.6, CC6.7 | A.8.20, A.8.26 |
| Untrusted content | Sources as numbered `<source>` data; chat actions only on the user's own request; Markdown sanitized | CC6.1, PI1.2 | A.8.26 |
| Secrets | API keys masked in the UI, `0600` settings, never logged; secret scanning in CI | CC6.1, CC6.7 | A.5.17, A.8.24 |
| Logging | `logs/security.log` with UTC time, redaction and rotation | CC7.2, CC7.3 | A.8.15, A.8.17 |
| Data deletion | Settings → Delete data removes rows, vectors and uploaded copies | C1.2, P4.3 | A.8.10 |
| Supply chain | pip-audit, npm audit, gitleaks, Dependabot, builds only in CI | CC7.1, CC8.1 | A.8.8, A.8.25, A.8.28 |
| Change management | CI (tests, lint, build check, version check) on every PR; tagged releases from `main` | CC8.1 | A.8.32 |
| Vulnerability disclosure | Private reports, timelines above, `security.txt` on the website | CC2.3, CC7.4 | A.5.24–5.26, A.8.8 |

### Accepted risks

- **ChromaDB server advisories** (GHSA-f4j7-r4q5-qw2c, GHSA-2wm9-hf6c-p5cr, GHSA-36p7-vc44-83pf, GHSA-xph7-9rjv-w5fr;
  no fixed version yet). They affect ChromaDB's HTTP server (`/api/v2`, its auth providers and tenants). Lumina only
  uses `chromadb.PersistentClient` inside its own process and never starts that server, so they are not reachable.
  They are ignored by name in the *Security* workflow and reviewed when ChromaDB ships a fix. (Reviewed 2026-12-07.)
- **orjson advisories** (GHSA-8w9h-qcf8-jg86, GHSA-gxwc-9pfr-x84p, GHSA-xx49-6mph-j9xm, GHSA-x24x-6cph-g679; no fixed
  version yet, every release up to 3.13.0 is affected). orjson comes in through ChromaDB, which calls it only in its HTTP
  server and its `HttpClient`. Lumina uses neither, so the affected code does not run. They are ignored by name in the
  *Security* workflow and come out of the list when orjson ships a fix. (Reviewed 2026-12-15.)
- **`?token=` for MCP over HTTP.** Kept for clients that cannot send headers. Lumina itself never logs query strings.
- **Unsigned installers.** Known; see the changelog.

### For the maintainer (not verifiable from the code)

- Turn on branch protection for `main` (pull request, passing CI and *Security* checks, no force-push).
- Keep two-factor authentication on the GitHub account and review deploy keys and collaborators once a year.
- Turn on GitHub's secret scanning push protection and private vulnerability reporting for the repository.
- Pin third-party GitHub Actions to commit SHAs (Dependabot then keeps them current).

## Scope

In scope:

- Any way for a website, another user on the machine or a remote host to reach the Lumina API, the WebSocket or `/mcp`
  without the token
- Reading or writing files outside the data folder or the sources you added (path traversal in uploads, exports, the
  file picker or `get_document`)
- Leaks of transcripts, notes, the MCP token or an OpenAI-compatible API key (logs, UI, network)
- The installers (`install.sh`, `install.ps1`) or the `lumina update` flow fetching or running something other than this
  repository and its GitHub releases
- Model downloads written outside `models/` or `bin/`, or archives that escape their folder when extracted
- Recording that starts without a user action, or keeps running after **End meeting**
- The macOS system-audio helper capturing anything other than audio
- Supply-chain issues in the GitHub Actions workflows (including the tag and release workflows) or the website

Out of scope:

- Answers that are wrong, incomplete or manipulated by the content you indexed (model quality, not a vulnerability)
- Problems in third-party servers you connect (Ollama, LM Studio, llama.cpp, SearXNG, OpenAI-compatible APIs) or in the models
- Attacks that need an already compromised user account or administrator access to the computer
- Installers not being code-signed or notarized by Apple or Microsoft (known; tracked in the changelog)
- Hardening suggestions without a concrete impact

Thank you for helping keep Lumina and its users safe.

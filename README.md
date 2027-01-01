# Daneel.AI 🤖

[![CI](https://github.com/skislyakow/Daneel.AI/actions/workflows/ci.yml/badge.svg)](https://github.com/skislyakow/Daneel.AI/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Daneel.AI** (R. Daneel Olivaw) is a local, autonomous AI agent and personal exocortex built on `opencode-py>=1.8.0` and Ollama, with a Textual TUI, a multi-agent Planner → Coder → Reviewer workflow, cross-project long-term memory, hot-reloadable Python plugins, a read-only heartbeat daemon and an allowlist-only Telegram gateway. The project favors privacy, local-first operation and incremental expansion to household and work tasks.

## 🛠️ Stack

* **Language:** Python 3.10+ (development uses 3.12, see `.python-version`)
* **Dependency manager:** [uv](https://docs.astral.sh/uv/)
* **Agent runtime:** [OpenCode 2.x](https://opencode.ai) through `opencode-py>=1.8.0` (default) with [Ollama](https://ollama.com) for local models and free web-model failover
* **Default model:** `qwen3.5:4b` (the heuristic `qwen2.5:1.5b`/`qwen3.5:4b` routing applies to `--brain legacy` only)
* **Interface:** [Textual](https://textual.textualize.io/) terminal UI
* **HTTP client:** `httpx` (Ollama streaming, GitLab API, Telegram long-polling)
* **Storage:** SQLite sessions + FTS5 cross-project memory + human-readable `MEMORY.md`
* **Quality:** `pytest`, `ruff`, `mypy` (GitHub Actions CI)

## 🚀 Quick start

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Ollama, then pull the default model:
   ```bash
   ollama run qwen3.5:4b
   ```
2. Clone the project and install dependencies (uv creates `.venv` from `uv.lock`):
   ```bash
   uv sync
   ```
3. Start the agent (opens the TUI; default brain is `opencode`, mode `Build`, profile `general`):
   ```bash
   uv run daneel
   ```
   Or use plain-text mode / legacy Ollama core:
   ```bash
   uv run daneel --cli
   uv run daneel --brain legacy
   ```

In the TUI: type into the multiline input (it grows with the content), **Enter** sends the whole message, **Shift+Enter** inserts a newline. **Tab** toggles `Build`/`Plan`, **Ctrl+P** toggles automatic workflow routing, **Ctrl+L** clears the chat, **Ctrl+T** switches the interface language, **Ctrl+C** exits. Under the Russian keyboard layout the same physical keys work as **Ctrl+Д**, **Ctrl+Е** and **Ctrl+С**. Typing `/` opens a two-column command palette filtered as you type; **Up/Down** navigate and **Enter** (or a click) applies the command or opens its argument palette; **Escape** closes it. Local commands: `/lang en|ru`, `/reply auto|en|ru`, `/theme <name>`, `/model <name>`, `/think on|off`, `/router auto|manual`, `/mode build|plan`, `/profile <name>`, `/recommend [coding|general|reasoning]`, `/workflow <task>|auto|off`, `/review [uncommitted|staged|base <branch>|<mr_url>]`, `/memory [list|search <query>|edit|forget <id>]`, `/plugins reload`, `/sessions`, `/find <query>`, `/export [id]`, `/new`, `/latest`, `/tools`, `/status`, `/clear`, `/copy [all|last]`. Direct forms like `/lang ru` work too. `/tools` lists tools from the in-process MCP bridge and their mode; `/status` shows settings, profile, mode and workspace. While the agent works, an animated counter (`◌ Thinking · <model> · 2s` / `◌ Думаю · <model> · 2с`) and the active workflow phase appear in the chat; the bottom status line shows `path`, `Model`, duration, `tok/s`, agent and the `Workflow` indicator when auto-routing is on.

## 🖼️ Screenshots

| Chat | Command palette |
| :---: | :---: |
| ![Chat with the agent](docs/images/chat.svg) | ![Slash command palette](docs/images/commands.svg) |

![Session palette with delete icons](docs/images/sessions.svg)

These SVGs are exported from the headless Textual interface. Regenerate them with:

```bash
uv run python scripts/generate_screenshots.py
```

## 🌍 Run from anywhere

Install the project as a global uv tool from the repository directory:

```bash
uv tool install --editable .
uv tool update-shell        # only if uv's bin directory is not on PATH
```

Then `daneel` is available from any directory:

```bash
daneel
daneel --cli --lang ru --reply ru
daneel daemon --daemon-once
```

`--editable` means source changes are picked up without reinstalling. After changing dependencies, re-run `uv tool install --editable --force .` so the tool environment picks up the new packages. Remove the tool with `uv tool uninstall daneel`.

## ⚙️ Configuration

Settings are read from environment variables; CLI flags take precedence. A local `.env` file in the project root is loaded automatically on startup (real environment variables win). It is gitignored; the sample `.env` intentionally does **not** set `DANEEL_WORKSPACE`, so the working directory follows wherever you launch `daneel`.

| Variable | Meaning | Default |
| --- | --- | --- |
| `DANEEL_BRAIN` | Agent runtime (`opencode` / `legacy`) | `opencode` |
| `OLLAMA_BASE_URL` | Ollama API address | `http://localhost:11434` |
| `DANEEL_MODEL` | Selected model name | `qwen3.5:4b` |
| `DANEEL_HOME` | Global home for memory, profiles and plugins | `~/.daneel` |
| `DANEEL_LLMFIT_BIN` | Path to the `llmfit` binary (otherwise looked up in `PATH`) | unset |
| `DANEEL_PROFILE` | Default agent profile | `general` |
| `DANEEL_WORKFLOW_AUTO` | Route every chat message through `/workflow` (`1`/`0`) | `0` |
| `DANEEL_WEB_DAILY_LIMIT` | Daily web-provider request budget | `50` |
| `DANEEL_TELEGRAM_TOKEN` | Telegram bot token for `daneel telegram` | unset |
| `DANEEL_TELEGRAM_ALLOWED_USERS` | Comma-separated allowed Telegram user IDs (mandatory) | unset |
| `GITLAB_TOKEN` | GitLab API token for `/review <mr_url>` (`GL_TOKEN` or `glab auth token` also supported) | unset |
| `DANEEL_THINK` | Reasoning mode (`on`/`off`) | `off` |
| `DANEEL_ROUTER` | Model choice (`auto`/`manual`, legacy runtime) | `auto` |
| `DANEEL_NUM_CTX` | Request context size (legacy runtime) | `4096` |
| `DANEEL_NUM_PREDICT` | Max generated tokens (legacy runtime) | `512` |
| `DANEEL_TEMPERATURE` | Sampling temperature (legacy runtime) | `0.4` |
| `DANEEL_KEEP_ALIVE` | How long Ollama keeps the model loaded (legacy runtime) | `30m` |
| `DANEEL_WORKSPACE` | Safety boundary for filesystem operations | current directory |
| `DANEEL_LANG` | Interface language (`en`/`ru`) | `en` |
| `DANEEL_REPLY` | Reply mode (`auto`/`en`/`ru`) | `auto` |
| `DANEEL_THEME` | Textual theme name | `daneel` |
| `DANEEL_SESSION_DB` | Path to the session SQLite database | platform-specific user data dir |
| `DANEEL_ENABLE_FS_TOOLS` | Enable read-only filesystem tools (`1`/`true`/`yes`) | unset (disabled) |
| `DANEEL_ENABLE_WRITE_TOOLS` | Enable text-write tools (`1`/`true`/`yes`) | unset (disabled) |

`DANEEL_WORKSPACE` is the safety boundary for filesystem tools; by default it is the directory from which `daneel` was started — not the directory with the source code. Set it explicitly only if you want to pin every session to one folder.

Interface language, reply mode, theme, model, mode (`Build`/`Plan`), `workflow_auto` and profile are persisted in `settings.json` under `DANEEL_HOME`. Explicit environment variables and CLI flags override and become the saved values.

## ⚡ Model choice and speed

In `opencode` mode the model never switches by chat-routing rules and is remembered across restarts (saved `/model` outranks `.env` defaults). When a web model is selected, free web providers fail over automatically (`DANEEL_WEB_DAILY_LIMIT` caps daily web requests) and local Ollama is the final fallback; see `docs/free-model-sources.md`. `/model` opens a palette of models from `/api/model`, and `/think on|off` toggles reasoning. With [llmfit](https://github.com/AlexsJones/llmfit) installed, `/recommend [coding|general|reasoning]` shows a bordered table of local models suited to your CPU/RAM/GPU (fit, memory, estimated tok/s, `ollama pull ...`), and choosing a local model with `Marginal`/`Too Tight` fit in `/model` produces a non-blocking warning toast. The agent can call the read-only MCP tool `hardware_recommend_models` for the same diagnostics. If `llmfit` is absent, `/recommend` prints install hints (`winget install --exact --id AlexsJones.llmfit`, `brew install llmfit`, `uv tool install llmfit`) and no external call is made.

In `--brain legacy` mode, requests are sent with `think: false`, 4096-token context, 512-token output cap, temperature 0.4 and `keep_alive: 30m`. The cheap heuristic router sends short simple messages to `qwen2.5:1.5b` and tool/code/long requests to `qwen3.5:4b` (tool calls always use the heavy model). `/router auto|manual` controls that legacy behavior.

## 🌐 Languages

The interface is English by default; the agent's reply language is configured independently.

```bash
uv run daneel --lang ru                       # Russian interface
uv run daneel --reply ru                      # agent always replies in Russian
DANEEL_LANG=ru DANEEL_REPLY=ru daneel --cli  # language via environment
```

* `--lang {en,ru}` sets the interface language. In the TUI, use `/lang en|ru` or **Ctrl+T** to switch without restarting.
* `--reply {auto,en,ru}` sets the reply language. `auto` (the default) tells the model to answer in the same language as the user's message. Use `/reply` in the TUI to change it during a session.
* UI strings live in `daneel/i18n.py`; profile instructions live in `daneel/profiles_data/`.

## 🎨 Themes

Textual themes control the whole palette (chat log, input, panels, status bar). Two custom themes ship with the project — `daneel` (dark, default) and `daneel-light` — plus built-in Textual themes (`nord`, `dracula`, `gruvbox`, `catppuccin-*`, etc.).

```bash
uv run daneel --theme dracula
DANEEL_THEME=nord daneel
```

In the TUI, run `/theme <name>` to switch instantly or `/theme` to list available themes. The terminal font is controlled by your terminal emulator; a monospace font with good Cyrillic coverage is recommended.

## 🧠 Agent runtime

`DANEEL_BRAIN=opencode` (default) runs conversations through `opencode-py>=1.8.0` with an in-process `MCPToolBridge` (`mcp_servers=`), and `DANEEL_BRAIN=legacy` keeps the original Ollama core for rollback.

### Workflows & Code Review

Instead of blocking permission dialogs, Daneel uses two modes: **`Build`** (all actions allowed) and **`Plan`** (read-only; mutating actions are rejected with a chat hint). Toggle with **Tab** or `/mode build|plan`; the bottom status line shows the active mode, model, elapsed time and estimated `tok/s`.

* `/workflow <task>` runs the `Planner → Coder → Reviewer` pipeline (`StreamingDevWorkflow`, built on `AsyncDevWorkflow` from `opencode-py`) with live progress deltas and three bordered stage panels in the chat. Workspace snapshots provide a diff fallback outside git repositories.
* `/workflow auto|off` or **Ctrl+P** toggles automatic routing of every message through the workflow (paused in `Plan` mode; persisted in `settings.json`, `DANEEL_WORKFLOW_AUTO`, `--workflow-auto`). Web quota and provider cooldowns are tracked by `ModelPolicy`.
* `/review` reviews uncommitted changes (`git diff HEAD` with `--cached` fallback); `/review staged` checks the index; `/review base <branch>` compares with a base branch (`git diff <branch>...HEAD`); `/review https://gitlab.com/.../-/merge_requests/42` fetches the MR diff, title and description via GitLab API (`GITLAB_TOKEN` / `GL_TOKEN` / `glab auth token`). The `ReviewVerdict` is rendered in a bordered panel with severity counts, file/line issues, suggestions, duration and cost, and saved to the current session.

### Zero-Footprint Profiles & Hot-Reload Plugins

Agent profiles are passed programmatically via `Opencode(config=...)`: **no `.opencode/` directory is created in `DANEEL_WORKSPACE`**.

* Built-in profiles `general`, `home`, `corp` and `python-backend` are packaged in `daneel/profiles_data/*.md`.
* Add or override profiles with `~/.daneel/profiles/*.md|*.yaml|*.toml` (override via `DANEEL_PROFILES_DIR`).
* Choose one with `--profile`, `DANEEL_PROFILE` or `/profile <name>` (with argument palette). `DaneelRouter` only selects the agent name for notes/log/document requests without overriding the chosen model.
* User plugins in `~/.daneel/plugins/*.py` (override via `DANEEL_PLUGIN_DIR`) marked with `@daneel_tool` are registered as MCP tools on the same bridge. Changes are hot-reloaded by file `mtime`/`size` before each request, or immediately via `/plugins reload`. Plugin code is trusted local Python.

### Global Exocortex Memory

Long-term memory spans projects and lives under `DANEEL_HOME` (`~/.daneel` by default):

* `~/.daneel/MEMORY.md` — human-readable facts, preferences and decisions.
* `~/.daneel/memory.sqlite3` — FTS5 index over content, tags and workspace, with LIKE fallback and automatic import of personal notes from the session database.
* MCP tools `memory_save`, `memory_search`, `memory_forget` are available to every agent, and all profiles instruct the agent to search past context and offer to save important decisions.
* `/memory [list|search <query>|forget <id>|edit]` displays a bordered panel of facts, searches across projects, removes outdated entries, or opens `MEMORY.md` in the system editor.

### Background Daemon & Telegram Gateway

* `daneel daemon` (or `--daemon`, `--daemon-once`) runs periodic tasks from `~/.daneel/tasks.toml` (`[[tasks]] name, prompt, interval, workspace`) strictly in **Plan / read-only** mode, recording last-run times in `daemon_state.json` and output in `daemon.log`.
* `daneel telegram` runs an isolated `httpx` long-polling adapter using the same core in read-only mode. It refuses to start without both `DANEEL_TELEGRAM_TOKEN` and a non-empty `DANEEL_TELEGRAM_ALLOWED_USERS` whitelist (Telegram numeric user IDs); unauthorized users are ignored. Commands: `/status`, `/memory`, `/review`, or a plain question.

## 💾 Session history

Every completed exchange is saved automatically to a local SQLite database, so the context survives `Ctrl+C`.

* `/sessions` — open the session palette; **Up/Down** and **Enter** load a session, type to filter.
* `/find <query>` — full-text search across all saved messages; **Enter** loads the matching session.
* `/export [id]` — export a session to Markdown in the current workspace without overwriting existing files.
* `/new` — start a fresh session.
* In `/sessions`, **Delete** or the **✕** icon removes a session after confirmation.

The database path comes from `DANEEL_SESSION_DB` or the platform-specific user data directory (`platformdirs`).

## 🧰 Tools

Domain tools (notes, logs, documents, email drafts), workspace-bounded filesystem tools (`DANEEL_ENABLE_FS_TOOLS`, `DANEEL_ENABLE_WRITE_TOOLS`), global memory tools and user plugins are exposed through one in-process `MCPToolBridge` attached via `mcp_servers=`. All bundled tools run **without a confirmation dialog**; the legacy registry still supports `requires_confirmation=True`. `memory_save` / `memory_search` / `memory_forget` are always available, `hardware_recommend_models` exposes read-only `llmfit` diagnostics when installed, and `draft_email` writes Markdown drafts into `workspace/drafts/` without overwriting.

## 📋 Copying chat

Right-click selected text in the chat log to copy just that fragment; right-click the input field to paste at the cursor. System clipboard access uses `pyperclip` with a silent in-app fallback (on Linux: `xclip`/`xsel` or `wl-copy`/`wl-paste`). `/copy` copies the visible transcript, `/copy last` only the latest answer. Feedback appears as a short top-right notification.

## 🧩 Code layout

* `main.py` — entry point: `--cli`, `--brain`, `--profile`, `--workflow-auto`, `--daemon`, `--telegram`.
* `daneel/core.py`, `daneel/router.py` — legacy Ollama core, conversation history and heuristic model router.
* `daneel/opencode_brain.py`, `daneel/model_policy.py` — `AsyncOpencode` adapter, Build/Plan modes, web-provider failover, cost and quota accounting.
* `daneel/mcp_tools.py`, `daneel/encoding.py` — single `MCPToolBridge` registry, domain/filesystem/memory/plugin/hardware tools, cp1251 mojibake repair.
* `daneel/hardware.py` — async `llmfit` adapter (`recommend`, `check_model`, `doctor`), `/recommend` panel and `/model` fit warnings.
* `daneel/profiles.py`, `daneel/profiles_data/`, `daneel/plugins.py` — Zero-Footprint profiles and hot-reload `@daneel_tool` plugins.
* `daneel/workflow.py`, `daneel/review.py` — `StreamingDevWorkflow` (Planner → Coder → Reviewer) and `AsyncCodeReviewer` with git/GitLab diffs.
* `daneel/memory.py` — `MEMORY.md` + FTS5 SQLite global memory.
* `daneel/daemon.py`, `daneel/telegram.py` — read-only heartbeat and allowlist Telegram gateway.
* `daneel/storage.py` — SQLite sessions, FTS5 search, notes and Markdown export.
* `daneel/config.py`, `daneel/i18n.py`, `daneel/theme.py`, `daneel/commands.py`, `daneel/tui.py` — settings, localization, themes, slash-command registry and thin Textual layer.
* `daneel/agents/`, `daneel/tools/` — domain tool implementations and legacy tool contracts.
* `daneel/cli.py`, `daneel/confirmation.py`, `daneel/clipboard.py` — CLI helpers.
* `scripts/generate_screenshots.py`, `tests/` — screenshot export and test suite.

Run checks locally with:

```bash
uv run pytest
uv run ruff check .
uv run mypy daneel
```

Coding conventions and design rules are documented in `CODING_STANDARDS.md`; architecture and roadmap in `ARCHITECTURE.md` and `.scratch/opencode-brain/map.md`.

## 📦 Dependencies & CI

All dependencies are declared in `pyproject.toml` and pinned in `uv.lock` (commit the lock file). GitHub Actions (`.github/workflows/ci.yml`) runs `pytest`, `ruff check .` and `mypy daneel` on every push and pull request.

```bash
uv add <package>
uv lock --upgrade
uv sync
```

## 💻 VS Code

Editor settings are local and ignored by git (`.vscode/`):

```json
{
  "python.defaultInterpreterPath": "${workspaceFolder}/.venv/bin/python",
  "python.terminal.activateEnvironment": true
}
```

On Windows use `${workspaceFolder}/.venv/Scripts/python.exe`.

## 🤖 Agent skills (OpenCode)

A set of [skills](https://github.com/mattpocock/skills) for planning and development is installed **locally** and is not committed (`.agents/skills/` and `skills-lock.json` are in `.gitignore`). To set up a new environment:

```bash
npx --yes skills@latest add mattpocock/skills -a opencode \
  --skill setup-matt-pocock-skills --skill grill-with-docs --skill grilling \
  --skill domain-modeling --skill to-spec --skill to-tickets \
  --skill implement --skill tdd --skill codebase-design \
  --skill code-review --skill diagnosing-bugs -y
```

Specs and tickets live in `.scratch/`; conventions are in `docs/agents/issue-tracker.md` and `docs/agents/domain.md`.

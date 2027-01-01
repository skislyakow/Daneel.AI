# Daneel.AI 🤖

**Daneel.AI** (R. Daneel Olivaw) is a local, autonomous AI agent with an open architecture. The project is built around privacy, offline (on-premise) operation, and gradual expansion to household and work tasks.

## 🎯 MVP goal

Build a minimal working protocol between the user, the agent, and a local LLM, with room to grow into a multi-agent system.

## 🛠️ Stack

* **Language:** Python 3.10+ (development uses 3.12, see `.python-version`)
* **Dependency manager:** [uv](https://docs.astral.sh/uv/)
* **Model runtime:** [Ollama](https://ollama.com)
* **Default model:** `qwen2.5:1.5b` (fast and lightweight for tests) or `llama3.2:3b`
* **HTTP client:** `httpx` (async requests and streaming Ollama responses)
* **Interface:** [Textual](https://textual.textualize.io/) terminal UI
* **Tests:** `pytest` + `pytest-asyncio`

## 🚀 Quick start

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Ollama, then pull a model:
   ```bash
   ollama run qwen2.5:1.5b
   ```
2. Clone the project and install dependencies (uv creates `.venv` and uses the versions from `uv.lock`):
   ```bash
   uv sync
   ```
3. Start the agent (opens the TUI):
   ```bash
   uv run daneel
   ```
   Or run the plain-text mode:
   ```bash
   uv run daneel --cli
   ```

In the TUI: type into the multiline input (it grows with the content), **Enter** sends the whole message, **Shift+Enter** inserts a newline. **Ctrl+L** clears the chat, **Ctrl+T** switches the interface language, **Ctrl+C** exits. Under the Russian keyboard layout, the same physical keys work as **Ctrl+Д**, **Ctrl+Е** and **Ctrl+С**. Typing `/` opens a command palette: the command name and a dimmed description are shown as two columns, filtered as you type. Use **Up/Down** to navigate and **Enter** (or a mouse click) to open the highlighted command's arguments; commands without arguments run immediately. In the argument palette, type a letter to filter the values, navigate with **Up/Down**, and press **Enter** to apply the value instantly — the input is cleared and the change takes effect without another command. **Escape** closes the palette. `/lang`, `/reply`, `/copy`, `/theme` (installed themes) and `/sessions` (saved sessions) use argument palettes; `/new` and `/clear` run right away. The command palette itself opens with `/`. Direct forms like `/lang ru` still work. Local commands: `/lang en|ru`, `/reply auto|en|ru`, `/theme <name>`, `/model <name>`, `/think on|off`, `/router auto|manual`, `/sessions`, `/find <query>`, `/export [id]`, `/new`, `/latest`, `/tools`, `/status`, `/clear`, `/copy [all|last]`. `/tools` lists enabled tools and their confirmation mode; `/status` shows the active model, routing, reasoning, language, theme, workspace, and tool count in the same read-only palette. While the agent works, a dim golden animated counter (`◌ Thinking · qwen2.5:1.5b · 2s` / `◌ Думаю · qwen2.5:1.5b · 2с`) appears in the chat directly beneath the answer line; when the answer is done, the same line changes to a short summary (`● Thought · qwen2.5:1.5b · 2s` / `● Думал · qwen2.5:1.5b · 2с`). The current workspace directory, active model and routing mode are always visible at the bottom of the window. The chat follows new output automatically until you scroll it manually; use `/latest` to return to the newest message. File reads and directory listings are shown as bordered panels with the target path and line numbers, similar to the file view in OpenCode. When a panel is shown, the assistant's duplicate free-form description of the same content is suppressed. Directory-listing questions (including `Покажи содержимое Downloads`) are handled by a direct `list_directory` call, so the panel always appears; large results are truncated for the model but shown in full in the panel; listings use aligned TYPE/NAME/SIZE columns, and simple markdown emphasis in assistant answers is rendered instead of shown as literal asterisks.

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
```

`--editable` means source changes are picked up without reinstalling. After changing dependencies, re-run `uv tool install --editable --force .` so the tool environment picks up the new packages. Remove the tool with `uv tool uninstall daneel`.

## ⚙️ Configuration

Settings are read from environment variables; CLI flags take precedence. A local `.env` file in the project root is loaded automatically on startup (real environment variables win). It is gitignored; see `.env` for the recommended values. The sample `.env` intentionally does **not** set `DANEEL_WORKSPACE`, so the working directory follows wherever you launch `daneel`.

| Variable | Meaning | Default |
| --- | --- | --- |
| `OLLAMA_BASE_URL` | Ollama API address | `http://localhost:11434` |
| `DANEEL_MODEL` | Model name | `qwen3.5:4b` |
| `DANEEL_THINK` | Reasoning mode (`on`/`off`) | `off` |
| `DANEEL_ROUTER` | Model choice (`auto`/`manual`) | `auto` |
| `DANEEL_NUM_CTX` | Request context size | `4096` |
| `DANEEL_NUM_PREDICT` | Max generated tokens | `512` |
| `DANEEL_TEMPERATURE` | Sampling temperature | `0.4` |
| `DANEEL_KEEP_ALIVE` | How long Ollama keeps the model loaded | `30m` |
| `DANEEL_WORKSPACE` | Root directory for future agent operations | current directory |
| `DANEEL_LANG` | Interface language (`en`/`ru`) | `en` |
| `DANEEL_REPLY` | Reply mode (`auto`/`en`/`ru`) | `auto` |
| `DANEEL_THEME` | Textual theme name | `daneel` |
| `DANEEL_SESSION_DB` | Path to the session SQLite database | platform-specific user data dir |
| `DANEEL_ENABLE_FS_TOOLS` | Enable read-only filesystem tools (`1`/`true`/`yes`) | unset (disabled) |
| `DANEEL_ENABLE_WRITE_TOOLS` | Enable text-write tools (`1`/`true`/`yes`) | unset (disabled) |

`DANEEL_WORKSPACE` is the safety boundary for both filesystem tool groups. By default it is the directory from which `daneel` was started — not the directory with the source code. Set it explicitly only if you want to pin every session to one folder.

The interface language, reply mode, theme, model, reasoning mode and router mode are persisted in `settings.json`. Changes made in the TUI are saved immediately. Explicit environment variables and CLI flags override the saved values **and become the new saved values**; when neither is provided, the saved values are used.

## ⚡ Model choice and speed

Requests are sent with `think: false`, a 4096-token context, a 512-token output cap, temperature 0.4 and `keep_alive: 30m`. This keeps the default `qwen3.5:4b` responsive while leaving tool support available.

* `/model` opens a palette of installed models (from `GET /api/tags`); choosing one switches immediately and sets the router to manual.
* `/think on|off` toggles reasoning without restarting — enable it for hard problems.
* `/router auto|manual` controls the heuristic router. In `auto`, simple short messages go to `qwen2.5:1.5b`, while tool requests, code, long or complex messages go to `qwen3.5:4b`. Use `/model` to pin a model manually.
* The bottom status line shows the current workspace and active model.

The router is a cheap heuristic layer, not an LLM call, so it adds no latency. Tool calls always use the heavy model because the small one often ignores tools.

## 🌐 Languages

The interface is English by default; the agent's reply language is configured independently.

```bash
uv run daneel --lang ru                       # Russian interface
uv run daneel --reply ru                      # agent always replies in Russian
DANEEL_LANG=ru DANEEL_REPLY=ru daneel --cli  # language via environment
```

* `--lang {en,ru}` sets the interface language. In the TUI, use `/lang en|ru` or **Ctrl+T** to switch without restarting.
* `--reply {auto,en,ru}` sets the reply language. `auto` (the default) tells the model to answer in the same language as the user's message; `en` and `ru` force a specific language. Use `/reply` in the TUI to change it during a session.
* The system prompt itself stays in English; only its final language instruction changes. UI strings live in `daneel/i18n.py`.

## 🎨 Themes

Textual themes control the whole palette (chat log, input, panels, status bar). Two custom themes ship with the project — `daneel` (dark, default) and `daneel-light` — and all built-in Textual themes are available too (`nord`, `dracula`, `gruvbox`, `catppuccin-*`, `solarized-*`, `rose-pine*` and others).

```bash
uv run daneel --theme dracula
DANEEL_THEME=nord daneel
```

In the TUI, run `/theme <name>` to switch instantly or `/theme` to list available themes. Unknown names fall back to the default.

The terminal font is controlled by your terminal emulator, not by the application. A monospace font with good Cyrillic coverage (for example Cascadia Code or JetBrains Mono) is recommended.

## 🧰 Tools

Set `DANEEL_ENABLE_FS_TOOLS=1` to add two read-only tools: `list_directory` and `read_file`. Set `DANEEL_ENABLE_WRITE_TOOLS=1` to add `write_file` and `append_file`: they stay inside `DANEEL_WORKSPACE` (the current directory by default), cap content at 64 KB, and run without a confirmation dialog. Paths resolving outside the workspace are rejected. Deleting, renaming, and command execution are not included.

All bundled tools run **without a confirmation dialog**. The registry still supports `requires_confirmation=True` for any future tool that needs it, and both interfaces keep confirmation callbacks for that case. The original design and its tickets live in `.scratch/tool-confirmation/`.

For example, ask «прочитай README.md» — the agent will call `read_file` and answer using the returned text. Tool calling needs a model that supports it: `qwen3.5:4b` works reliably, while the light `qwen2.5:1.5b` often ignores tools. The router sends tool requests to the heavy model automatically; the default model is `qwen3.5:4b` (also set in `.env`).

The filesystem specification and tickets live in `.scratch/filesystem-tools/`.

## 📋 Copying chat

Right-click text selected in the chat log to copy just that fragment. Right-click the input field to paste text at the cursor: the system clipboard is used when available, otherwise Daneel's own clipboard is used silently. On Linux, system clipboard access needs `xclip`/`xsel` (X11) or `wl-copy`/`wl-paste` (Wayland); headless and SSH sessions fall back to the in-app clipboard. `/copy` copies the whole visible transcript (messages, errors, and system notes), while `/copy last` copies only the latest agent answer. Feedback is localized and shown as a short notification in the top-right corner that disappears after two seconds; if nothing is selected or the chat is empty, a warning notification is shown instead. Both commands are listed in the `/` palette.

Copying uses the terminal clipboard protocol (OSC52), which works in most terminals but not in all of them.

## 🧠 Agent runtime

`DANEEL_BRAIN=opencode` (default, or `--brain opencode`) runs the conversation through [OpenCode](https://opencode.ai) via `opencode-py>=1.8.0`; OpenCode 2.x must be installed or downloaded by the SDK, and Ollama models are addressed as `ollama/<model>`. The model is never switched by chat routing rules and is remembered across restarts (a saved `/model` outranks `.env` defaults); local Ollama is the starting default. When a web model is selected, free web providers fail over automatically (`DANEEL_WEB_DAILY_LIMIT` caps daily web requests) and fall back to Ollama last. See `docs/free-model-sources.md`. Instead of confirmation prompts, use `Build` (all actions allowed) and `Plan` (read-only) modes, toggled with `Tab` or `/mode build|plan`. `/workflow <task>` runs the Planner → Coder → Reviewer pipeline (`AsyncDevWorkflow` from `opencode-py`) with live progress and three bordered stage panels in the chat. `/workflow auto|off` or `Ctrl+P` toggles automatic routing of every message through the workflow (paused in `Plan` mode; persisted in `settings.json`, `DANEEL_WORKFLOW_AUTO`, `--workflow-auto`; web quota is tracked by `ModelPolicy`). Domain, filesystem and plugin tools are exposed through one in-process `MCPToolBridge` (`mcp_servers=`). Zero-footprint agent profiles (`general`, `home`, `corp`, `python-backend`) live in `daneel/profiles_data/` with overrides in `~/.daneel/profiles/` and are passed via `config` (no `.opencode/` is created in the workspace); choose one with `--profile`, `DANEEL_PROFILE` or `/profile`. Python plugins in `~/.daneel/plugins/*.py` marked with `@daneel_tool` are hot-reloaded by mtime or `/plugins reload`. `DaneelRouter` only selects the agent name without overriding the chosen model. `/review [uncommitted|staged|base <branch>|<gitlab_mr_url>]` reviews git diffs or GitLab Merge Requests (`GITLAB_TOKEN`/`GL_TOKEN`/`glab`) via `AsyncCodeReviewer` and renders a verdict panel in the chat. Cross-project memory lives in `~/.daneel/MEMORY.md` and an FTS5 SQLite index (`DANEEL_HOME`), exposed as `memory_save`/`memory_search`/`memory_forget` and `/memory`. `daneel daemon` runs read-only periodic tasks from `~/.daneel/tasks.toml`; `daneel telegram` exposes an allowlist-only long-polling gateway (`DANEEL_TELEGRAM_TOKEN`, `DANEEL_TELEGRAM_ALLOWED_USERS`). `--brain legacy` selects the built-in Ollama client.

## 💾 Session history

Every completed exchange is saved automatically to a local SQLite database, so the context survives `Ctrl+C`.

* `/sessions` — open the session palette; select a session with **Up/Down** and press **Enter** to load it, or type to filter.
* `/find <query>` — full-text search across all saved messages; press **Enter** in the results palette to load the matching session.
* `/export [id]` — export a session to a Markdown file in the current workspace (the current session by default). Existing files are kept: a numeric suffix is added instead of overwriting.
* `/new` — start a fresh session.
* In the session palette, press **Delete** or click the **✕** icon at the right of a row to remove that session. A confirmation dialog is shown before deletion.

The database path comes from `DANEEL_SESSION_DB` or the platform-specific user data directory (`platformdirs`). The file is created automatically. Sessions keep the full message history, including tool calls, but only user and agent text is rendered in the chat.

## 🧩 Code layout

* `daneel/core.py` — core logic: streaming `/api/chat`, conversation history, the tool-call loop, and error handling.
* `daneel/clipboard.py` — system clipboard reads with an in-app fallback.
* `daneel/config.py` — environment-based settings with CLI overrides.
* `daneel/i18n.py` — interface strings, language resolution, and system prompt assembly.
* `daneel/storage.py` — SQLite session store; the only module that knows about the database.
* `daneel/theme.py` — custom Daneel themes, theme resolution, and registration.
* `daneel/agents/` — agent profiles, `DaneelRouter`, the home agent's note tools and the corp agent's log, document and email-draft tools.
* `daneel/cli.py` — plain-text confirmation prompt with injected input/output.
* `daneel/confirmation.py` — shared confirmation wiring and argument rendering used by both interfaces.
* `daneel/tools/` — tool contracts and registry; the extension point for agent operations. `tools/filesystem.py` adds opt-in read-only `list_directory`/`read_file` plus separately opt-in `write_file`/`append_file`, all bounded by the workspace. All bundled tools run without a confirmation dialog. The corp agent's log tools work on any log file; its document tools accept `.md` and `.txt` files only. `draft_email` saves Markdown drafts to `drafts/` in the workspace without overwriting existing files.
* `daneel/tui.py` — thin Textual layer: chat log, input field, localized messages.
* `main.py` — entry point; `--cli` selects the plain-text mode.
* `tests/` — core, config, i18n, theme, tools, storage, and TUI tests with a mock HTTP transport.

The agent logic is separated from the interface, so another UI or additional workers can be added without rewriting the core. Run the tests with:

```bash
uv run pytest
```

Coding conventions and design rules are documented in `CODING_STANDARDS.md`.

## 📦 Dependencies

All dependencies are declared in `pyproject.toml`; exact versions are pinned in `uv.lock`.

```bash
uv add <package>        # add a dependency
uv lock --upgrade       # update all packages to the latest compatible versions
uv sync                 # recreate the environment from the lock file
```

Commit `uv.lock` — it guarantees a reproducible environment.

## 💻 VS Code

Editor settings are local and ignored by git (`.vscode/`): paths to the interpreter differ between machines. Create `.vscode/settings.json` yourself, pointing Python/Pylance at the `.venv` interpreter:

```json
{
  "python.defaultInterpreterPath": "${workspaceFolder}/.venv/bin/python",
  "python.terminal.activateEnvironment": true
}
```

On Windows use `${workspaceFolder}/.venv/Scripts/python.exe` instead. If Pylance still cannot find installed packages (`httpx`, `textual`), run **Python: Select Interpreter** → `.venv` and reload the window.

## 🤖 Agent skills (OpenCode)

A set of [skills](https://github.com/mattpocock/skills) for planning and development is installed **locally** and is not committed (`.agents/skills/` and `skills-lock.json` are in `.gitignore`). To set up a new environment, run:

```bash
npx --yes skills@latest add mattpocock/skills -a opencode \
  --skill setup-matt-pocock-skills --skill grill-with-docs --skill grilling \
  --skill domain-modeling --skill to-spec --skill to-tickets \
  --skill implement --skill tdd --skill codebase-design \
  --skill code-review --skill diagnosing-bugs -y
```

To update, re-run the full `add` command. `npx skills@latest update` only knows the skills recorded in the local `skills-lock.json`, which is not committed, so the full `add` is more reliable.

Typical feature workflow (skills are invoked via `@skill-id`):

1. `@setup-matt-pocock-skills` — once per repository; already done for this one.
2. `@grill-with-docs` — in-depth interview, glossary, and ADRs.
3. `@to-spec` — a spec in `.scratch/<feature>/spec.md`.
4. `@to-tickets` — tickets in `.scratch/<feature>/issues/`.
5. `@implement` — implementation with TDD and a final code review.

A worked example is `.scratch/tool-confirmation/`: a spec and two resolved tickets for the confirmation feature.

Specs and tickets, along with `AGENTS.md`, `docs/agents/*.md`, and any `GLOSSARY.md` or `docs/adr/` files that get created, are committed so the context and decisions travel with the code. See `docs/agents/issue-tracker.md` and `docs/agents/domain.md` for the conventions.

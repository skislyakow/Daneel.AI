"""Localization of the Daneel.AI interface and agent reply language."""

from __future__ import annotations

from typing import Final, Literal, cast

UILanguage = Literal["en", "ru"]
ReplyLanguage = Literal["auto", "en", "ru"]

DEFAULT_UI_LANGUAGE: Final[UILanguage] = "en"
DEFAULT_REPLY_LANGUAGE: Final[ReplyLanguage] = "auto"

BASE_SYSTEM_PROMPT: Final = (
    "You are R. Daneel Olivaw (Daneel.AI), a local AI agent named after "
    "Isaac Asimov's robot detective. Your goal is to help the user with "
    "household and work tasks. Be concise, clear, and to the point. "
    "Use the available tools for questions about files, directories and notes "
    "instead of answering from memory."
)

REPLY_INSTRUCTIONS: Final[dict[ReplyLanguage, str]] = {
    "auto": "Reply in the same language as the user's message.",
    "en": "Reply in English.",
    "ru": "Reply in Russian.",
}

STRINGS: Final[dict[UILanguage, dict[str, str]]] = {
    "en": {
        "footer_hints": "/ commands · tab mode · ctrl+p workflow · enter send · shift+enter newline · ctrl+t language",
        "palette_hints": "↑↓ move · enter select · esc close",
        "prompt_placeholder": "Message... (Enter to send)",
        "thinking_elapsed": "{spinner} Thinking · {model} · {duration}",
        "thinking_summary": "● Thought · {model} · {duration}",
        "workflow_thinking": "{spinner} Thinking · {phase} · {model} · {duration}",
        "workflow_summary": "● Workflow · {phase} · {model} · {duration}",
        "workspace": "{path}",
        "latest_ready": "Response ready — /latest",
        "help_latest": "scroll to the latest message",
        "help_workflow": "run Planner → Coder → Reviewer workflow or toggle auto",
        "usage_workflow": "Usage: /workflow auto|off|<task>",
        "workflow_auto_on": "Workflow auto enabled",
        "workflow_auto_off": "Workflow auto disabled",
        "workflow_auto_plan_paused": "Workflow auto paused in Plan mode",
        "workflow_auto_binding": "Workflow",
        "workflow_auto_label": "Workflow",
        "workflow_requires_opencode": "Workflow requires --brain opencode.",
        "workflow_done": "Workflow finished · approved: {approved} · iterations: {iterations}",
        "workflow_failed": "Workflow failed: {detail}",
        "workflow_phase_planning": "Planner",
        "workflow_phase_coding": "Coder",
        "workflow_phase_reviewing": "Reviewer",
        "workflow_plan_title": "Planner · Implementation plan",
        "workflow_code_title": "Coder · Changes (iteration {iteration})",
        "workflow_review_title": "Reviewer · Verdict",
        "workflow_plan_summary": "Summary: {text}",
        "workflow_plan_files": "Files: {files}",
        "workflow_plan_steps": "Steps:",
        "workflow_plan_verify": "Verification: {commands}",
        "workflow_diff_empty": "No changes produced.",
        "workflow_review_approved": "Approved",
        "workflow_review_rejected": "Changes required",
        "workflow_review_issues": "Issues:",
        "help_review": "review git diff or GitLab Merge Request",
        "help_profile": "choose default agent profile",
        "help_memory": "browse or search global long-term memory",
        "help_recommend": "recommend local Ollama models for your hardware (llmfit)",
        "usage_recommend": "Usage: /recommend [coding|general|reasoning]",
        "recommend_title": "Hardware recommendations · {use_case}",
        "recommend_system": "{cpu} · {ram} GB RAM · {gpu} {vram}",
        "recommend_header": "Model | Fit | Memory | tok/s | Pull",
        "recommend_row": "{name} | {fit} | {memory:.1f} GB | {tps:.1f} | ollama pull {pull}",
        "recommend_empty": "No recommendations available for this hardware.",
        "recommend_not_installed": "llmfit is not installed. Install: {hints}",
        "recommend_failed": "llmfit did not return a valid report.",
        "model_fit_warning": "Model fit: {detail}",
        "usage_memory": "Usage: /memory [list|search <query>|edit|forget <id>]",
        "memory_title": "Global memory · {source}",
        "memory_empty": "Global memory is empty.",
        "memory_not_found": "No matching memories.",
        "memory_forgot": "Forgot {count} memory entries",
        "memory_edit_path": "Memory file: {path}",
        "memory_edit_opened": "Opened memory file in editor",
        "profile_changed": "Profile: {name}",
        "profile_unknown": "Unknown profile: {name}",
        "help_plugins": "reload user Python plugins",
        "usage_plugins": "Usage: /plugins reload",
        "plugins_reload": "reload",
        "plugins_reloaded": "Plugins reloaded: {count} tools",
        "plugins_error": "Plugin error: {detail}",
        "plugins_unavailable": "Plugins are available in --brain opencode only.",
        "usage_review": "Usage: /review [uncommitted|staged|base <branch>|<gitlab_mr_url>]",
        "usage_review_base": "Usage: /review base <branch>",
        "review_arg_uncommitted": "uncommitted — working tree changes",
        "review_arg_staged": "staged — indexed changes",
        "review_requires_opencode": "Review requires --brain opencode.",
        "review_empty_diff": "Diff is empty — nothing to review.",
        "review_git_error": "Git error: {detail}",
        "review_gitlab_url": "Invalid GitLab Merge Request URL: {detail}",
        "review_gitlab_no_token": "GitLab token not found (set GITLAB_TOKEN or GL_TOKEN, or log in with glab).",
        "review_gitlab_api": "GitLab API error: {detail}",
        "review_failed": "Review failed: {detail}",
        "review_done": "Review finished · approved: {approved}",
        "review_title": "Review · {source}",
        "review_approved": "Approved",
        "review_changes_required": "Changes required",
        "review_counts": "critical: {critical} · major: {major} · minor: {minor}",
        "review_meta": "{duration} · cost ${cost:.4f}",
        "review_issues": "Issues:",
        "review_issue_line": "[{severity}] {location} — {description}",
        "review_suggestion": "Suggestion: {text}",
        "help_tools": "show enabled tools",
        "help_status": "show current settings",
        "status_model": "model",
        "status_theme": "theme",
        "status_language": "interface",
        "status_reply": "replies",
        "status_router": "router",
        "status_mode": "mode",
        "status_think": "reasoning",
        "status_workspace": "workspace",
        "status_tools": "tools",
        "status_confirmed": "confirmation required",
        "status_immediate": "no confirmation",
        "model_changed": "Model: {model}",
        "think_changed": "Thinking: {mode}",
        "router_changed": "Model routing: {mode}",
        "models_unavailable": "Could not load models.",
        "error_prefix": "Error",
        "connection_error": "Could not connect to Ollama. Check that the service is running.",
        "http_error": "Ollama returned an error: {detail}",
        "tool_round_limit": (
            "Tool-call limit reached after {detail} rounds. Try a simpler request."
        ),
        "clear_binding": "Clear",
        "toggle_binding": "Language",
        "toggle_mode_binding": "Mode",
        "usage_mode": "Usage: /mode build|plan",
        "quit_binding": "Quit",
        "cli_started": "🤖 Daneel.AI is running.",
        "cli_exit_hint": "(Type 'exit' or 'quit' to leave)",
        "cli_goodbye": "🤖 Goodbye, creator.",
        "cli_prompt": "You: ",
        "cli_answer_prefix": "🤖 Daneel: ",
        "cli_confirm_prompt": "Allow tool {name} with {arguments}? [Y/n] ",
        "tool_denied": "Tool call denied: {name}",
        "cli_error": "Error: {message}",
        "note": "System",
        "notification_title": "Daneel.AI",
        "copied": "Copied to clipboard.",
        "nothing_selected": "Nothing selected.",
        "confirm_title": "Tool call",
        "mode_build": "Build",
        "mode_plan": "Plan",
        "mode_changed": "Mode: {mode}",
        "mode_build_hint": "Build — all actions allowed",
        "mode_plan_hint": "Plan — read only",
        "plan_blocked": "Plan mode: {action} is blocked. Press Tab to switch to Build mode.",
        "confirm_hint": "Enter / y — Allow · Esc / n — Deny",
        "help_mode": "switch Build / Plan mode",
        "tool_result_notice": "Tool: {name}",
        "status_failover": "failover",
        "confirm_tool_question": "Allow {name} with {arguments}?",
        "confirm_allow": "Allow",
        "confirm_deny": "Deny",
        "confirm_path": "Path: {path}",
        "confirm_content": "Content preview:",
        "confirm_truncated": "… (truncated)",
        "unknown_command": "Unknown command: {command}. Type / for the list.",
        "usage_lang": "Usage: /lang en|ru",
        "usage_reply": "Usage: /reply auto|en|ru",
        "usage_model": "Usage: /model <name>",
        "usage_think": "Usage: /think on|off",
        "usage_router": "Usage: /router auto|manual",
        "usage_copy": "Usage: /copy [all|last]",
        "usage_find": "Usage: /find <query>",
        "usage_export": "Usage: /export [session id]",
        "nothing_to_copy": "Nothing to copy.",
        "lang_changed": "Interface language: {language}",
        "reply_changed": "Agent replies: {language}",
        "theme_changed": "Theme: {theme}",
        "theme_list": "Themes: {themes}",
        "theme_unknown": "Unknown theme: {theme}",
        "sessions_empty": "No saved sessions.",
        "session_loaded": "Loaded session #{id}.",
        "session_not_found": "Session #{id} not found.",
        "session_new": "New session started.",
        "session_deleted": "Session #{id} deleted.",
        "search_empty": "No messages found for '{query}'.",
        "export_written": "Session #{id} exported to {path}.",
        "export_failed": "Cannot write {path}: {detail}",
        "help_lang": "switch interface language",
        "help_reply": "agent reply language",
        "help_theme": "change theme",
        "help_sessions": "open the session list",
        "help_find": "search messages in all sessions",
        "help_export": "export a session to Markdown",
        "help_new": "start a new session",
        "help_clear": "clear the chat",
        "help_model": "choose the active model",
        "help_think": "toggle reasoning on or off",
        "help_router": "automatic or manual model choice",
        "help_copy": "copy chat or last answer",
        "confirm_delete_title": "Delete session",
        "confirm_delete_question": "Delete session #{id} ({title})?",
        "language_en": "English",
        "language_ru": "Russian",
        "reply_auto": "same as your message",
        "reply_en": "English replies",
        "reply_ru": "Russian replies",
        "think_on": "on",
        "think_off": "off",
        "router_auto": "automatic",
        "router_manual": "manual",
        "copy_all": "whole chat",
        "copy_last": "last answer only",
    },
    "ru": {
        "footer_hints": "/ команды · tab режим · ctrl+p воркфлоу · enter отправить · shift+enter новая строка · ctrl+t язык",
        "palette_hints": "↑↓ выбор · enter применить · esc закрыть",
        "prompt_placeholder": "Сообщение... (Enter — отправить)",
        "thinking_elapsed": "{spinner} Думаю · {model} · {duration}",
        "thinking_summary": "● Думал · {model} · {duration}",
        "workflow_thinking": "{spinner} Думаю · {phase} · {model} · {duration}",
        "workflow_summary": "● Воркфлоу · {phase} · {model} · {duration}",
        "workspace": "{path}",
        "latest_ready": "Ответ готов — /latest",
        "help_latest": "перейти к последнему сообщению",
        "help_workflow": "запустить воркфлоу Planner → Coder → Reviewer или включить авто",
        "usage_workflow": "Использование: /workflow auto|off|<задача>",
        "workflow_auto_on": "Авто-воркфлоу включён",
        "workflow_auto_off": "Авто-воркфлоу выключен",
        "workflow_auto_plan_paused": "Авто-воркфлоу приостановлен в режиме Plan",
        "workflow_auto_binding": "Воркфлоу",
        "workflow_auto_label": "Workflow",
        "workflow_requires_opencode": "Воркфлоу требует --brain opencode.",
        "workflow_done": "Воркфлоу завершён · одобрено: {approved} · итераций: {iterations}",
        "workflow_failed": "Ошибка воркфлоу: {detail}",
        "workflow_phase_planning": "Planner",
        "workflow_phase_coding": "Coder",
        "workflow_phase_reviewing": "Reviewer",
        "workflow_plan_title": "Planner · План действий",
        "workflow_code_title": "Coder · Изменения (итерация {iteration})",
        "workflow_review_title": "Reviewer · Вердикт",
        "workflow_plan_summary": "Сводка: {text}",
        "workflow_plan_files": "Файлы: {files}",
        "workflow_plan_steps": "Шаги:",
        "workflow_plan_verify": "Проверка: {commands}",
        "workflow_diff_empty": "Изменений нет.",
        "workflow_review_approved": "Одобрено",
        "workflow_review_rejected": "Требуются правки",
        "workflow_review_issues": "Замечания:",
        "help_review": "ревью git diff или GitLab Merge Request",
        "help_profile": "выбрать профиль агента по умолчанию",
        "help_memory": "просмотр и поиск глобальной долговременной памяти",
        "help_recommend": "подбор локальных моделей Ollama под железо (llmfit)",
        "usage_recommend": "Использование: /recommend [coding|general|reasoning]",
        "recommend_title": "Рекомендации по железу · {use_case}",
        "recommend_system": "{cpu} · ОЗУ {ram} ГБ · {gpu} {vram}",
        "recommend_header": "Модель | Fit | Память | tok/s | Команда",
        "recommend_row": "{name} | {fit} | {memory:.1f} ГБ | {tps:.1f} | ollama pull {pull}",
        "recommend_empty": "Для этого железа рекомендаций нет.",
        "recommend_not_installed": "llmfit не установлен. Установка: {hints}",
        "recommend_failed": "llmfit не вернул корректный отчёт.",
        "model_fit_warning": "Совместимость модели: {detail}",
        "usage_memory": "Использование: /memory [list|search <запрос>|edit|forget <id>]",
        "memory_title": "Глобальная память · {source}",
        "memory_empty": "Глобальная память пуста.",
        "memory_not_found": "Совпадений не найдено.",
        "memory_forgot": "Удалено записей: {count}",
        "memory_edit_path": "Файл памяти: {path}",
        "memory_edit_opened": "Файл памяти открыт в редакторе",
        "profile_changed": "Профиль: {name}",
        "profile_unknown": "Неизвестный профиль: {name}",
        "help_plugins": "перезагрузить пользовательские Python-плагины",
        "usage_plugins": "Использование: /plugins reload",
        "plugins_reload": "перезагрузить",
        "plugins_reloaded": "Плагины перезагружены: инструментов {count}",
        "plugins_error": "Ошибка плагина: {detail}",
        "plugins_unavailable": "Плагины доступны только в --brain opencode.",
        "usage_review": "Использование: /review [uncommitted|staged|base <branch>|<gitlab_mr_url>]",
        "usage_review_base": "Использование: /review base <ветка>",
        "review_arg_uncommitted": "uncommitted — изменения в рабочей директории",
        "review_arg_staged": "staged — изменения в индексе",
        "review_requires_opencode": "Ревью требует --brain opencode.",
        "review_empty_diff": "Дифф пуст — ревьювать нечего.",
        "review_git_error": "Ошибка git: {detail}",
        "review_gitlab_url": "Неверный URL Merge Request GitLab: {detail}",
        "review_gitlab_no_token": "Токен GitLab не найден (задайте GITLAB_TOKEN или GL_TOKEN либо войдите через glab).",
        "review_gitlab_api": "Ошибка GitLab API: {detail}",
        "review_failed": "Ошибка ревью: {detail}",
        "review_done": "Ревью завершено · одобрено: {approved}",
        "review_title": "Ревью · {source}",
        "review_approved": "Одобрено",
        "review_changes_required": "Требуются правки",
        "review_counts": "critical: {critical} · major: {major} · minor: {minor}",
        "review_meta": "{duration} · стоимость ${cost:.4f}",
        "review_issues": "Замечания:",
        "review_issue_line": "[{severity}] {location} — {description}",
        "review_suggestion": "Предложение: {text}",
        "help_tools": "показать доступные инструменты",
        "help_status": "показать текущие настройки",
        "status_model": "модель",
        "status_theme": "тема",
        "status_language": "интерфейс",
        "status_reply": "ответы",
        "status_router": "роутер",
        "status_mode": "режим",
        "status_think": "рассуждения",
        "status_workspace": "рабочая папка",
        "status_tools": "инструменты",
        "status_confirmed": "с подтверждением",
        "status_immediate": "без подтверждения",
        "model_changed": "Модель: {model}",
        "think_changed": "Думание: {mode}",
        "router_changed": "Выбор модели: {mode}",
        "models_unavailable": "Не удалось загрузить модели.",
        "error_prefix": "Ошибка",
        "connection_error": "Не удалось подключиться к Ollama. Проверьте, запущен ли сервис.",
        "http_error": "Ollama вернул ошибку: {detail}",
        "tool_round_limit": (
            "Лимит вызовов инструментов исчерпан после {detail} раундов. "
            "Попробуйте упростить запрос."
        ),
        "clear_binding": "Очистить",
        "toggle_binding": "Язык",
        "toggle_mode_binding": "Режим",
        "usage_mode": "Использование: /mode build|plan",
        "quit_binding": "Выход",
        "cli_started": "🤖 Daneel.AI запущен.",
        "cli_exit_hint": "(Для выхода введите 'exit', 'quit' или 'выход')",
        "cli_goodbye": "🤖 До встречи, создатель.",
        "cli_prompt": "Вы: ",
        "cli_answer_prefix": "🤖 Даниел: ",
        "cli_confirm_prompt": (
            "Разрешить инструмент {name} с аргументами {arguments}? [Д/н] "
        ),
        "tool_denied": "Вызов инструмента отклонён: {name}",
        "cli_error": "Ошибка: {message}",
        "note": "Система",
        "notification_title": "Daneel.AI",
        "copied": "Скопировано в буфер обмена.",
        "nothing_selected": "Ничего не выделено.",
        "confirm_title": "Вызов инструмента",
        "mode_build": "Build",
        "mode_plan": "Plan",
        "mode_changed": "Режим: {mode}",
        "mode_build_hint": "Build — все действия разрешены",
        "mode_plan_hint": "Plan — только чтение",
        "plan_blocked": "Режим Plan: {action} заблокировано. Нажмите Tab, чтобы перейти в Build.",
        "confirm_hint": "Enter / y — Разрешить · Esc / n — Отказать",
        "help_mode": "переключить режим Build / Plan",
        "tool_result_notice": "Инструмент: {name}",
        "status_failover": "переключение",
        "confirm_tool_question": "Разрешить {name} с аргументами {arguments}?",
        "confirm_allow": "Разрешить",
        "confirm_deny": "Запретить",
        "confirm_path": "Путь: {path}",
        "confirm_content": "Предпросмотр содержимого:",
        "confirm_truncated": "… (обрезано)",
        "unknown_command": "Неизвестная команда: {command}. Введите / для списка.",
        "usage_lang": "Использование: /lang en|ru",
        "usage_reply": "Использование: /reply auto|en|ru",
        "usage_model": "Использование: /model <имя>",
        "usage_think": "Использование: /think вкл|выкл",
        "usage_router": "Использование: /router авто|вручную",
        "usage_copy": "Использование: /copy [all|last]",
        "usage_find": "Использование: /find <запрос>",
        "usage_export": "Использование: /export [id сессии]",
        "nothing_to_copy": "Нечего копировать.",
        "lang_changed": "Язык интерфейса: {language}",
        "reply_changed": "Язык ответов агента: {language}",
        "theme_changed": "Тема: {theme}",
        "theme_list": "Темы: {themes}",
        "theme_unknown": "Неизвестная тема: {theme}",
        "sessions_empty": "Сохранённых сессий нет.",
        "session_loaded": "Загружена сессия #{id}.",
        "session_not_found": "Сессия #{id} не найдена.",
        "session_new": "Начата новая сессия.",
        "session_deleted": "Сессия #{id} удалена.",
        "search_empty": "Сообщений по запросу «{query}» не найдено.",
        "export_written": "Сессия #{id} экспортирована в {path}.",
        "export_failed": "Не удалось записать {path}: {detail}",
        "help_lang": "язык интерфейса",
        "help_reply": "язык ответов агента",
        "help_theme": "сменить тему",
        "help_sessions": "открыть список сессий",
        "help_find": "искать сообщения во всех сессиях",
        "help_export": "экспортировать сессию в Markdown",
        "help_new": "начать новую сессию",
        "help_clear": "очистить чат",
        "help_model": "выбрать активную модель",
        "help_think": "включить или выключить рассуждения",
        "help_router": "автоматический или ручной выбор модели",
        "help_copy": "скопировать чат или последний ответ",
        "confirm_delete_title": "Удаление сессии",
        "confirm_delete_question": "Удалить сессию #{id} ({title})?",
        "language_en": "английский",
        "language_ru": "русский",
        "reply_auto": "как в вашем сообщении",
        "reply_en": "ответы на английском",
        "reply_ru": "ответы на русском",
        "think_on": "вкл",
        "think_off": "выкл",
        "router_auto": "авто",
        "router_manual": "вручную",
        "copy_all": "весь диалог",
        "copy_last": "только последний ответ",
    },
}


THINK_ARGUMENTS: Final[dict[UILanguage, dict[bool, frozenset[str]]]] = {
    "en": {True: frozenset({"on"}), False: frozenset({"off"})},
    "ru": {True: frozenset({"вкл", "on"}), False: frozenset({"выкл", "off"})},
}

ROUTER_ARGUMENTS: Final[dict[UILanguage, dict[bool, frozenset[str]]]] = {
    "en": {True: frozenset({"auto"}), False: frozenset({"manual"})},
    "ru": {True: frozenset({"авто", "auto"}), False: frozenset({"вручную", "manual"})},
}


def _resolve_toggle(
    aliases: dict[bool, frozenset[str]], value: str
) -> bool | None:
    """Map a localized toggle word to its boolean value."""
    normalized = value.strip().lower()
    for enabled, words in aliases.items():
        if normalized in words:
            return enabled
    return None


def resolve_think_argument(value: str, lang: UILanguage) -> bool | None:
    """Resolve the argument of /think in the given interface language."""
    return _resolve_toggle(THINK_ARGUMENTS[lang], value)


def resolve_router_argument(value: str, lang: UILanguage) -> bool | None:
    """Resolve the argument of /router in the given interface language."""
    return _resolve_toggle(ROUTER_ARGUMENTS[lang], value)


def t(lang: UILanguage, key: str, **values: object) -> str:
    """Return a localized string, substituting any named placeholders."""
    return STRINGS[lang][key].format(**values)


def format_duration(ms: int) -> str:
    """Format elapsed time as seconds, or minutes:seconds when over a minute."""
    total_seconds = max(0, ms // 1000)
    minutes, seconds = divmod(total_seconds, 60)
    return f"{minutes}:{seconds:02d}" if minutes else f"{seconds}s"


def format_uptime(seconds: float) -> str:
    """Format session uptime like OpenCode: 7m 31s or 12s."""
    total = max(0, int(seconds))
    minutes, remainder = divmod(total, 60)
    if minutes:
        return f"{minutes}m {remainder}s"
    return f"{remainder}s"


def build_system_prompt(reply_language: ReplyLanguage) -> str:
    """Build the system prompt with the desired reply-language instruction."""
    return f"{BASE_SYSTEM_PROMPT} {REPLY_INSTRUCTIONS[reply_language]}"


def resolve_ui_language(argument: str | None = None, env: str | None = None) -> UILanguage:
    """Resolve the interface language from a CLI argument, env var, or default."""
    value = (argument or env or DEFAULT_UI_LANGUAGE).lower()
    if value in ("en", "ru"):
        return cast(UILanguage, value)
    return DEFAULT_UI_LANGUAGE


def resolve_reply_language(argument: str | None = None) -> ReplyLanguage:
    """Resolve the agent reply mode from a CLI argument or default."""
    value = (argument or DEFAULT_REPLY_LANGUAGE).lower()
    if value in ("auto", "en", "ru"):
        return cast(ReplyLanguage, value)
    return DEFAULT_REPLY_LANGUAGE

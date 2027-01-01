"""Entry point for Daneel.AI: a Textual TUI with a plain-text fallback."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Awaitable, Callable
from io import TextIOWrapper
from typing import TYPE_CHECKING, cast

from daneel.agents import DaneelRouter
from daneel.agents.corp import create_corp_tools
from daneel.agents.home import create_home_tools
from daneel.cli import cli_confirmation, cli_plan_notice
from daneel.config import (
    PreferencesStore,
    Settings,
    environ_without_dotenv_overrides,
    load_env_file,
    resolve_brain,
)
from daneel.confirmation import install_confirmation
from daneel.core import Conversation, OllamaClient, OllamaError
from daneel.i18n import (
    UILanguage,
    resolve_reply_language,
    resolve_ui_language,
    t,
)
from daneel.mcp_tools import build_domain_bridge
from daneel.memory import MemoryStore
from daneel.plugins import PluginManager
from daneel.profiles import resolve_profile
from daneel.storage import SessionStore
from daneel.tools import ToolRegistry
from daneel.tools.filesystem import create_filesystem_tools, create_write_tools
from daneel.tui import DaneelApp

if TYPE_CHECKING:
    from daneel.opencode_brain import OpencodeBrain

# Windows consoles may use cp1251, which cannot encode emoji.
cast(TextIOWrapper, sys.stdout).reconfigure(encoding="utf-8")
cast(TextIOWrapper, sys.stderr).reconfigure(encoding="utf-8")

EXIT_KEYS = {"exit", "quit", "выход"}


async def run_cli(
    language: UILanguage,
    conversation: Conversation,
    closer: Callable[[], Awaitable[None]] | None = None,
) -> None:
    """Run the simple text mode without a full-screen interface."""
    print(t(language, "cli_started"))
    print(t(language, "cli_exit_hint") + "\n")

    try:
        while True:
            user_input = input(t(language, "cli_prompt"))
            if user_input.strip().lower() in EXIT_KEYS:
                print(t(language, "cli_goodbye"))
                break
            if not user_input.strip():
                continue

            conversation.select_model(user_input)
            print(t(language, "cli_answer_prefix"), end="", flush=True)
            try:
                async for chunk in conversation.stream_answer(user_input):
                    print(chunk, end="", flush=True)
            except OllamaError as exc:
                detail = t(language, exc.message_key, detail=exc.detail)
                print("\n" + t(language, "cli_error", message=detail), end="")
            print("\n")
    finally:
        if closer is not None:
            await closer()


def main() -> None:
    """Parse options, build the core objects, and start the chosen interface."""
    parser = argparse.ArgumentParser(description="Daneel.AI — local AI agent")
    parser.add_argument(
        "--cli",
        action="store_true",
        help="use plain text mode instead of the TUI",
    )
    parser.add_argument(
        "--lang",
        choices=("en", "ru"),
        default=None,
        help="interface language (overrides DANEEL_LANG)",
    )
    parser.add_argument(
        "--reply",
        choices=("auto", "en", "ru"),
        default=None,
        help="agent reply language; auto follows the user (overrides DANEEL_REPLY)",
    )
    parser.add_argument(
        "--theme",
        default=None,
        help="Textual theme name (overrides DANEEL_THEME)",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Ollama model name (overrides DANEEL_MODEL)",
    )
    parser.add_argument(
        "--think",
        choices=("on", "off"),
        default=None,
        help="reasoning mode (overrides DANEEL_THINK)",
    )
    parser.add_argument(
        "--router",
        choices=("auto", "manual"),
        default=None,
        help="model selection mode (overrides DANEEL_ROUTER)",
    )
    parser.add_argument(
        "--brain",
        choices=("legacy", "opencode"),
        default=None,
        help="agent runtime (overrides DANEEL_BRAIN)",
    )
    parser.add_argument(
        "--mode",
        choices=("build", "plan"),
        default=None,
        help="agent mode: unrestricted Build or read-only Plan (overrides DANEEL_MODE)",
    )
    parser.add_argument(
        "--daemon",
        action="store_true",
        help="run the read-only heartbeat daemon",
    )
    parser.add_argument(
        "--daemon-once",
        action="store_true",
        help="run due heartbeat tasks once and exit",
    )
    parser.add_argument(
        "--telegram",
        action="store_true",
        help="run the allowlist-only Telegram gateway",
    )
    parser.add_argument(
        "--profile",
        default=None,
        help="default agent profile (overrides DANEEL_PROFILE)",
    )
    parser.add_argument(
        "--workflow-auto",
        action="store_true",
        default=None,
        help="route every chat message through the workflow (overrides DANEEL_WORKFLOW_AUTO)",
    )
    args = parser.parse_args()

    explicit_env = set(os.environ)
    load_env_file()
    preferences = PreferencesStore.load()
    environ = environ_without_dotenv_overrides(
        os.environ, explicit_env, preferences.has_saved_model
    )
    settings = Settings.from_env(
        environ, preferences=preferences.preferences.with_environment(environ)
    )
    remember: dict[str, object] = {}
    if any(
        key in explicit_env
        for key in ("DANEEL_LANG", "DANEEL_REPLY", "DANEEL_THEME")
    ):
        remember = {
            "ui_language": settings.ui_language,
            "reply_language": settings.reply_language,
            "theme": settings.theme,
        }
    if any(
        key in explicit_env
        for key in ("DANEEL_MODEL", "DANEEL_THINK", "DANEEL_ROUTER")
    ):
        remember.update(settings.model_mode.to_dict())
    if "DANEEL_MODE" in explicit_env:
        remember["mode"] = settings.mode
    if "DANEEL_WORKFLOW_AUTO" in explicit_env:
        remember["workflow_auto"] = settings.workflow_auto
    if "DANEEL_PROFILE" in explicit_env:
        remember["profile"] = settings.profile
    if args.lang:
        settings = settings.with_overrides(ui_language=resolve_ui_language(args.lang))
        remember["ui_language"] = settings.ui_language
    if args.reply:
        settings = settings.with_overrides(
            reply_language=resolve_reply_language(args.reply)
        )
        remember["reply_language"] = settings.reply_language
    if args.theme:
        settings = settings.with_overrides(theme=args.theme)
        remember["theme"] = settings.theme
    if args.model:
        settings = settings.with_overrides(model=args.model)
    if args.think:
        settings = settings.with_overrides(think=args.think == "on")
    if args.router:
        settings = settings.with_overrides(auto_route=args.router == "auto")
    if args.brain:
        settings = settings.with_overrides(brain=resolve_brain(args.brain))
    if args.mode:
        settings = settings.with_overrides(mode=args.mode)
        remember["mode"] = settings.mode
    if args.workflow_auto:
        settings = settings.with_overrides(workflow_auto=True)
        remember["workflow_auto"] = True
    if args.profile:
        settings = settings.with_overrides(profile=resolve_profile(args.profile))
        remember["profile"] = settings.profile
    if any((args.model, args.think, args.router)):
        remember.update(settings.model_mode.to_dict())
    if remember:
        preferences.update(**remember)

    if args.daemon or args.daemon_once:
        from daneel.daemon import Daemon

        daemon = Daemon(settings.home_dir)
        asyncio.run(daemon.run_forever() if args.daemon else daemon.run_once())
        return

    if args.telegram:
        from daneel.telegram import TelegramGateway

        gateway = TelegramGateway(
            settings.telegram_token, set(settings.telegram_allowed_users)
        )
        asyncio.run(gateway.run_forever())
        return

    store = SessionStore(settings.session_db)
    memory = MemoryStore(settings.home_dir)
    tools = [
        *create_home_tools(store),
        *create_corp_tools(settings.workspace),
    ]
    if settings.enable_fs_tools:
        tools.extend(create_filesystem_tools(settings.workspace))
    if settings.enable_write_tools:
        tools.extend(create_write_tools(settings.workspace))
    plugin_manager: PluginManager | None = None
    if settings.brain == "opencode":
        from daneel.model_policy import ModelPolicy
        from daneel.opencode_brain import OpencodeBrain

        plugin_manager = PluginManager()
        plugin_manager.ensure_dir()
        bridge = build_domain_bridge(
            store,
            settings.workspace,
            enable_write_tools=settings.enable_write_tools,
            plugin_tools=plugin_manager.collect_tools(),
            memory=memory,
        )
        client: OllamaClient | OpencodeBrain = OpencodeBrain(
            model=settings.model,
            workspace=settings.workspace,
            ollama_base_url=settings.base_url,
            mode=settings.mode,
            profile=settings.profile,
            policy=ModelPolicy(
                local_model=settings.model,
                store=store,
                daily_limit=settings.web_daily_limit,
            ),
            confirm=cli_plan_notice(settings.ui_language),
            mcp_bridge=bridge,
        )
    else:
        client = OllamaClient.from_settings(settings)
    conversation = Conversation(
        client,
        tools=ToolRegistry(tools),
        auto_route=settings.model_mode.auto_route,
        manual_model=settings.model_mode.model,
        agent_router=DaneelRouter(),
    )

    if args.cli:
        if settings.brain == "legacy":
            install_confirmation(
                conversation, cli_confirmation(settings.ui_language)
            )
        try:
            closer = client.aclose if isinstance(client, OpencodeBrain) else None
            asyncio.run(run_cli(settings.ui_language, conversation, closer))
        finally:
            store.close()
    else:
        DaneelApp(
            conversation,
            ui_language=settings.ui_language,
            reply_language=settings.reply_language,
            theme_name=settings.theme,
            store=store,
            preferences=preferences,
            workspace=settings.workspace,
            model_mode=settings.model_mode,
            mode=settings.mode,
            workflow_auto=settings.workflow_auto,
            profile=settings.profile,
            plugin_manager=plugin_manager,
            memory=memory,
        ).run()


if __name__ == "__main__":
    main()

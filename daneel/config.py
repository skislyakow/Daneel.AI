"""Runtime configuration read from environment variables."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from platformdirs import user_config_dir, user_data_dir

from .i18n import (
    ReplyLanguage,
    UILanguage,
    resolve_reply_language,
    resolve_ui_language,
)
from .theme import DEFAULT_THEME, resolve_theme

DEFAULT_BASE_URL = "http://localhost:11434"
LIGHT_MODEL = "qwen2.5:1.5b"
HEAVY_MODEL = "qwen3.5:4b"
DEFAULT_MODEL = HEAVY_MODEL
DEFAULT_THINK = False
DEFAULT_AUTO_ROUTE = True
DEFAULT_NUM_CTX = 4096
DEFAULT_NUM_PREDICT = 512
DEFAULT_TEMPERATURE = 0.4
DEFAULT_KEEP_ALIVE = "30m"
DEFAULT_BRAIN = "opencode"
DEFAULT_WORKFLOW_AUTO = False
AgentMode = Literal["build", "plan"]
DEFAULT_MODE: AgentMode = "build"
DEFAULT_PROFILE = "general"
DEFAULT_WEB_DAILY_LIMIT = 50
DB_FILENAME = "sessions.sqlite3"
PREFERENCES_FILENAME = "settings.json"
MEMORY_FILENAME = "MEMORY.md"
GLOBAL_DB_FILENAME = "memory.sqlite3"
TASKS_FILENAME = "tasks.toml"

TRUE_VALUES = {"1", "true", "yes", "on"}


def default_db_path() -> Path:
    """Return the platform-specific location of the session database."""
    return Path(user_data_dir("daneel", appauthor="Daneel.AI")) / DB_FILENAME


def default_home_dir() -> Path:
    """Return ~/.daneel (or DANEEL_HOME) for global memory, profiles and plugins."""
    return Path(os.environ.get("DANEEL_HOME", "~/.daneel")).expanduser()


def default_user_config_dir() -> Path:
    """Return the platform-specific user config directory for Daneel."""
    return Path(user_config_dir("daneel", appauthor="Daneel.AI"))


def default_preferences_path() -> Path:
    """Return the platform-specific location of the preferences file."""
    return default_user_config_dir() / PREFERENCES_FILENAME


def project_env_path() -> Path:
    """Return the .env file next to the project's pyproject.toml."""
    return Path(__file__).resolve().parent.parent / ".env"


def load_env_file(path: Path | None = None) -> None:
    """Load KEY=VALUE pairs into os.environ without overriding real variables."""
    target = path or project_env_path()
    if not target.exists():
        return
    for line in target.read_text(encoding="utf-8").splitlines():
        entry = line.strip()
        if not entry or entry.startswith("#") or "=" not in entry:
            continue
        key, _, value = entry.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _as_bool(value: object, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in TRUE_VALUES
    return default


def resolve_auto_route(value: str | None) -> bool:
    """Resolve router mode: auto enables routing, manual disables it."""
    if value is None:
        return DEFAULT_AUTO_ROUTE
    mode = value.strip().lower()
    if mode in {"auto", "авто", "on", "1", "true", "yes", "вкл"}:
        return True
    if mode in {"manual", "вручную", "off", "0", "false", "no", "выкл"}:
        return False
    return DEFAULT_AUTO_ROUTE


def resolve_brain(value: str | None) -> str:
    """Resolve the agent runtime: legacy core or OpenCode."""
    if value is None:
        return DEFAULT_BRAIN
    mode = value.strip().lower()
    return mode if mode in {"legacy", "opencode"} else DEFAULT_BRAIN


def resolve_mode(value: str | None) -> AgentMode:
    """Resolve the agent mode: unrestricted Build or read-only Plan."""
    if value is None:
        return DEFAULT_MODE
    mode = value.strip().lower()
    if mode in {"plan", "план"}:
        return "plan"
    if mode in {"build", "action", "действие"}:
        return "build"
    return DEFAULT_MODE


@dataclass(slots=True)
class ModelMode:
    """Model choice, reasoning, and routing that change together."""

    model: str = field(default_factory=lambda: DEFAULT_MODEL)
    think: bool = field(default_factory=lambda: DEFAULT_THINK)
    auto_route: bool = field(default_factory=lambda: DEFAULT_AUTO_ROUTE)

    @classmethod
    def from_dict(cls, data: object) -> ModelMode:
        """Build a model mode from stored JSON, ignoring unknown values."""
        if not isinstance(data, dict):
            return cls()
        model = data.get("model")
        return cls(
            model=(
                model.strip()
                if isinstance(model, str) and model.strip()
                else DEFAULT_MODEL
            ),
            think=_as_bool(data.get("think"), DEFAULT_THINK),
            auto_route=_as_bool(data.get("auto_route"), DEFAULT_AUTO_ROUTE),
        )

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-serializable representation."""
        return {
            "model": self.model,
            "think": self.think,
            "auto_route": self.auto_route,
        }

    def with_environment(self, environ: Mapping[str, str]) -> ModelMode:
        """Apply explicitly set model variables over stored values."""
        model = environ.get("DANEEL_MODEL")
        return ModelMode(
            model=model.strip() if model and model.strip() else self.model,
            think=(
                _as_bool(environ.get("DANEEL_THINK"), DEFAULT_THINK)
                if "DANEEL_THINK" in environ
                else self.think
            ),
            auto_route=(
                resolve_auto_route(environ.get("DANEEL_ROUTER"))
                if "DANEEL_ROUTER" in environ
                else self.auto_route
            ),
        )

    def with_overrides(
        self,
        model: str | None = None,
        think: bool | None = None,
        auto_route: bool | None = None,
    ) -> ModelMode:
        """Apply CLI or interface values over stored values."""
        return ModelMode(
            model=model.strip() if model and model.strip() else self.model,
            think=self.think if think is None else think,
            auto_route=self.auto_route if auto_route is None else auto_route,
        )


@dataclass(slots=True)
class Preferences:
    """User preferences changed from the interface and kept between runs."""

    ui_language: UILanguage = "en"
    reply_language: ReplyLanguage = "auto"
    theme: str = DEFAULT_THEME
    model_mode: ModelMode = field(default_factory=ModelMode)
    mode: AgentMode = DEFAULT_MODE
    workflow_auto: bool = DEFAULT_WORKFLOW_AUTO
    profile: str = DEFAULT_PROFILE

    @property
    def model(self) -> str:
        """Selected Ollama model."""
        return self.model_mode.model

    @property
    def think(self) -> bool:
        """Reasoning mode."""
        return self.model_mode.think

    @property
    def auto_route(self) -> bool:
        """Automatic model routing mode."""
        return self.model_mode.auto_route

    @classmethod
    def from_dict(cls, data: object) -> Preferences:
        """Build preferences from stored JSON, ignoring unknown values."""
        if not isinstance(data, dict):
            return cls()
        ui = data.get("ui_language")
        reply = data.get("reply_language")
        theme = data.get("theme")
        return cls(
            ui_language=resolve_ui_language(ui if isinstance(ui, str) else None),
            reply_language=resolve_reply_language(
                reply if isinstance(reply, str) else None
            ),
            theme=resolve_theme(theme if isinstance(theme, str) else None),
            model_mode=ModelMode.from_dict(data),
            mode=resolve_mode(data.get("mode") if isinstance(data.get("mode"), str) else None),
            workflow_auto=_as_bool(data.get("workflow_auto"), DEFAULT_WORKFLOW_AUTO),
            profile=(
                str(data.get("profile")).strip()
                if isinstance(data.get("profile"), str) and str(data.get("profile")).strip()
                else DEFAULT_PROFILE
            ),
        )

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-serializable representation."""
        return {
            "ui_language": self.ui_language,
            "reply_language": self.reply_language,
            "theme": self.theme,
            **self.model_mode.to_dict(),
            "mode": self.mode,
            "workflow_auto": self.workflow_auto,
            "profile": self.profile,
        }

    def with_environment(self, environ: Mapping[str, str]) -> Preferences:
        """Apply explicitly set environment variables over stored values."""
        return Preferences(
            ui_language=(
                resolve_ui_language(environ.get("DANEEL_LANG"))
                if "DANEEL_LANG" in environ
                else self.ui_language
            ),
            reply_language=(
                resolve_reply_language(environ.get("DANEEL_REPLY"))
                if "DANEEL_REPLY" in environ
                else self.reply_language
            ),
            theme=(
                resolve_theme(environ.get("DANEEL_THEME"))
                if "DANEEL_THEME" in environ
                else self.theme
            ),
            model_mode=self.model_mode.with_environment(environ),
            mode=(
                resolve_mode(environ.get("DANEEL_MODE"))
                if "DANEEL_MODE" in environ
                else self.mode
            ),
            workflow_auto=(
                _as_bool(environ.get("DANEEL_WORKFLOW_AUTO"), DEFAULT_WORKFLOW_AUTO)
                if "DANEEL_WORKFLOW_AUTO" in environ
                else self.workflow_auto
            ),
            profile=(
                environ.get("DANEEL_PROFILE", "").strip() or self.profile
                if "DANEEL_PROFILE" in environ
                else self.profile
            ),
        )

    def with_overrides(
        self,
        ui_language: UILanguage | None = None,
        reply_language: ReplyLanguage | None = None,
        theme: str | None = None,
        model: str | None = None,
        think: bool | None = None,
        auto_route: bool | None = None,
        mode: str | None = None,
        workflow_auto: bool | None = None,
        profile: str | None = None,
    ) -> Preferences:
        """Apply CLI or interface values over stored values."""
        return Preferences(
            ui_language=ui_language or self.ui_language,
            reply_language=reply_language or self.reply_language,
            theme=resolve_theme(theme, self.theme) if theme else self.theme,
            model_mode=self.model_mode.with_overrides(model, think, auto_route),
            mode=resolve_mode(mode) if mode is not None else self.mode,
            workflow_auto=(
                self.workflow_auto if workflow_auto is None else workflow_auto
            ),
            profile=profile.strip() if profile and profile.strip() else self.profile,
        )


def environ_without_dotenv_overrides(
    environ: Mapping[str, str], explicit_keys: set[str], has_saved_model: bool
) -> dict[str, str]:
    """Let a saved /model choice outrank defaults from a local .env file."""
    if not has_saved_model:
        return dict(environ)
    keys = {
        "DANEEL_MODEL",
        "DANEEL_THINK",
        "DANEEL_ROUTER",
        "DANEEL_MODE",
        "DANEEL_WORKFLOW_AUTO",
        "DANEEL_PROFILE",
    }
    return {
        key: value
        for key, value in environ.items()
        if key not in keys or key in explicit_keys
    }


@dataclass(slots=True)
class PreferencesStore:
    """Load and atomically persist user preferences."""

    path: Path
    preferences: Preferences = field(default_factory=Preferences)
    has_saved_model: bool = False

    @classmethod
    def load(cls, path: Path | None = None) -> PreferencesStore:
        """Read preferences from disk, falling back to defaults if unreadable."""
        target = path or default_preferences_path()
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls(target)
        return cls(
            target,
            Preferences.from_dict(data),
            has_saved_model=isinstance(data, dict) and "model" in data,
        )

    def update(self, **changes: Any) -> None:
        """Merge changes and write them to disk."""
        self.preferences = self.preferences.with_overrides(**changes)
        self.save()

    def save(self) -> None:
        """Write preferences through a temporary file to avoid partial writes."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(f"{self.path.name}.tmp")
        temporary.write_text(
            json.dumps(self.preferences.to_dict(), indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(self.path)


@dataclass(slots=True)
class Settings:
    """Effective settings for a Daneel.AI session."""

    base_url: str = DEFAULT_BASE_URL
    workspace: Path = field(default_factory=Path.cwd)
    ui_language: UILanguage = "en"
    reply_language: ReplyLanguage = "auto"
    theme: str = DEFAULT_THEME
    session_db: Path = field(default_factory=default_db_path)
    enable_fs_tools: bool = False
    enable_write_tools: bool = False
    model_mode: ModelMode = field(default_factory=ModelMode)
    num_ctx: int = DEFAULT_NUM_CTX
    num_predict: int = DEFAULT_NUM_PREDICT
    temperature: float = DEFAULT_TEMPERATURE
    keep_alive: str = DEFAULT_KEEP_ALIVE
    brain: str = DEFAULT_BRAIN
    mode: AgentMode = DEFAULT_MODE
    workflow_auto: bool = DEFAULT_WORKFLOW_AUTO
    profile: str = DEFAULT_PROFILE
    web_daily_limit: int = DEFAULT_WEB_DAILY_LIMIT
    home_dir: Path = field(default_factory=default_home_dir)
    telegram_token: str = ""
    telegram_allowed_users: frozenset[int] = frozenset()

    @property
    def model(self) -> str:
        """Selected Ollama model."""
        return self.model_mode.model

    @property
    def think(self) -> bool:
        """Reasoning mode."""
        return self.model_mode.think

    @property
    def auto_route(self) -> bool:
        """Automatic model routing mode."""
        return self.model_mode.auto_route

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
        preferences: Preferences | None = None,
    ) -> Settings:
        """Build settings from environment and optional saved preferences."""
        env = environ if environ is not None else os.environ
        prefs = (preferences or Preferences()).with_environment(env)
        return cls(
            base_url=env.get("OLLAMA_BASE_URL", DEFAULT_BASE_URL).rstrip("/"),
            workspace=Path(env.get("DANEEL_WORKSPACE", str(Path.cwd()))).expanduser(),
            ui_language=prefs.ui_language,
            reply_language=prefs.reply_language,
            theme=prefs.theme,
            session_db=Path(
                env.get("DANEEL_SESSION_DB", str(default_db_path()))
            ).expanduser(),
            enable_fs_tools=_as_bool(env.get("DANEEL_ENABLE_FS_TOOLS"), False),
            enable_write_tools=_as_bool(env.get("DANEEL_ENABLE_WRITE_TOOLS"), False),
            model_mode=prefs.model_mode,
            num_ctx=int(env.get("DANEEL_NUM_CTX", str(DEFAULT_NUM_CTX))),
            num_predict=int(env.get("DANEEL_NUM_PREDICT", str(DEFAULT_NUM_PREDICT))),
            temperature=float(env.get("DANEEL_TEMPERATURE", str(DEFAULT_TEMPERATURE))),
            keep_alive=env.get("DANEEL_KEEP_ALIVE", DEFAULT_KEEP_ALIVE),
            brain=resolve_brain(env.get("DANEEL_BRAIN")),
            mode=prefs.mode,
            workflow_auto=prefs.workflow_auto,
            profile=prefs.profile,
            web_daily_limit=int(
                env.get("DANEEL_WEB_DAILY_LIMIT", str(DEFAULT_WEB_DAILY_LIMIT))
            ),
            home_dir=Path(env.get("DANEEL_HOME", str(default_home_dir()))).expanduser(),
            telegram_token=env.get("DANEEL_TELEGRAM_TOKEN", "").strip(),
            telegram_allowed_users=frozenset(
                int(part.strip())
                for part in env.get("DANEEL_TELEGRAM_ALLOWED_USERS", "").split(",")
                if part.strip().isdigit()
            ),
        )

    def with_overrides(
        self,
        ui_language: UILanguage | None = None,
        reply_language: ReplyLanguage | None = None,
        theme: str | None = None,
        model: str | None = None,
        think: bool | None = None,
        auto_route: bool | None = None,
        brain: str | None = None,
        mode: str | None = None,
        workflow_auto: bool | None = None,
        profile: str | None = None,
    ) -> Settings:
        """Return a copy with CLI values overriding the environment."""
        return Settings(
            base_url=self.base_url,
            workspace=self.workspace,
            ui_language=ui_language or self.ui_language,
            reply_language=reply_language or self.reply_language,
            theme=resolve_theme(theme, self.theme) if theme else self.theme,
            session_db=self.session_db,
            enable_fs_tools=self.enable_fs_tools,
            enable_write_tools=self.enable_write_tools,
            model_mode=self.model_mode.with_overrides(model, think, auto_route),
            num_ctx=self.num_ctx,
            num_predict=self.num_predict,
            temperature=self.temperature,
            keep_alive=self.keep_alive,
            brain=resolve_brain(brain) if brain is not None else self.brain,
            mode=resolve_mode(mode) if mode is not None else self.mode,
            workflow_auto=(
                self.workflow_auto if workflow_auto is None else workflow_auto
            ),
            profile=profile.strip() if profile and profile.strip() else self.profile,
            web_daily_limit=self.web_daily_limit,
            home_dir=self.home_dir,
            telegram_token=self.telegram_token,
            telegram_allowed_users=self.telegram_allowed_users,
        )

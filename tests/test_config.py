import json
import os
from pathlib import Path

from daneel.config import (
    ModelMode,
    Preferences,
    PreferencesStore,
    Settings,
    environ_without_dotenv_overrides,
    load_env_file,
    resolve_mode,
)


def test_env_file_loads_without_overriding(monkeypatch, tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text(
        "# comment\nDANEEL_MODEL=qwen3.5:4b\nDANEEL_ENABLE_FS_TOOLS=1\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("DANEEL_MODEL", raising=False)
    monkeypatch.delenv("DANEEL_ENABLE_FS_TOOLS", raising=False)
    monkeypatch.setenv("DANEEL_MODEL", "real-env-model")

    load_env_file(path)

    assert os.environ["DANEEL_MODEL"] == "real-env-model"
    assert os.environ["DANEEL_ENABLE_FS_TOOLS"] == "1"


def test_defaults(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)

    settings = Settings.from_env({})

    assert settings.base_url == "http://localhost:11434"
    assert settings.model == "qwen3.5:4b"
    assert settings.workspace == tmp_path
    assert settings.ui_language == "en"
    assert settings.reply_language == "auto"
    assert settings.theme == "daneel"
    assert settings.enable_fs_tools is False
    assert settings.think is False
    assert settings.auto_route is True
    assert settings.num_ctx == 4096
    assert settings.num_predict == 512
    assert settings.temperature == 0.4
    assert settings.keep_alive == "30m"


def test_environment_overrides() -> None:
    settings = Settings.from_env(
        {
            "OLLAMA_BASE_URL": "http://example:11434/",
            "DANEEL_MODEL": "llama3.2:3b",
            "DANEEL_WORKSPACE": "C:/work",
            "DANEEL_LANG": "ru",
            "DANEEL_REPLY": "ru",
            "DANEEL_THEME": "dracula",
            "DANEEL_ENABLE_FS_TOOLS": "1",
            "DANEEL_THINK": "on",
            "DANEEL_ROUTER": "manual",
            "DANEEL_NUM_CTX": "8192",
        }
    )

    assert settings.base_url == "http://example:11434"
    assert settings.model == "llama3.2:3b"
    assert settings.workspace == Path("C:/work")
    assert settings.ui_language == "ru"
    assert settings.reply_language == "ru"
    assert settings.theme == "dracula"
    assert settings.enable_fs_tools is True
    assert settings.think is True
    assert settings.auto_route is False
    assert settings.num_ctx == 8192


def test_model_mode_round_trip_and_environment() -> None:
    mode = ModelMode.from_dict(
        {"model": "llama3.2:3b", "think": True, "auto_route": False}
    )

    assert mode.model == "llama3.2:3b"
    assert mode.think is True
    assert mode.auto_route is False
    assert mode.to_dict() == {
        "model": "llama3.2:3b",
        "think": True,
        "auto_route": False,
    }
    assert mode.with_environment({"DANEEL_MODEL": "qwen3.5:4b"}).model == (
        "qwen3.5:4b"
    )
    assert mode.with_overrides(think=False).think is False


def test_router_mode_environment() -> None:
    assert Settings.from_env({"DANEEL_ROUTER": "auto"}).auto_route is True
    assert Settings.from_env({"DANEEL_ROUTER": "manual"}).auto_route is False
    assert Settings.from_env({"DANEEL_ROUTER": "nonsense"}).auto_route is True
    assert Settings.from_env({"DANEEL_ROUTER": "авто"}).auto_route is True
    assert Settings.from_env({"DANEEL_ROUTER": "вручную"}).auto_route is False


def test_filesystem_tools_are_opt_in() -> None:
    assert Settings.from_env({"DANEEL_ENABLE_FS_TOOLS": "false"}).enable_fs_tools is False
    assert Settings.from_env({"DANEEL_ENABLE_FS_TOOLS": "yes"}).enable_fs_tools is True
    assert Settings.from_env({"DANEEL_ENABLE_FS_TOOLS": "on"}).enable_fs_tools is True


def test_write_tools_are_opt_in() -> None:
    assert Settings.from_env({}).enable_write_tools is False
    assert (
        Settings.from_env({"DANEEL_ENABLE_WRITE_TOOLS": "1"}).enable_write_tools is True
    )


def test_cli_values_override_environment() -> None:
    settings = Settings.from_env(
        {"DANEEL_LANG": "ru", "DANEEL_REPLY": "ru", "DANEEL_THEME": "dracula"}
    )

    overridden = settings.with_overrides(
        ui_language="en", reply_language="auto", theme="nord"
    )

    assert overridden.ui_language == "en"
    assert overridden.reply_language == "auto"
    assert overridden.theme == "nord"
    assert settings.ui_language == "ru"
    assert settings.theme == "dracula"


def test_preferences_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    store = PreferencesStore(path)

    store.update(
        ui_language="ru",
        reply_language="ru",
        theme="dracula",
        model="qwen2.5:1.5b",
        think=True,
        auto_route=False,
    )

    assert json.loads(path.read_text(encoding="utf-8")) == {
        "ui_language": "ru",
        "reply_language": "ru",
        "theme": "dracula",
        "model": "qwen2.5:1.5b",
        "think": True,
        "auto_route": False,
        "mode": "build",
        "workflow_auto": False,
        "profile": "general",
    }
    assert PreferencesStore.load(path).preferences == Preferences(
        ui_language="ru",
        reply_language="ru",
        theme="dracula",
        model_mode=ModelMode(
            model="qwen2.5:1.5b", think=True, auto_route=False
        ),
    )


def test_preferences_ignore_invalid_file(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{broken", encoding="utf-8")

    assert PreferencesStore.load(path).preferences == Preferences()


def test_environment_overrides_saved_preferences() -> None:
    saved = Preferences(ui_language="ru", reply_language="ru", theme="dracula")

    settings = Settings.from_env({"DANEEL_LANG": "en"}, preferences=saved)

    assert settings.ui_language == "en"
    assert settings.reply_language == "ru"
    assert settings.theme == "dracula"
    assert saved == Preferences(ui_language="ru", reply_language="ru", theme="dracula")

def test_brain_and_web_daily_limit_from_env() -> None:
    settings = Settings.from_env(
        {"DANEEL_BRAIN": "opencode", "DANEEL_WEB_DAILY_LIMIT": "25"}
    )

    assert settings.brain == "opencode"
    assert settings.web_daily_limit == 25
    assert Settings.from_env({"DANEEL_BRAIN": "unknown"}).brain == "opencode"

def test_dotenv_does_not_override_saved_model() -> None:
    environ = {"DANEEL_MODEL": "qwen3.5:4b", "DANEEL_LANG": "ru"}
    settings = Settings.from_env(
        environ_without_dotenv_overrides(
            environ, explicit_keys=set(), has_saved_model=True
        ),
        preferences=Preferences(model_mode=ModelMode(model="opencode/hy4-flash-free")),
    )

    assert settings.model == "opencode/hy4-flash-free"
    assert settings.ui_language == "ru"

    explicit = {"DANEEL_MODEL": "groq/llama-3.3-70b-versatile"}
    assert environ_without_dotenv_overrides(
        {**environ, **explicit}, explicit_keys={"DANEEL_MODEL"}, has_saved_model=True
    )["DANEEL_MODEL"] == "groq/llama-3.3-70b-versatile"


def test_agent_mode_resolves_and_persists(tmp_path: Path) -> None:
    assert resolve_mode(None) == "build"
    assert resolve_mode("plan") == "plan"
    assert resolve_mode("План") == "plan"
    assert resolve_mode("action") == "build"
    assert resolve_mode("Действие") == "build"
    assert resolve_mode("unknown") == "build"

    path = tmp_path / "settings.json"
    store = PreferencesStore(path)
    store.update(mode="plan")
    assert PreferencesStore.load(path).preferences.mode == "plan"
    assert Settings.from_env({}, preferences=store.preferences).mode == "plan"
    assert (
        Settings.from_env({"DANEEL_MODE": "build"}, preferences=store.preferences).mode
        == "build"
    )


def test_workflow_auto_preference_and_env(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    store = PreferencesStore(path)
    store.update(workflow_auto=True)
    assert PreferencesStore.load(path).preferences.workflow_auto is True
    assert Settings.from_env({}, preferences=store.preferences).workflow_auto is True
    assert (
        Settings.from_env({"DANEEL_WORKFLOW_AUTO": "0"}, preferences=store.preferences)
        .workflow_auto
        is False
    )

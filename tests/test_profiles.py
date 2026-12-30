from pathlib import Path

from daneel.profiles import (
    DEFAULT_PROFILE,
    available_profiles,
    load_profiles,
    profile_config,
    resolve_profile,
)


def test_embedded_profiles_are_zero_footprint(tmp_path: Path) -> None:
    before = set(tmp_path.iterdir())
    profiles = load_profiles(tmp_path / "no-such-user-dir")

    assert {"general", "home", "corp", "python-backend"} <= set(profiles)
    assert profiles["home"].mode == "primary"
    assert any(
        rule["action"] == "edit" and rule["effect"] == "deny"
        for rule in profiles["home"].permissions
    )
    assert "R. Daneel Olivaw" in profiles["general"].system
    assert "uv run pytest" in profiles["python-backend"].system
    assert set(tmp_path.iterdir()) == before
    assert not (tmp_path / ".opencode").exists()


def test_user_overrides_and_new_profile_without_workspace_writes(
    tmp_path: Path,
) -> None:
    user_dir = tmp_path / "user-profiles"
    user_dir.mkdir()
    (user_dir / "general.md").write_text(
        "---\ndescription: Custom general\nmode: primary\n---\n\nCustom persona.\n",
        encoding="utf-8",
    )
    (user_dir / "research.toml").write_text(
        'description = "Research assistant"\nmode = "primary"\n'
        'system = "Only read files."\n',
        encoding="utf-8",
    )

    config = profile_config("research", user_dir=user_dir)

    assert config["default_agent"] == "research"
    assert config["agents"]["general"]["system"] == "Custom persona."
    assert config["agents"]["general"]["description"] == "Custom general"
    assert config["agents"]["research"]["system"] == "Only read files."
    assert "corp" in config["agents"]
    assert not (tmp_path / ".opencode").exists()
    assert "research" in available_profiles(user_dir)


def test_resolve_profile_falls_back_to_default() -> None:
    assert resolve_profile(None) == DEFAULT_PROFILE
    assert resolve_profile("python-backend") == "python-backend"
    assert resolve_profile("does-not-exist") == DEFAULT_PROFILE

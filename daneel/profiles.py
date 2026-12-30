"""Zero-footprint agent profiles loaded from package resources and ~/.daneel/profiles."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

from .config import default_user_config_dir

DEFAULT_PROFILE = "general"
PROFILE_SUFFIXES = frozenset({".md", ".yaml", ".yml", ".toml"})


@dataclass(slots=True)
class Profile:
    """A named OpenCode agent profile injected via config, never written to workspace."""

    name: str
    description: str
    mode: str = "primary"
    system: str = ""
    permissions: list[dict[str, str]] = field(default_factory=list)
    model: str | None = None

    def as_config(self) -> dict[str, Any]:
        """Return the OpenCode v2 `agents.<name>` config fragment."""
        data: dict[str, Any] = {
            "description": self.description,
            "mode": self.mode,
        }
        if self.system:
            data["system"] = self.system
        if self.permissions:
            data["permissions"] = self.permissions
        if self.model:
            data["model"] = self.model
        return data


def user_profiles_dir() -> Path:
    """Return the directory for user-defined profile overrides."""
    override = os.environ.get("DANEEL_PROFILES_DIR")
    return Path(override).expanduser() if override else default_user_config_dir() / "profiles"


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Parse minimal YAML frontmatter plus a markdown body."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text.strip()
    try:
        end = lines.index("---", 1)
    except ValueError:
        return {}, text.strip()
    meta: dict[str, Any] = {}
    permissions: list[dict[str, str]] = []
    current_list = False
    for line in lines[1:end]:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("- ") and current_list:
            try:
                permissions.append(json.loads(stripped[2:].strip()))
            except json.JSONDecodeError:
                continue
            continue
        current_list = False
        if ":" not in stripped:
            continue
        key, _, value = stripped.partition(":")
        key = key.strip()
        value = value.strip()
        if key == "permissions" and not value:
            current_list = True
            permissions = []
            meta[key] = permissions
        elif value:
            meta[key] = value.strip('"').strip("'")
    body = "\n".join(lines[end + 1 :]).strip()
    return meta, body


def _parse_toml(text: str) -> dict[str, Any]:
    try:
        import tomllib
    except ModuleNotFoundError as exc:  # pragma: no cover - Python 3.10 fallback
        raise RuntimeError("TOML profiles require Python 3.11+") from exc
    data = tomllib.loads(text)
    return data.get("profile", data)


def _profile_from_file(path: Path, name: str) -> Profile:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".toml":
        meta = _parse_toml(text)
        body = str(meta.get("system", ""))
    else:
        meta, body = _parse_frontmatter(text)
    permissions = meta.get("permissions") or []
    return Profile(
        name=str(meta.get("name") or name),
        description=str(meta.get("description") or name),
        mode=str(meta.get("mode") or "primary"),
        system=body or str(meta.get("system") or ""),
        permissions=list(permissions),
        model=meta.get("model"),
    )


def _embedded_profiles() -> dict[str, Profile]:
    result: dict[str, Profile] = {}
    package_files = resources.files("daneel.profiles_data")
    for item in package_files.iterdir():
        filename = item.name
        if not filename.endswith(".md"):
            continue
        name = Path(filename).stem
        with item.open("r", encoding="utf-8") as handle:
            meta, body = _parse_frontmatter(handle.read())
        result[name] = Profile(
            name=name,
            description=str(meta.get("description") or name),
            mode=str(meta.get("mode") or "primary"),
            system=body,
            permissions=list(meta.get("permissions") or []),
            model=meta.get("model"),
        )
    return result


def load_profiles(user_dir: Path | None = None) -> dict[str, Profile]:
    """Load embedded profiles and merge optional user overrides; never writes to cwd."""
    profiles = _embedded_profiles()
    directory = user_dir if user_dir is not None else user_profiles_dir()
    if not directory.is_dir():
        return profiles
    for path in sorted(directory.iterdir()):
        if not path.is_file() or path.suffix.lower() not in PROFILE_SUFFIXES:
            continue
        override = _profile_from_file(path, path.stem)
        base = profiles.get(override.name)
        if base is None:
            profiles[override.name] = override
        else:
            merged = Profile(
                name=base.name,
                description=override.description or base.description,
                mode=override.mode or base.mode,
                system=override.system or base.system,
                permissions=override.permissions or base.permissions,
                model=override.model or base.model,
            )
            profiles[base.name] = merged
    return profiles


def available_profiles(user_dir: Path | None = None) -> list[str]:
    """Return sorted names of all loaded profiles."""
    return sorted(load_profiles(user_dir))


def resolve_profile(value: str | None) -> str:
    """Validate a profile name against the loaded catalog, falling back to default."""
    if not value:
        return DEFAULT_PROFILE
    name = value.strip().lower()
    return name if name in load_profiles() else DEFAULT_PROFILE


def profile_config(
    active_profile: str = DEFAULT_PROFILE, user_dir: Path | None = None
) -> dict[str, Any]:
    """Build the OpenCode v2 `default_agent` + `agents` config section."""
    profiles = load_profiles(user_dir)
    name = active_profile if active_profile in profiles else DEFAULT_PROFILE
    return {
        "default_agent": name,
        "agents": {
            profile.name: profile.as_config() for profile in profiles.values()
        },
    }

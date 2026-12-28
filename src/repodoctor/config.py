import tomllib
from dataclasses import dataclass
from os import PathLike
from pathlib import Path

from repodoctor.checks import CHECK_IDS

SETTINGS_FILE = ".repodoctor.toml"
_SETTING_KEYS = ("skip", "exclude", "min-score")


class ConfigError(ValueError):
    """Raised when repository configuration is invalid."""


@dataclass(frozen=True, slots=True)
class Settings:
    """Options a repository can keep next to its code instead of on every command."""

    skip: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    min_score: int | None = None


def _string_list(source: str, key: str, value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise ConfigError(f"{source}: '{key}' must be a list of non-empty strings.")
    return tuple(value)


def _parse_settings(source: str, table: dict[str, object]) -> Settings:
    unknown = sorted(set(table).difference(_SETTING_KEYS))
    if unknown:
        raise ConfigError(
            f"{source}: unknown setting(s): {', '.join(unknown)}. "
            f"Valid settings: {', '.join(_SETTING_KEYS)}."
        )
    skip = _string_list(source, "skip", table["skip"]) if "skip" in table else ()
    bad_ids = sorted(set(skip).difference(CHECK_IDS))
    if bad_ids:
        raise ConfigError(
            f"{source}: unknown check id(s) in 'skip': {', '.join(bad_ids)}. "
            f"Valid ids: {', '.join(CHECK_IDS)}."
        )
    exclude = (
        _string_list(source, "exclude", table["exclude"]) if "exclude" in table else ()
    )
    min_score: int | None = None
    if "min-score" in table:
        value = table["min-score"]
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigError(
                f"{source}: 'min-score' must be an integer from 0 to 100."
            )
        if not 0 <= value <= 100:
            raise ConfigError(f"{source}: 'min-score' must be between 0 and 100.")
        min_score = value
    return Settings(skip=skip, exclude=exclude, min_score=min_score)


def _read_toml(path: Path) -> dict[str, object]:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise ConfigError(
            f"{path.name}: cannot read ({error.strerror or error})."
        ) from error
    except UnicodeDecodeError as error:
        raise ConfigError(f"{path.name}: not valid UTF-8 text.") from error
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path.name}: invalid TOML ({error}).") from error


def load_settings(target: Path) -> Settings:
    """Read ``.repodoctor.toml``, else ``[tool.repodoctor]`` in ``pyproject.toml``.

    A repository without either gets the defaults; a present but invalid
    file raises ``ConfigError`` naming the file.
    """
    dedicated = target / SETTINGS_FILE
    if dedicated.is_file():
        return _parse_settings(SETTINGS_FILE, _read_toml(dedicated))
    pyproject = target / "pyproject.toml"
    if pyproject.is_file():
        tool = _read_toml(pyproject).get("tool")
        table = tool.get("repodoctor") if isinstance(tool, dict) else None
        if table is None:
            return Settings()
        if not isinstance(table, dict):
            raise ConfigError("pyproject.toml: [tool.repodoctor] must be a table.")
        return _parse_settings("pyproject.toml [tool.repodoctor]", table)
    return Settings()


@dataclass(frozen=True, slots=True)
class RepoDoctorConfig:
    target: Path

    @classmethod
    def from_target(cls, target: str | PathLike[str] | None) -> "RepoDoctorConfig":
        if isinstance(target, str) and not target.strip():
            raise ConfigError("Target path must not be empty.")
        if target is not None and not isinstance(target, (str, PathLike)):
            raise ConfigError("Target path must be a path-like value.")

        resolved_target = Path.cwd() if target is None else Path(target)
        resolved_target = resolved_target.expanduser().resolve()

        if not resolved_target.exists():
            raise ConfigError(f"Target path does not exist: {resolved_target}")
        if not resolved_target.is_dir():
            raise ConfigError(f"Target path is not a directory: {resolved_target}")

        return cls(target=resolved_target)

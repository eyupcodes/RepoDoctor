from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from repodoctor.config import ConfigError, RepoDoctorConfig, Settings, load_settings


def test_defaults_target_to_current_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    config = RepoDoctorConfig.from_target(None)

    assert config.target == tmp_path.resolve()


def test_resolves_relative_directory(monkeypatch, tmp_path):
    target = tmp_path / "nested repo"
    target.mkdir()
    monkeypatch.chdir(tmp_path)

    config = RepoDoctorConfig.from_target(Path("nested repo"))

    assert config.target == target.resolve()


def test_rejects_missing_target(tmp_path):
    target = tmp_path / "missing"

    with pytest.raises(ConfigError, match="does not exist"):
        RepoDoctorConfig.from_target(target)


def test_rejects_file_target(tmp_path):
    target = tmp_path / "README.md"
    target.write_text("test", encoding="utf-8")

    with pytest.raises(ConfigError, match="not a directory"):
        RepoDoctorConfig.from_target(target)


def test_rejects_empty_target():
    with pytest.raises(ConfigError, match="must not be empty"):
        RepoDoctorConfig.from_target("")


def test_config_is_immutable(tmp_path):
    config = RepoDoctorConfig.from_target(tmp_path)

    with pytest.raises(FrozenInstanceError):
        config.target = Path.cwd()  # type: ignore[misc]


@pytest.mark.parametrize("target", [42, b"repo", ["repo"]])
def test_rejects_target_that_is_not_path_like(target):
    with pytest.raises(ConfigError, match="path-like"):
        RepoDoctorConfig.from_target(target)  # type: ignore[arg-type]


def _write(tmp_path, name, text):
    (tmp_path / name).write_text(text, encoding="utf-8")


def test_settings_default_when_no_file_exists(tmp_path):
    assert load_settings(tmp_path) == Settings()


def test_settings_read_from_dedicated_file(tmp_path):
    _write(
        tmp_path,
        ".repodoctor.toml",
        'skip = ["ci"]\nexclude = ["tests/**", "docs/"]\nmin-score = 80\n',
    )

    assert load_settings(tmp_path) == Settings(
        skip=("ci",), exclude=("tests/**", "docs/"), min_score=80
    )


def test_settings_read_from_pyproject_tool_table(tmp_path):
    _write(
        tmp_path,
        "pyproject.toml",
        '[project]\nname = "x"\n\n[tool.repodoctor]\nskip = ["tests"]\nmin-score = 0\n',
    )

    assert load_settings(tmp_path) == Settings(skip=("tests",), min_score=0)


def test_pyproject_without_a_repodoctor_table_gives_defaults(tmp_path):
    _write(tmp_path, "pyproject.toml", "[tool.ruff]\nline-length = 88\n")
    assert load_settings(tmp_path) == Settings()
    _write(tmp_path, "pyproject.toml", 'name = "no tool table"\n')
    assert load_settings(tmp_path) == Settings()


def test_dedicated_file_wins_over_pyproject(tmp_path):
    _write(tmp_path, ".repodoctor.toml", 'skip = ["ci"]\n')
    _write(tmp_path, "pyproject.toml", '[tool.repodoctor]\nskip = ["tests"]\n')

    assert load_settings(tmp_path).skip == ("ci",)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("skip = [", "invalid TOML"),
        ('skpi = ["ci"]\n', "unknown setting\\(s\\): skpi"),
        ('skip = "ci"\n', "'skip' must be a list"),
        ('skip = ["nope"]\n', "unknown check id\\(s\\) in 'skip': nope"),
        ("exclude = [1]\n", "'exclude' must be a list"),
        ('exclude = [" "]\n', "'exclude' must be a list"),
        ('min-score = "90"\n', "'min-score' must be an integer"),
        ("min-score = true\n", "'min-score' must be an integer"),
        ("min-score = 101\n", "between 0 and 100"),
    ],
)
def test_invalid_settings_name_the_file(tmp_path, text, message):
    _write(tmp_path, ".repodoctor.toml", text)

    with pytest.raises(ConfigError, match=message) as error:
        load_settings(tmp_path)
    assert ".repodoctor.toml" in str(error.value)


def test_invalid_pyproject_table_and_encoding_are_reported(tmp_path):
    _write(tmp_path, "pyproject.toml", "[tool]\nrepodoctor = 3\n")
    with pytest.raises(ConfigError, match=r"\[tool.repodoctor\] must be a table"):
        load_settings(tmp_path)

    (tmp_path / "pyproject.toml").write_bytes(b"\xff\xfe")
    with pytest.raises(ConfigError, match="not valid UTF-8"):
        load_settings(tmp_path)


def test_directory_named_like_the_settings_file_is_ignored(tmp_path):
    (tmp_path / ".repodoctor.toml").mkdir()
    assert load_settings(tmp_path) == Settings()

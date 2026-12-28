import json

from typer.testing import CliRunner

from repodoctor.cli import app
from tests.helpers import make_healthy_repository

runner = CliRunner()


def test_help_describes_repository_check():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "repository" in result.stdout.lower()


def test_check_reports_healthy_repository(tmp_path):
    make_healthy_repository(tmp_path)

    result = runner.invoke(app, ["check", str(tmp_path)])

    assert result.exit_code == 0
    assert "Score: 100/100" in result.stdout
    assert "6 passed, 0 warnings, 0 failed" in result.stdout


def test_check_returns_one_for_findings(tmp_path):
    result = runner.invoke(app, ["check", str(tmp_path)])

    assert result.exit_code == 1
    assert "Score: 25/100" in result.stdout
    assert "5 failed" in result.stdout


def test_check_preserves_markup_like_characters_in_target(tmp_path):
    target = tmp_path / "[red]repository"
    target.mkdir()

    result = runner.invoke(app, ["check", str(target)])

    assert str(target.resolve()) in result.stdout


def test_check_rejects_missing_directory(tmp_path):
    result = runner.invoke(app, ["check", str(tmp_path / "missing")])
    assert result.exit_code == 2
    assert "does not exist" in result.stderr
    assert result.stdout == ""


def test_check_rejects_file(tmp_path):
    target = tmp_path / "file.txt"
    target.write_text("content", encoding="utf-8")

    result = runner.invoke(app, ["check", str(target)])

    assert result.exit_code == 2
    assert "not a directory" in result.stderr
    assert result.stdout == ""


def test_json_output_for_healthy_repository(tmp_path):
    make_healthy_repository(tmp_path)

    result = runner.invoke(app, ["check", str(tmp_path), "--json"])

    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["score"] == 100
    assert data["summary"] == {"passed": 6, "warnings": 0, "failed": 0}
    assert [check["id"] for check in data["checks"]][-1] == "secret-risk"
    assert "Score:" not in result.stdout


def test_json_output_warns_when_line_limit_hides_uninspected_content(
    monkeypatch, tmp_path
):
    make_healthy_repository(tmp_path)
    secret_value = "synthetic-nonproduction-value-123456"
    (tmp_path / "long.txt").write_text(
        f"safe\nsafe\nsafe\nAPI_KEY={secret_value}\n", encoding="utf-8"
    )
    monkeypatch.setattr("repodoctor.scanner.MAX_LINES", 3)

    result = runner.invoke(app, ["check", str(tmp_path), "--json"])

    assert result.exit_code == 1
    data = json.loads(result.stdout)
    assert data["score"] == 95
    assert data["summary"] == {"passed": 5, "warnings": 1, "failed": 0}
    secret = next(c for c in data["checks"] if c["id"] == "secret-risk")
    assert secret["status"] == "WARNING"
    assert secret["paths"] == ["long.txt (line scan limit reached)"]
    assert secret_value not in result.stdout


def test_line_limit_preserves_secret_findings_in_inspected_lines(monkeypatch, tmp_path):
    (tmp_path / "long.txt").write_text(
        "API_KEY=synthetic-nonproduction-value-123456\nsafe\nsafe\nsafe\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("repodoctor.scanner.MAX_LINES", 3)

    result = runner.invoke(app, ["check", str(tmp_path), "--json"])

    assert result.exit_code == 1
    data = json.loads(result.stdout)
    secret = next(c for c in data["checks"] if c["id"] == "secret-risk")
    assert secret["status"] == "FAIL"
    assert secret["paths"] == ["long.txt:1 (credential assignment)"]


def test_json_output_keeps_exit_code_and_hides_secret_values(tmp_path):
    (tmp_path / "config.txt").write_text("API_KEY=hunter2hunter2\n", encoding="utf-8")

    result = runner.invoke(app, ["check", str(tmp_path), "--json"])

    assert result.exit_code == 1
    data = json.loads(result.stdout)
    secret = next(c for c in data["checks"] if c["id"] == "secret-risk")
    assert secret["status"] == "FAIL"
    assert secret["paths"] == ["config.txt:1 (credential assignment)"]
    assert "hunter2" not in result.stdout


def test_json_flag_does_not_hide_config_errors(tmp_path):
    result = runner.invoke(app, ["check", str(tmp_path / "missing"), "--json"])

    assert result.exit_code == 2
    assert "does not exist" in result.stderr
    assert result.stdout == ""


def test_sarif_output_reports_secret_location_without_value(tmp_path):
    (tmp_path / "config.txt").write_text("API_KEY=hunter2hunter2\n", encoding="utf-8")

    result = runner.invoke(app, ["check", str(tmp_path), "--sarif"])

    assert result.exit_code == 1
    log = json.loads(result.stdout)
    assert log["version"] == "2.1.0"
    located = [r for r in log["runs"][0]["results"] if r["ruleId"] == "secret-risk"]
    region = located[0]["locations"][0]["physicalLocation"]["region"]
    assert region["startLine"] == 1
    assert "hunter2" not in result.stdout
    assert "Score:" not in result.stdout


def test_sarif_output_for_healthy_repository_has_no_results(tmp_path):
    make_healthy_repository(tmp_path)

    result = runner.invoke(app, ["check", str(tmp_path), "--sarif"])

    assert result.exit_code == 0
    assert json.loads(result.stdout)["runs"][0]["results"] == []


def test_sarif_and_json_are_mutually_exclusive(tmp_path):
    result = runner.invoke(app, ["check", str(tmp_path), "--json", "--sarif"])

    assert result.exit_code == 2
    assert "mutually exclusive" in result.stderr
    assert result.stdout == ""


def _repository_with_one_warning(tmp_path, monkeypatch):
    make_healthy_repository(tmp_path)
    (tmp_path / "long.txt").write_text("safe\n" * 4, encoding="utf-8")
    monkeypatch.setattr("repodoctor.scanner.MAX_LINES", 3)


def test_min_score_tolerates_warnings_at_or_above_threshold(monkeypatch, tmp_path):
    _repository_with_one_warning(tmp_path, monkeypatch)

    default = runner.invoke(app, ["check", str(tmp_path)])
    gated = runner.invoke(app, ["check", str(tmp_path), "--min-score", "95"])

    assert default.exit_code == 1
    assert gated.exit_code == 0
    assert "Score: 95/100" in gated.stdout


def test_min_score_fails_below_threshold(monkeypatch, tmp_path):
    _repository_with_one_warning(tmp_path, monkeypatch)

    result = runner.invoke(app, ["check", str(tmp_path), "--min-score", "96"])

    assert result.exit_code == 1


def test_min_score_never_hides_failed_checks(tmp_path):
    result = runner.invoke(app, ["check", str(tmp_path), "--min-score", "0"])

    assert result.exit_code == 1
    assert "5 failed" in result.stdout


def test_min_score_works_with_json_and_sarif(monkeypatch, tmp_path):
    _repository_with_one_warning(tmp_path, monkeypatch)

    for flag in ("--json", "--sarif"):
        result = runner.invoke(app, ["check", str(tmp_path), flag, "--min-score", "90"])
        assert result.exit_code == 0, flag
        json.loads(result.stdout)


def test_min_score_rejects_out_of_range_values(tmp_path):
    for value in ("-1", "101"):
        result = runner.invoke(app, ["check", str(tmp_path), "--min-score", value])
        assert result.exit_code == 2, value


def test_skip_omits_checks_from_report_and_score(tmp_path):
    result = runner.invoke(
        app, ["check", str(tmp_path), "--skip", "tests", "--skip", "ci", "--json"]
    )

    payload = json.loads(result.stdout)
    assert [check["id"] for check in payload["checks"]] == [
        "readme",
        "license",
        "gitignore",
        "secret-risk",
    ]
    assert payload["score"] == 55
    assert result.exit_code == 1


def test_skip_can_make_a_repository_pass(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / ".github" / "workflows" / "ci.yml").unlink()
    (tmp_path / ".github" / "workflows").rmdir()

    failing = runner.invoke(app, ["check", str(tmp_path)])
    skipping = runner.invoke(app, ["check", str(tmp_path), "--skip", "ci"])

    assert failing.exit_code == 1
    assert skipping.exit_code == 0
    assert "Score: 100/100" in skipping.stdout


def test_skip_rejects_an_unknown_check_id(tmp_path):
    result = runner.invoke(app, ["check", str(tmp_path), "--skip", "nope"])

    assert result.exit_code == 2
    assert "nope" in result.output
    assert "readme" in result.output


def test_exclude_leaves_fixture_secrets_out_of_the_scan(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / "tests" / "fixtures").mkdir()
    (tmp_path / "tests" / "fixtures" / "client.py").write_text(
        'Client(api_key="fixture-123")\n', encoding="utf-8"
    )

    failing = runner.invoke(app, ["check", str(tmp_path)])
    excluding = runner.invoke(
        app, ["check", str(tmp_path), "--exclude", "tests/fixtures/**"]
    )

    assert failing.exit_code == 1
    assert "tests/fixtures/client.py:1" in failing.stdout
    assert excluding.exit_code == 0
    assert "Score: 100/100" in excluding.stdout


def test_exclude_can_be_repeated_and_never_hides_other_files(tmp_path):
    make_healthy_repository(tmp_path)
    for name in ("a", "b", "c"):
        (tmp_path / f"{name}.py").write_text(f'api_key = "value-{name}-123"\n')

    result = runner.invoke(
        app,
        ["check", str(tmp_path), "--exclude", "a.py", "--exclude", "b.py", "--json"],
    )

    secret = json.loads(result.stdout)["checks"][-1]
    assert secret["paths"] == ["c.py:1 (credential assignment)"]
    assert result.exit_code == 1


def _secret_repository(root):
    make_healthy_repository(root)
    (root / "tests" / "fixture.py").write_text(
        'password = "hunter2hunter2"\n', encoding="utf-8"
    )


def test_settings_file_skips_checks_and_excludes_files(tmp_path):
    _secret_repository(tmp_path)
    assert runner.invoke(app, ["check", str(tmp_path)]).exit_code == 1

    (tmp_path / ".repodoctor.toml").write_text(
        'skip = ["ci"]\nexclude = ["tests/**"]\n', encoding="utf-8"
    )
    result = runner.invoke(app, ["check", str(tmp_path), "--json"])

    assert result.exit_code == 0
    checks = {check["id"] for check in json.loads(result.stdout)["checks"]}
    assert "ci" not in checks
    assert "secret-risk" in checks


def test_cli_options_add_to_the_settings_file(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / ".repodoctor.toml").write_text('skip = ["ci"]\n', encoding="utf-8")

    result = runner.invoke(app, ["check", str(tmp_path), "--skip", "tests", "--json"])

    checks = {check["id"] for check in json.loads(result.stdout)["checks"]}
    assert "ci" not in checks and "tests" not in checks
    assert "readme" in checks


def test_min_score_comes_from_settings_and_the_flag_overrides_it(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / ".gitignore").write_text("build/\n", encoding="utf-8")
    (tmp_path / ".env").write_text("MODE=dev\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        "[tool.repodoctor]\nmin-score = 100\n", encoding="utf-8"
    )

    assert runner.invoke(app, ["check", str(tmp_path)]).exit_code == 1
    assert (
        runner.invoke(app, ["check", str(tmp_path), "--min-score", "90"]).exit_code == 0
    )


def test_invalid_settings_file_exits_with_code_two(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / ".repodoctor.toml").write_text('skip = ["nope"]\n', encoding="utf-8")

    result = runner.invoke(app, ["check", str(tmp_path)])

    assert result.exit_code == 2
    assert ".repodoctor.toml" in result.output
    assert "unknown check id" in result.output

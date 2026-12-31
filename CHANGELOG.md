# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- The `gitignore` check fails for an empty or whitespace-only root `.gitignore`, like a blank README or license, instead of reporting it as found (#114).
- A file name that is not valid UTF-8 no longer crashes `--sarif` with `UnicodeEncodeError` or puts a lone surrogate in `--json`; the undecodable byte is shown as `\xNN`, like control characters (#110).
- A `.gitignore` rule with a reversed character range (`[z-a]*`) or a literal `]` first in a class (`[!]a]x`) no longer crashes `repodoctor check` with a traceback; the class is read the way git reads it, and an unusable one matches nothing (#100).
- `secret-risk` detects `-----BEGIN PGP PRIVATE KEY BLOCK-----` as a private key and no longer reports an Ansible `!vault` encrypted value as a credential assignment (#98).
- `secret-risk` no longer reports the `tiktoken` package name (`tiktoken==0.14.0`, `"tiktoken": "0.14.0"`) or a parameter that falls back to code (`api_key = api_key or os.getenv(...)`); a quoted non-empty fallback such as `password or "hunter22"` is still reported (#96).
- `secret-risk` reads `.gitignore` globs the way git does: `*` and `?` no longer cross directory separators (so `config/*.env` does not hide `config/sub/prod.env`), `**/` matches zero or more directories, a trailing `/**` matches everything inside, and `[...]` classes and `\#` escapes work (#94).
- `secret-risk` no longer warns about environment files inside a directory that `.gitignore` excludes (`secrets/`, `/deploy/`, `**/config/`); a leading slash now anchors a rule to its `.gitignore`'s directory, and a trailing-slash rule only matches directories (#90).

### Changed

- CI fails when branch coverage drops below 95% (the gate was 80%; the suite is at about 98%), and ruff also runs the bugbear (`B`) and simplify (`SIM`) rules (#92).
- CI runs lint, type checks and tests on Python 3.12 and 3.13 (#84).

### Added

- `repodoctor check` reads `skip`, `exclude` and `min-score` from `.repodoctor.toml` or the `[tool.repodoctor]` table of `pyproject.toml` in the checked directory; `--skip` and `--exclude` add to the file's lists, `--min-score` overrides it, and an unknown key, wrong type, unknown check id or invalid TOML exits 2 naming the file (#112).
- `repodoctor check --exclude GLOB` (repeatable) and the composite action's `exclude` input leave matching files, such as test fixtures with fake credentials, out of the `secret-risk` scan; `run(..., exclude=...)` and `evaluate_repository(..., exclude=...)` take the same globs, and every other file is still scanned (#108).
- The composite action accepts a `skip` input (space- or comma-separated check ids) that is passed as `--skip` to every run, so docs-only repositories or ones with an external CI service can opt out of a check (#106).
- `secret-risk` flags Linear (`lin_api_`), Replicate (`r8_`), Databricks (`dapi`), Notion (`ntn_`), Postman (`PMAK-`), Stripe webhook signing (`whsec_`) and Figma (`figd_`) tokens anywhere on a line, reported without the value (#104).
- `secret-risk` flags xAI (`xai-`), Grafana service-account (`glsa_`), Perplexity (`pplx-`), Google OAuth client secret (`GOCSPX-`) and age secret key (`AGE-SECRET-KEY-1`) tokens anywhere on a line, reported without the value (#102).
- `repodoctor check --skip CHECK_ID` (repeatable) leaves a check out of the run, the score and the text, JSON and SARIF output; an unknown id exits 2 and lists the valid ones (#88).
- The package ships a PEP 561 `py.typed` marker (included in the wheel), so type checkers use its annotations in downstream projects (#82).
- The `tests` check also passes when the repository has a conventionally named test file (`test_*.py`, `*_test.py`, `*_test.go`, `*.test.*` / `*.spec.*` for JS/TS, `*_spec.rb`, `*Test.java` / `*Test.kt`), so Go, co-located JS/TS and flat Python projects are no longer reported as having no tests (#71).
- `secret-risk` warns (-5) about environment files (`.env`, `.env.<name>`, `<name>.env`) that no applicable `.gitignore` excludes, naming the path only; templates such as `.env.example` stay clean and real credential findings still fail (#69).
- `secret-risk` flags Slack and Discord webhook URLs and Telegram, Twilio and Mailgun token formats, reported without the value; documentation placeholders such as `T00000000/B00000000/XXXX` stay clean (#67).
- `secret-risk` flags literal credentials in keyword arguments and inline dict entries anywhere on a line (`connect(password="...")`, `{"token": "..."}`); references, templates, comparisons and prompts stay clean (#65).
- `secret-risk` flags literal credentials under hyphenated keys (`x-api-key: ...`), in Dockerfile `ENV`/`ARG` lines and as a literal `Bearer <token>`; templates and `your_...` placeholders stay clean (#63).
- `secret-risk` flags literal credentials in declarations: `const`/`let`/`var`/`final`/`static`/`private` modifiers, a `String` type, PHP `$password = "..."` and typed keys (`password: str = "..."`); `await`/`new`/`function` and `$VAR` values count as references (#61).
- A composite GitHub Action (`uses: eyupcodes/RepoDoctor@...`) runs `repodoctor check` with `path`, `min-score` and `sarif` inputs and `score` / `sarif-file` outputs; CI runs it against the bundled examples (#59).
- The `tests` check also accepts root `spec/` and `specs/` directories and `tests/` or `__tests__/` directories at any depth, so monorepos (`packages/api/tests/`) and spec-style layouts are no longer reported as having no tests (#57).
- `secret-risk` flags SendGrid, Groq, DigitalOcean, Shopify and Docker Hub token formats anywhere on a line, reported without the value (#55).

### Changed

- Dependabot proposes monthly, grouped updates for pip dependencies and GitHub Actions (#73).
- CI runs `mypy --strict` on `src`; `mypy` is part of the `dev` extras (#45).

### Fixed

- `secret-risk` no longer reports placeholders that end in an ellipsis (`"sk-..."`, `"..."`), union-typed declarations (`api_key: SecretStr | None = Field(...)`) or identifiers and attribute chains passed as arguments or object properties (`apiKey: options.apiKey,`); literal values are still reported (#80).
- `secret-risk` no longer reports token-count and tokenizer special-token names (`characters_per_token`, `unk_token`, `pad_token`, ...) or `DATABASE_URL` values without an embedded password (`sqlite:///app.db`); real tokens and `DATABASE_URL=postgres://user:pw@host/db` are still reported (#78).
- The `readme` and `license` checks fail (and name the file) when the file is empty or only whitespace, instead of passing on the file name alone; unreadable files and a single non-empty candidate still count as present (#76).
- `secret-risk` no longer reports attribute references after `=` (`self.token`, `args.password`), format-string templates (`f"{pw}"`, `"%s"`) or masked values (`"******"`, `"xxx"`) as credential assignments; literal values and YAML `key: a.b.c` are still reported (#53).
- `secret-risk` now flags literal `SECRET_KEY` assignments (Django/Flask settings, `JWT_SECRET_KEY`, Rails `SECRET_KEY_BASE`); references and `SECRET_KEY_FILE` stay ignored (#51).
- `secret-risk` now flags literal credentials in YAML list items (`- DB_PASSWORD=...`), camelCase keys (`apiKey: '...'`) and `passwd`, and ignores `process.env.X` references (#49).
- `secret-risk` no longer reports quoted template expressions (`token: "${{ secrets.GITHUB_TOKEN }}"`, Jinja `{{ var }}`) or command substitutions (`$(cat file)`, backticks) as credential assignments (#47).
- The `license` check accepts `COPYING`, `UNLICENSE`, `LICENSE-MIT` and `LICENSE-APACHE` at the repository root instead of reporting a missing license (#43).

### Added

- `repodoctor check --min-score N` exits 1 only when the health score is below `N` or a check failed, so CI can tolerate known warnings (#41).
- `secret-risk` recognises Hugging Face (`hf_`), npm (`npm_`), GitLab (`glpat-`) and PyPI (`pypi-`) tokens anywhere on a line (#39).

### Fixed

- `secret-risk` flags literal passwords embedded in URLs such as `postgres://app:hunter2@db/prod` (reported as `url credential`); templated passwords and dummy words are ignored (#37).
- The scanner skips `.mypy_cache`, `.tox`, `.nox`, `.eggs` and `htmlcov`, so generated files no longer use up the scan limits or cause `secret-risk` false positives (#35).
- `secret-risk` lists findings in file order by numeric line (`a.py:2` before `a.py:10`) in the terminal, JSON and SARIF output (#33).
- `secret-risk` flags credentials whose key is quoted, such as `"api_key": "..."` in JSON or dict literals (#31).
- `secret-risk` no longer misses a credential on the first line of a file saved with a UTF-8 BOM (#29).
- `secret-risk` and other line-based findings report real line numbers in files containing form feeds, U+2028 or similar characters: only CRLF, LF and CR end a line (#27).
- The `ci` check no longer treats YAML files in nested `.github/workflows/` directories as active GitHub Actions workflows.
- Files exceeding the per-file line scan limit now produce an incomplete-scan warning instead of silently reporting a clean secret check; findings in inspected lines are still reported.
- SARIF finding locations percent-encode file paths so spaces, reserved URI characters and Unicode filenames link to the correct file.
- `repodoctor check` prints invalid-target errors to stderr instead of stdout, so `--json` output stays machine-readable; exit code 2 is unchanged (#15).
- `secret-risk` no longer flags secret references as credential assignments: GitHub Actions `${{ ... }}` expressions, calls and subscripts like `os.getenv(...)` / `os.environ[...]`, `None`/`null`/boolean literals and bare type annotations. Quoted and literal values are still reported (#13).

### Added

- The `ci` check also passes for a root `.gitlab-ci.yml`, `.circleci/config.yml`, `azure-pipelines.yml`, `Jenkinsfile`, `.travis.yml` or `bitbucket-pipelines.yml`, not only GitHub Actions workflows (#22).
- `secret-risk` skips a line that contains `repodoctor: ignore`, so reviewed findings such as fake credentials in test fixtures can be suppressed one line at a time (#20).
- `repodoctor check --sarif` prints a SARIF 2.1.0 log (one rule per check, file and line for `secret-risk` findings, no matched values); it cannot be combined with `--json` (#17).
- `repodoctor check --json` prints the score, summary counts and every check as one JSON object; exit codes are unchanged (#11).
- `secret-risk` flags well-known token formats (GitHub, AWS, Slack, Stripe, Google, `sk-` LLM keys) anywhere on a line, reported as `(known token format)`; obvious placeholders like `ghp_xxxx…` are ignored (#9).
- MIT license, declared in package metadata (#7).

### Changed

- Added regression tests ensuring file and byte scan limits stop further directory traversal and file reads.
- Added tests for scanner failure handling (unreadable files and directories, byte limit, non-UTF-8 and binary files) and the `python -m repodoctor` entry point; removed a redundant diagnostic branch (#5).

## [0.1.0] - 2026-09-09

### Added

- Initial release of `repodoctor` CLI.
- Core repository scanner with bounded traversal:
  - 1 MiB maximum file size limit with diagnostic reporting.
  - 10,000 lines limit per text file.
  - 10,000 maximum total files indexed.
  - 8 MiB maximum cumulative byte scan limit.
  - Binary file detection via NUL byte (`\x00`).
  - Directory and file symlink protection.
  - Control character and ANSI escape sequence sanitization.
- Six core health and hygiene checks:
  - `readme`: Root README presence check.
  - `license`: Root license presence check.
  - `gitignore`: VCS `.gitignore` check.
  - `tests`: Test directory check (`tests/`, `test/`, `__tests__/`).
  - `ci`: GitHub Actions workflow detection (`.github/workflows/*.yml|*.yaml`).
  - `secret-risk`: Secret, credential, and private key hygiene check with matched value redaction.
- Deterministic health score algorithm (0 to 100).
- Rich terminal report with status indicators and actionable finding paths.
- Command-line interface with `--version` and `check` commands.
- Exit codes: `0` (clean), `1` (findings/warnings), `2` (invalid config/target).
- Test suite with 42 unit and integration tests achieving >91% branch coverage.
- Built-in healthy and risky repository test fixtures and reference outputs.

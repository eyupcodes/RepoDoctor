# RepoDoctor

Deterministic repository health, structure, and security hygiene analyzer CLI.

[![CI](https://github.com/eyupcodes/RepoDoctor/actions/workflows/ci.yml/badge.svg)](https://github.com/eyupcodes/RepoDoctor/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)

---

## 1. What does RepoDoctor do?

RepoDoctor inspects local Git repositories and codebases from your terminal to verify essential structural files, test suites, continuous integration configurations, and secret hygiene before publishing or deploying code.

It scores repositories on a deterministic scale (0 to 100) and produces structured terminal reports with actionable failure locations.

## 2. Why does it exist?

Small projects, MVPs, and rapid prototypes frequently miss foundational quality safeguards—such as licenses, `.gitignore` entries, test directories, or CI pipelines—and accidentally leak environment files, API keys, or private SSH/TLS keys.

RepoDoctor automates these baseline audits into a single zero-network, read-only terminal command.

## 3. 30-Second Quickstart

### Installation

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e .
```

### Run Check

```bash
# Check current directory
repodoctor check .

# Check specific repository path
repodoctor check path/to/repo

# Display version
repodoctor --version
```

## 4. Example Output

### Healthy Repository (Score: 100/100, Exit code: 0)

```text
Repository: examples/healthy-repository
Score: 100/100
PASS  readme — Found README file.
PASS  license — Found license file.
PASS  gitignore — Found .gitignore file.
PASS  tests — Found test directory.
PASS  ci — Found CI workflow.
PASS  secret-risk — No secret risks found.
Summary: 6 passed, 0 warnings, 0 failed
```

### Risky Repository (Score: 0/100, Exit code: 1)

```text
Repository: examples/risky-repository
Score: 0/100
PASS  readme — Found README file.
FAIL  license — Missing license file.
FAIL  gitignore — Missing .gitignore file.
FAIL  tests — Missing test directory.
FAIL  ci — Missing CI workflow.
FAIL  secret-risk — Found 1 potential secret risk(s).
       config.txt:1 (credential assignment)
Summary: 1 passed, 0 warnings, 5 failed
```

Add `--json` to print the result as a single JSON object (score, summary counts and every check) for scripts and CI. Exit codes do not change, and like the terminal report it only contains `<path>:<line> (<risk class>)`, never the matched value:

```bash
repodoctor check . --json
```

```json
{"target": "/path/to/repo", "score": 85, "summary": {"passed": 5, "warnings": 0, "failed": 1}, "checks": [{"id": "readme", "status": "PASS", "summary": "Found README file.", "paths": []}]}
```

Add `--sarif` to print a [SARIF 2.1.0](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html) log instead, for example to upload to GitHub code scanning. Each check is a rule; warnings and failures become results, and `secret-risk` findings carry the file and line (never the matched value). It cannot be combined with `--json` (exit code 2); other exit codes do not change:

```bash
repodoctor check . --sarif > repodoctor.sarif
```

Run the built-in examples directly:

```bash
repodoctor check examples/healthy-repository
repodoctor check examples/risky-repository
```

---

## Checks & Scoring

| Check ID | Description | Pass Condition | Failure Penalty |
|----------|-------------|----------------|-----------------|
| `readme` | Project documentation | Exact root file: `README`, `README.md`, `README.txt`, `README.rst`; fails if every match is empty or blank | -15 |
| `license` | Open source / project license | Exact root file: `LICENSE`, `LICENCE`, `COPYING`, `UNLICENSE`, `LICENSE-MIT` or `LICENSE-APACHE` (each also with `.md`/`.txt`); fails if every match is empty or blank | -15 |
| `gitignore` | VCS ignore patterns | Root `.gitignore` exists and is not empty or blank | -15 |
| `tests` | Automated test suite | Root directory `tests/`, `test/`, `__tests__/`, `spec/` or `specs/` exists, or a `tests/` or `__tests__/` directory at any depth (not inside excluded directories such as `node_modules`, or a conventionally named test file such as `test_*.py`, `*_test.py`, `*_test.go`, `*.test.ts` / `*.spec.js`, `*_spec.rb` or `*Test.java`) | -15 |
| `ci` | Continuous integration | Active workflow in `.github/workflows/*.yml` or `*.yaml`, or a root `.gitlab-ci.yml`, `.circleci/config.yml`, `azure-pipelines.yml`, `Jenkinsfile`, `.travis.yml` or `bitbucket-pipelines.yml` | -15 |
| `secret-risk` | Secret & credential hygiene | Zero matched private keys, secret-named assignments with a literal value (`API_KEY`/`apiKey`, `PASSWORD`/`passwd`, also as YAML list items such as `- DB_PASSWORD=...` and in declarations such as `const apiKey = "..."`, `private static final String API_KEY = "..."`, `$password = "..."` or `password: str = "..."`, HTTP-header style keys such as `x-api-key: ...`, Dockerfile `ENV`/`ARG` lines, keyword arguments and dict entries with a quoted literal value such as `connect(password="...")` or `{"token": "..."}`, or a literal `Authorization: Bearer <token>` (templates such as `${TOKEN}` or `<token>` and `your_...` placeholders are ignored); references such as `${{ secrets.X }}` (quoted or not), Jinja `{{ var }}`, `$(command)`, `os.environ[...]`, `os.getenv(...)` or `process.env.X` are ignored; so are token-count and special-token names such as `characters_per_token` or `unk_token`, and `DATABASE_URL` values without an embedded password; documentation placeholders ending in `...` such as `sk-...`, union annotations such as `key: SecretStr | None = Field(...)` and identifiers passed on as arguments or properties such as `apiKey: options.apiKey,` are ignored too), literal passwords embedded in URLs (`scheme://user:password@host`; templates such as `${PW}`, `%s` or `<password>` and dummy words like `password` are ignored), or well-known token formats (GitHub, AWS, Slack, Stripe, Google, LLM API keys, Hugging Face, npm, GitLab, PyPI, SendGrid, Groq, DigitalOcean, Shopify, Docker Hub, Telegram, Twilio, Mailgun, xAI, Grafana, Perplexity, Google OAuth client secrets, age keys, Linear, Replicate, Databricks, Notion, Postman, Stripe webhook secrets, Figma, Slack and Discord webhook URLs); uninspected files, and environment files (`.env`, `.env.production`, `production.env`) that no `.gitignore` rule excludes, trigger warnings (-5; templates such as `.env.example` are ignored and the file's content is never printed) | -40 |

To suppress a reviewed `secret-risk` finding (for example a fake credential in a test fixture), put `repodoctor: ignore` on the same line, usually in a comment: `password = "fixture"  # repodoctor: ignore`. Only that line is skipped.

To leave whole paths out of the `secret-risk` scan, such as test fixtures, pass `--exclude GLOB` (repeatable): `repodoctor check --exclude 'tests/**' --exclude 'docs/examples/'`. Globs use `.gitignore` syntax relative to the checked directory (a pattern with a slash is anchored to it, one without matches a name at any depth), and a file inside a matching directory is skipped too. Excluded files are also left out of the unignored-environment-file warning; every other check still sees them, and a secret in any other file still fails the run.

**Score calculation:** `max(0, 100 - sum(penalties))`.

### Exit Codes

| Exit Code | Meaning |
|-----------|---------|
| `0` | All checks passed (healthy repository, score: 100) |
| `1` | One or more warnings or check failures detected |
| `2` | Configuration error, missing target, target is not a directory, or unknown `--skip` id |

With `--min-score N` (0-100) warnings alone no longer fail the run: the exit code is `1` only if the score is below `N` or a check failed. A failed check, including `secret-risk`, always exits `1`. Example: `repodoctor check --min-score 90`.

With `--skip CHECK_ID` (repeatable) a check is not run, scored or reported, for example `repodoctor check --skip tests --skip ci` for a docs-only repository or one that uses an external CI service. Valid ids are `readme`, `license`, `gitignore`, `tests`, `ci` and `secret-risk`; an unknown id exits `2`.


### Project settings

Keep the options in the repository instead of repeating them on every command. `repodoctor check` reads `.repodoctor.toml` in the checked directory, or the `[tool.repodoctor]` table of its `pyproject.toml` (the dedicated file wins when both exist):

```toml
# .repodoctor.toml  (or [tool.repodoctor] in pyproject.toml)
skip = ["ci"]
exclude = ["tests/**"]
min-score = 90
```

`skip` and `exclude` take the same values as `--skip` and `--exclude`; command-line values are added to them, and `--min-score` overrides the file. Unknown keys, wrong types, unknown check ids and invalid TOML exit `2` with a message that names the file. The composite action picks the file up too, because it checks the same directory.

---

## GitHub Action

Run RepoDoctor in a workflow with the composite action in this repository:

```yaml
jobs:
  repodoctor:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      security-events: write
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"
      - id: doctor
        uses: eyupcodes/RepoDoctor@main
        with:
          min-score: "90"
          sarif: "true"
      - uses: github/codeql-action/upload-sarif@v4
        if: always()
        with:
          sarif_file: ${{ steps.doctor.outputs.sarif-file }}
```

| Input | Default | Meaning |
|-------|---------|---------|
| `path` | `.` | Repository directory to check |
| `min-score` | empty | Same as `--min-score`; empty means any warning fails the job |
| `sarif` | `false` | Also write a SARIF 2.1.0 log and return its path as `sarif-file` |
| `skip` | empty | Check ids to leave out, separated by spaces or commas (same ids as `--skip`, for example `ci tests`); an unknown id fails the job |
| `exclude` | empty | Globs of files the secret scan must not read, separated by spaces or commas (same as `--exclude`, for example `tests/**`) |

The `score` output holds the 0-100 score. The job fails with the same exit code as `repodoctor check` (1 for failed checks or a score below `min-score`, 2 for a configuration error). Pin `@main` to a release tag or commit SHA in your own workflows.

---

## Safety & Hardening Architecture

RepoDoctor is strictly **read-only** and bounded against common static analysis attack vectors and resource exhaustion:

- **No Value Leakage:** Matched credentials or private keys are never stored, logged, or printed. Output only notes `<path>:<line> (<risk class>)`.
- **ANSI & Control Character Sanitization:** File paths and summary lines sanitize terminal escape sequences (`\x1b`) and C0 control codes to prevent terminal injection attacks.
- **Symlink Protection:** Directory and file symlinks are never traversed, preventing infinite recursion loops and out-of-boundary file reads.
- **Resource Bounds:**
  - Max file size: 1 MiB per file (oversized files flagged as diagnostics)
  - Max text lines: 10,000 lines inspected per file
  - Max cumulative bytes: 8 MiB per scan to prevent RAM exhaustion
  - Max files: 10,000 files indexed
- **Binary File Skipping:** Files containing NUL bytes (`\x00`) are safely skipped without Unicode decode exceptions.
- **Excluded Directories:** Standard dependency and cache folders (`.git`, `node_modules`, `.venv`, `dist`, `__pycache__`, `.mypy_cache`, `.tox`, `.nox`, `.eggs`, `htmlcov`, etc.) are skipped by default.

---

## Development & Testing

```bash
# Install with development dependencies
pip install -e ".[dev]"

# Lint and format checks
ruff check .
ruff format --check .

# Run test suite with branch coverage enforcement (>= 95%)
pytest --cov=repodoctor --cov-branch --cov-fail-under=95
```

---

## License

RepoDoctor is released under the [MIT License](LICENSE).

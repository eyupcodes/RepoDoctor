import pytest

from repodoctor.checks import evaluate_repository
from repodoctor.models import CheckStatus
from repodoctor.scanner import scan_repository
from tests.helpers import make_healthy_repository


def test_all_checks_pass_for_healthy_repository(tmp_path):
    make_healthy_repository(tmp_path)

    checks = evaluate_repository(scan_repository(tmp_path))

    assert [check.id for check in checks] == [
        "readme",
        "license",
        "gitignore",
        "tests",
        "ci",
        "secret-risk",
    ]
    assert all(check.status is CheckStatus.PASS for check in checks)


def test_missing_structure_checks_fail(tmp_path):
    checks = evaluate_repository(scan_repository(tmp_path))

    assert all(check.status is CheckStatus.FAIL for check in checks[:5])
    assert checks[-1].status is CheckStatus.PASS


def _tests_status(root):
    return {c.id: c.status for c in evaluate_repository(scan_repository(root))}["tests"]


@pytest.mark.parametrize(
    "directory",
    ["spec", "specs", "packages/api/tests", "src/__tests__", "apps/web/tests"],
)
def test_tests_check_accepts_spec_and_nested_test_directories(tmp_path, directory):
    (tmp_path / directory).mkdir(parents=True)

    assert _tests_status(tmp_path) is CheckStatus.PASS


@pytest.mark.parametrize(
    "directory",
    [
        "src/test",
        "docs/spec",
        "node_modules/pkg/tests",
        "tests_old",
        "src/mytests",
    ],
)
def test_tests_check_still_fails_without_a_real_test_directory(tmp_path, directory):
    (tmp_path / directory).mkdir(parents=True)

    assert _tests_status(tmp_path) is CheckStatus.FAIL


def _ci_status(root):
    return next(c for c in evaluate_repository(scan_repository(root)) if c.id == "ci")


@pytest.mark.parametrize("ci_file", ["ci.yml", "ci.yaml"])
def test_ci_check_accepts_direct_github_workflows(tmp_path, ci_file):
    path = tmp_path / ".github" / "workflows" / ci_file
    path.parent.mkdir(parents=True)
    path.write_text("name: CI\n", encoding="utf-8")

    assert _ci_status(tmp_path).status is CheckStatus.PASS


@pytest.mark.parametrize("ci_file", ["archive/ci.yml", "archive/nested/ci.yaml"])
def test_ci_check_ignores_nested_github_workflows(tmp_path, ci_file):
    path = tmp_path / ".github" / "workflows" / ci_file
    path.parent.mkdir(parents=True)
    path.write_text("name: Archived CI\n", encoding="utf-8")

    assert _ci_status(tmp_path).status is CheckStatus.FAIL


@pytest.mark.parametrize(
    "ci_file",
    [
        ".gitlab-ci.yml",
        ".circleci/config.yml",
        "azure-pipelines.yml",
        "Jenkinsfile",
        ".travis.yml",
        "bitbucket-pipelines.yml",
    ],
)
def test_ci_check_accepts_other_ci_services(tmp_path, ci_file):
    path = tmp_path / ci_file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("stages: []\n", encoding="utf-8")

    assert _ci_status(tmp_path).status is CheckStatus.PASS


@pytest.mark.parametrize("ci_file", ["docs/.gitlab-ci.yml", "sub/Jenkinsfile"])
def test_ci_check_ignores_ci_files_outside_the_root(tmp_path, ci_file):
    path = tmp_path / ci_file
    path.parent.mkdir(parents=True)
    path.write_text("stages: []\n", encoding="utf-8")

    assert _ci_status(tmp_path).status is CheckStatus.FAIL


def test_secret_risk_reports_location_without_value(tmp_path):
    make_healthy_repository(tmp_path)
    secret_value = "synthetic-nonproduction-value-123456"
    (tmp_path / ".env").write_text(f"API_KEY={secret_value}\n", encoding="utf-8")

    checks = evaluate_repository(scan_repository(tmp_path))
    secret_check = checks[-1]

    assert secret_check.status is CheckStatus.FAIL
    assert secret_check.paths == (".env:1 (credential assignment)",)
    assert secret_value not in secret_check.summary
    assert secret_value not in repr(secret_check)


def test_secret_risk_line_numbers_ignore_form_feeds_and_unicode_separators(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / "config.txt").write_bytes(
        "# header\x0c\u2028\nAPI_KEY=synthetic-nonproduction-value-123456\n".encode()
    )

    checks = evaluate_repository(scan_repository(tmp_path))

    assert checks[-1].paths == ("config.txt:2 (credential assignment)",)


def test_scans_extensionless_files_and_common_credential_names(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / "Dockerfile").write_text(
        "GITHUB_TOKEN=synthetic-nonproduction-value-123456\n", encoding="utf-8"
    )

    secret_check = evaluate_repository(scan_repository(tmp_path))[-1]

    assert secret_check.status is CheckStatus.FAIL
    assert secret_check.paths == ("Dockerfile:1 (credential assignment)",)


def test_backup_names_do_not_satisfy_readme_or_license(tmp_path):
    (tmp_path / "README-backup.txt").write_text("backup", encoding="utf-8")
    (tmp_path / "LICENSE-old").write_text("backup", encoding="utf-8")

    checks = evaluate_repository(scan_repository(tmp_path))

    assert checks[0].status is CheckStatus.FAIL
    assert checks[1].status is CheckStatus.FAIL


def test_placeholder_credentials_are_not_risks(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / ".env.example").write_text(
        "API_KEY=your_api_key_here\n", encoding="utf-8"
    )

    checks = evaluate_repository(scan_repository(tmp_path))

    assert checks[-1].status is CheckStatus.PASS


def _fake_tokens() -> dict[str, str]:
    """Token-shaped test values, assembled at runtime so no literal is committed."""
    body = "aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bD1fG3hJ5"
    return {
        "github": "gh" + "p_" + body,
        "github_fine_grained": "github" + "_pat_" + (body * 2)[:60],
        "aws": "AK" + "IA" + "Q3W5E7R9T1Y3U5I7",
        "slack": "xo" + "xb-" + "1234567890-abcdefghij",
        "stripe": "sk" + "_live_" + body[:24],
        "google": "AI" + "za" + body[:35],
        "llm": "s" + "k-" + body,
        "huggingface": "h" + "f_" + body,
        "npm": "np" + "m_" + body,
        "gitlab": "glp" + "at-" + body[:20],
        "pypi": "py" + "pi-AgEIcHlwaS5vcmc" + body + body[:20],
        "sendgrid": "S" + "G." + body[:22] + "." + (body * 2)[:43],
        "groq": "gs" + "k_" + (body + body)[:48],
        "digitalocean": "do" + "p_v1_" + "0123456789abcdef" * 4,
        "shopify": "shp" + "at_" + "0123456789abcdef" * 2,
        "docker_hub": "dck" + "r_pat_" + body[:27],
        "slack_webhook": "https://hooks.slack"
        + ".com/services/T0A1B2C3D/B4E5F6G7H/"
        + body[:24],
        "discord_webhook": "https://discord"
        + ".com/api/webhooks/123456789012345678/"
        + (body * 2)[:68],
        "telegram": "123456789:" + "AA" + body[:33],
        "twilio": "S" + "K" + "0123456789abcdef" * 2,
        "mailgun": "ke" + "y-" + "0123456789abcdef" * 2,
        "xai": "xa" + "i-" + (body * 3)[:80],
        "grafana": "gl" + "sa_" + (body)[:32] + "_" + "0123abcd",
        "perplexity": "pp" + "lx-" + (body * 2)[:48],
        "google_oauth_secret": "GOC" + "SPX-" + body[:28],
        "linear": "lin" + "_api_" + (body * 2)[:40],
        "replicate": "r8" + "_" + (body * 2)[:37],
        "databricks": "dap" + "i" + "0123456789abcdef" * 2,
        "notion": "nt" + "n_" + (body * 2)[:43],
        "postman": "PM"
        + "AK-"
        + "0123456789abcdef01234567"
        + "-"
        + "0123456789abcdef" * 2
        + "01",
        "stripe_webhook": "wh" + "sec_" + body[:32],
        "figma": "fi" + "gd_" + (body * 2)[:40],
        "age": "AGE-SECRET-"
        + "KEY-1"
        + "QPZRY9X8GF2TVDW0S3JN54KHCE6MUA7L"
        + "QPZRY9X8GF2TVDW0S3JN54KHCE",
    }


@pytest.mark.parametrize("kind", sorted(_fake_tokens()))
def test_known_token_formats_are_flagged_without_value(tmp_path, kind):
    make_healthy_repository(tmp_path)
    token = _fake_tokens()[kind]
    (tmp_path / "client.py").write_text(
        f'headers = {{"Authorization": "Bearer {token}"}}\n', encoding="utf-8"
    )

    secret_check = evaluate_repository(scan_repository(tmp_path))[-1]

    assert secret_check.status is CheckStatus.FAIL
    assert secret_check.paths == ("client.py:1 (known token format)",)
    assert token not in repr(secret_check)


def test_token_on_an_assignment_line_is_reported_once(tmp_path):
    make_healthy_repository(tmp_path)
    token = _fake_tokens()["github"]
    (tmp_path / ".env").write_text(f"GITHUB_TOKEN={token}\n", encoding="utf-8")

    secret_check = evaluate_repository(scan_repository(tmp_path))[-1]

    assert secret_check.paths == (".env:1 (known token format)",)


def test_ordinary_text_is_not_mistaken_for_a_token(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / "notes.md").write_text(
        "Use a sk-learn style pipeline.\n"
        "The task-force-review-meeting-notes-for-march-2024-are-linked.\n"
        "commit 0123456789abcdef0123456789abcdef01234567\n",
        encoding="utf-8",
    )

    assert evaluate_repository(scan_repository(tmp_path))[-1].status is CheckStatus.PASS


def test_words_starting_like_new_token_prefixes_are_not_tokens(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / "notes.md").write_text(
        "hf_model_loading_utilities_for_the_transformers_pipeline is a helper.\n"
        "Run npm_config_cache=/tmp npm ci\n"
        "See glpat-docs for details.\n"
        "gsk_config_loader_for_the_groq_client is a helper.\n"
        "dop_v1_is_the_prefix_digitalocean_uses.\n"
        "dckr_pat_ and SG.example are only prefixes.\n"
        "Create a hooks.slack.com/services/ URL in the Slack admin page.\n"
        "The discord.com/api/webhooks/ endpoint takes an id and a token.\n"
        "key-value pairs and SKU0123 are not tokens; 12:30:45 is a time.\n"
        "xai-grok-client, glsa_ and pplx-api are only names; GOCSPX- is a prefix.\n"
        "AGE-SECRET-KEY-1 is how age private keys start.\n"
        "lin_api_keys, r8_ and dapi are names; ntn_ and figd_ are only prefixes.\n"
        "PMAK- keys and whsec_ secrets are explained in the docs.\n",
        encoding="utf-8",
    )

    assert evaluate_repository(scan_repository(tmp_path))[-1].status is CheckStatus.PASS


def test_webhook_placeholders_are_not_risks(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / "docs.md").write_text(
        "https://hooks.slack" + ".com/services/T00000000/B00000000/" + "X" * 24 + "\n"
        "https://discord" + ".com/api/webhooks/000000000000000000/" + "x" * 68 + "\n",
        encoding="utf-8",
    )

    assert evaluate_repository(scan_repository(tmp_path))[-1].status is CheckStatus.PASS


def test_placeholder_tokens_are_not_risks(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / "docs.md").write_text(
        "Example: gh" + "p_" + "x" * 36 + "\nSample id AK" + "IA" + "0" * 16 + "\n",
        encoding="utf-8",
    )

    assert evaluate_repository(scan_repository(tmp_path))[-1].status is CheckStatus.PASS


def test_real_token_after_a_placeholder_on_the_same_line_is_still_flagged(tmp_path):
    make_healthy_repository(tmp_path)
    placeholder = "gh" + "p_" + "x" * 36
    (tmp_path / "docs.md").write_text(
        f"{placeholder} {_fake_tokens()['github']}\n", encoding="utf-8"
    )

    secret_check = evaluate_repository(scan_repository(tmp_path))[-1]

    assert secret_check.paths == ("docs.md:1 (known token format)",)


def _secret_paths(tmp_path, name: str, line: str) -> tuple[str, ...]:
    make_healthy_repository(tmp_path)
    (tmp_path / name).write_text(line + "\n", encoding="utf-8")
    return evaluate_repository(scan_repository(tmp_path))[-1].paths


@pytest.mark.parametrize(
    "line",
    [
        "DB_PASSWORD=hunter2",
        'password = "abc123xyz"',
        'password = "get_password()"',
        "client_secret: s3cr3tvalue",
        '{"api_key": "abcd1234efgh"}',
        '  "password": "hunter2hunter2",',
        "'client_secret': 'abcd1234',",
        'password = "{notatemplate"',
        'password = "abc$(def"',
        "  - DB_PASSWORD=hunter2hunter2",
        "- 'api_key': 'abcd1234efgh'",
        "apiKey: 'abcd1234efgh5678abcd'",
        '{"apiKey": "abcd1234efgh5678abcd"}',
        "passwd=abcd1234efgh",
        "  - AWS_ACCESSKEY=abcd1234efgh",
        'SECRET_KEY = "django-insecure-abcd1234efgh"',
        "secret_key: abcd1234efgh",
        "JWT_SECRET_KEY=abcd1234efgh",
        "SECRET_KEY_BASE=abcd1234efgh",
        "password: my.real.pw1",
        'password = f"abc123xyz"',
        'const apiKey = "abcd1234efgh5678";',
        "let password = 'realpass1';",
        'export const SECRET = "abcd1234efgh"',
        'var secret = "abcd1234efgh";',
        'final String password = "realpass1";',
        'private static final String API_KEY = "abcd1234efgh";',
        'String token = "abcd1234efgh";',
        '$password = "realpass1";',
        'password: str = "realpass1"',
        'API_KEY: Final = "abcd1234efgh"',
        'let token: string = "abc12345xyz"',
        "const token = newtoken123;",
        'self.password: Optional[str] = "realpass1"',
        "x-api-key: abcd1234efgh5678",
        '{"X-API-Key": "abcd1234efgh5678"}',
        "SECRET-KEY: abcd1234efgh",
        "ENV DB_PASSWORD=realpass1",
        "ARG TOKEN=abcd1234efgh",
    ],
)
def test_hardcoded_credentials_are_still_risks(tmp_path, line):
    assert _secret_paths(tmp_path, "settings.txt", line) == (
        "settings.txt:1 (credential assignment)",
    )


@pytest.mark.parametrize(
    "line",
    [
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9abc123",
        'curl -H "Authorization: Bearer 9f8a7b6c5d4e3f2a1b0c" https://api.example.com',
    ],
)
def test_literal_bearer_tokens_are_risks(tmp_path, line):
    assert _secret_paths(tmp_path, "client.txt", line) == (
        "client.txt:1 (bearer token)",
    )


@pytest.mark.parametrize(
    "line",
    [
        "GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}",
        'api_key = os.environ["API_KEY"]',
        'password = os.getenv("PW")',
        "token = get_token()",
        "token: str = None",
        "password=None",
        '  "token": null,',
        '{"api_key": "${API_KEY}"}',
        '  "password": os.getenv("PW"),',
        '  "max_tokens": 100,',
        'SECRET_KEY = os.environ["SECRET_KEY"]',
        'SECRET_KEY = config("SECRET_KEY")',
        "SECRET_KEY=changeme",
        "SECRET_KEY_FILE=/run/secrets/django",
        'token: "${{ secrets.GITHUB_TOKEN }}"',
        "password: '${{ secrets.DB_PASSWORD }}'",
        'client_secret: "{{ vault_secret }}"',
        "password: {{ vault_password }}",
        "export TOKEN=$(cat /run/secrets/token)",
        "TOKEN=`cat token.txt`",
        "  - API_KEY=changeme",
        "apiKey: ${API_KEY}",
        "- DB_PASSWORD=${DB_PASSWORD}",
        "apiKey: process.env.API_KEY",
        "passwd=$PASSWD",
        "token = self.token",
        "password = args.password,",
        "api_key=settings.api.key",
        'password = f"{pw}"',
        'password = "{}"',
        'password = "%s"',
        'password = "%(pw)s"',
        'secret = "******"',
        'api_key = "xxx"',
        "const token = getToken();",
        "const password = props.password;",
        "const token = process.env.TOKEN;",
        "const { token } = req.body;",
        "const password = await promptPassword();",
        "const token = new Token();",
        "const secret = function () {};",
        'final String password = request.getParameter("pw");',
        'private static final String TOKEN = System.getenv("TOKEN");',
        "$password = $_ENV['PASSWORD'];",
        "password: str = None",
        "token: string = null",
        "ARG TOKEN=${TOKEN}",
        "ENV API_KEY=changeme",
        "x-api-key: ${API_KEY}",
        '{"X-API-Key": os.environ["KEY"]}',
        "Authorization: Bearer ${TOKEN}",
        "Authorization: Bearer <token>",
        'headers = {"Authorization": f"Bearer {token}"}',
        "Authorization: Bearer YOUR_ACCESS_TOKEN_HERE1",
        "Authorization: Bearer abcdefghijklmnopqrstuvwxyz",
        "Bearer xxxxxxxxxxxxxxxxxxxxxxx1",
    ],
)
def test_secret_references_are_not_risks(tmp_path, line):
    assert _secret_paths(tmp_path, "settings.txt", line) == ()


@pytest.mark.parametrize(
    "line",
    [
        'connect(host, password="s3cret!pw")',
        "client = Client(api_key='abcd1234efgh')",
        'settings = dict(token="abcd1234efgh")',
        'db = {"password": "s3cret!pw"}',
        'x = {"a": 1, "api_key": "abcd1234efgh"}',
        "const c = { apiKey: 'abcd1234efgh' };",
        'requests.get(url, params={"access_key": "abcd1234efgh"})',
    ],
)
def test_inline_literal_credentials_are_risks(tmp_path, line):
    assert _secret_paths(tmp_path, "client.py", line) == (
        "client.py:1 (credential assignment)",
    )


def test_inline_credential_value_is_never_printed(tmp_path):
    (tmp_path / "client.py").write_text('connect(password="zzqq9981")\n')
    result = evaluate_repository(scan_repository(tmp_path))[-1]
    assert "zzqq9981" not in repr(result)


@pytest.mark.parametrize(
    "line",
    [
        'connect(host, password=os.environ["PW"])',
        "connect(host, password=args.password)",
        'Client(api_key="your_api_key")',
        'Client(api_key="${API_KEY}")',
        'Client(token="{token}")',
        'headers = {"token": "<token>"}',
        'db = {"password": "%s"}',
        'if token == "abcd1234efgh":',
        'pw = getpass("password: ")',
        'print("Enter your api_key: ")',
        'login(password="")',
        'x = {"max_tokens": "1000"}',
    ],
)
def test_inline_references_and_prompts_are_not_risks(tmp_path, line):
    assert _secret_paths(tmp_path, "client.py", line) == ()


@pytest.mark.parametrize(
    "line",
    [
        'password = "abc123xyz"  # repodoctor: ignore',
        "DB_PASSWORD=hunter2 # repodoctor: ignore",
        "-----BEGIN RSA PRIVATE KEY----- # repodoctor: ignore",
    ],
)
def test_marked_lines_are_not_risks(tmp_path, line):
    assert _secret_paths(tmp_path, "settings.txt", line) == ()


def test_marker_only_covers_its_own_line(tmp_path):
    content = 'password = "abc123xyz"  # repodoctor: ignore\nDB_PASSWORD=hunter2\n'

    assert _secret_paths(tmp_path, "settings.txt", content) == (
        "settings.txt:2 (credential assignment)",
    )


def test_secret_findings_are_ordered_by_path_then_numeric_line(tmp_path):
    make_healthy_repository(tmp_path)
    lines = ["# filler"] * 100
    for number in (2, 9, 10, 100):
        lines[number - 1] = 'password = "hunter2hunter2"'
    (tmp_path / "b.py").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (tmp_path / "a.py").write_text('\npassword = "hunter2hunter2"\n', encoding="utf-8")

    secret = next(
        check
        for check in evaluate_repository(scan_repository(tmp_path))
        if check.id == "secret-risk"
    )

    assert secret.paths == (
        "a.py:2 (credential assignment)",
        "b.py:2 (credential assignment)",
        "b.py:9 (credential assignment)",
        "b.py:10 (credential assignment)",
        "b.py:100 (credential assignment)",
    )
    assert secret.summary == "Found 5 potential secret risk(s)."


@pytest.mark.parametrize(
    "line",
    [
        "DB_URL=postgres://app:hunter2@db.internal/prod",
        "BROKER=redis://:s3cr3tvalue@cache:6379/0",
        'conn = "mongodb+srv://admin:Zx9fQ2@cluster0.example.net/test"',
        "git clone https://bot:ghs8rT4uQ@git.example.com/org/repo.git",
    ],
)
def test_passwords_embedded_in_urls_are_risks(tmp_path, line):
    assert _secret_paths(tmp_path, "settings.txt", line) == (
        "settings.txt:1 (url credential)",
    )


def test_url_password_value_is_never_printed(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / "cfg.txt").write_text(
        "DB_URL=postgres://app:hunter2@db/prod\n", encoding="utf-8"
    )

    secret_check = evaluate_repository(scan_repository(tmp_path))[-1]

    assert secret_check.status is CheckStatus.FAIL
    assert "hunter2" not in secret_check.summary
    assert "hunter2" not in repr(secret_check)


def test_url_password_on_a_credential_assignment_is_reported_once(tmp_path):
    assert _secret_paths(
        tmp_path, "settings.txt", "DATABASE_URL=postgres://app:hunter2@db/prod"
    ) == ("settings.txt:1 (credential assignment)",)


@pytest.mark.parametrize(
    "line",
    [
        "see https://github.com/eyupcodes/repodoctor for details",
        "http://localhost:8080/health",
        "ssh://git@github.com/org/repo.git",
        "https://user@example.com/path",
        "postgres://app:${DB_PASSWORD}@db/prod",
        "postgres://app:$DB_PASSWORD@db/prod",
        "postgres://app:{password}@db/prod",
        "postgres://user:<password>@db/prod",
        "postgres://user:%s@db/prod",
        "postgres://user:%(pw)s@db/prod",
        "postgres://user:password@localhost/db",
        "redis://:changeme@localhost:6379",
        "https://user:xxxxx@example.com",
        "mailto:someone@example.com",
        "time 12:30@home",
    ],
)
def test_urls_without_a_literal_password_are_not_risks(tmp_path, line):
    assert _secret_paths(tmp_path, "settings.txt", line) == ()


def test_marked_url_password_is_not_a_risk(tmp_path):
    line = "DB_URL=postgres://app:hunter2@db/prod  # repodoctor: ignore"

    assert _secret_paths(tmp_path, "settings.txt", line) == ()


@pytest.mark.parametrize(
    "name",
    ["COPYING", "copying.txt", "UNLICENSE", "LICENSE-MIT", "LICENSE-APACHE.md"],
)
def test_conventional_license_names_satisfy_license_check(tmp_path, name):
    (tmp_path / name).write_text("terms", encoding="utf-8")

    checks = evaluate_repository(scan_repository(tmp_path))

    assert checks[1].id == "license"
    assert checks[1].status is CheckStatus.PASS


def _secret_check(root):
    return evaluate_repository(scan_repository(root))[-1]


def test_unignored_env_file_is_a_warning_without_its_content(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / ".gitignore").write_text("*.pyc\n", encoding="utf-8")
    (tmp_path / ".env").write_text("DB_HOST=internal-db\n", encoding="utf-8")

    check = _secret_check(tmp_path)

    assert check.status is CheckStatus.WARNING
    assert check.paths == (".env (environment file not excluded by .gitignore)",)
    assert "internal-db" not in repr(check)


def test_ignored_env_file_is_clean(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / ".env").write_text("DB_HOST=internal-db\n", encoding="utf-8")

    assert _secret_check(tmp_path).status is CheckStatus.PASS


@pytest.mark.parametrize(
    "name",
    [".env.example", ".env.sample", ".env.template", ".env.dist", ".ENV.EXAMPLE"],
)
def test_env_templates_are_not_reported(tmp_path, name):
    make_healthy_repository(tmp_path)
    (tmp_path / ".gitignore").write_text("*.pyc\n", encoding="utf-8")
    (tmp_path / name).write_text("DB_HOST=\n", encoding="utf-8")

    assert _secret_check(tmp_path).status is CheckStatus.PASS


@pytest.mark.parametrize(
    ("rules", "reported"),
    [
        (".env\n", False),
        (".env*\n!.env.example\n", False),
        ("*.env\n.env.*\n", False),
        ("/.env\n", False),
        ("**/.env\n", False),
        ("# .env\n", True),
        (".env\n!.env\n", True),
        ("/other/.env\n", True),
        (".env/\n", True),
        ("", True),
    ],
)
def test_gitignore_rules_decide_whether_env_is_reported(tmp_path, rules, reported):
    make_healthy_repository(tmp_path)
    (tmp_path / ".gitignore").write_text(rules, encoding="utf-8")
    (tmp_path / ".env").write_text("A=1\n", encoding="utf-8")

    status = _secret_check(tmp_path).status

    assert (status is CheckStatus.WARNING) is reported


@pytest.mark.parametrize(
    ("rules", "env_path", "reported"),
    [
        ("secrets/\n", "secrets/.env", False),
        ("secrets\n", "secrets/.env", False),
        ("/secrets/\n", "secrets/nested/.env", False),
        ("**/secrets/\n", "app/secrets/.env", False),
        ("secrets/*\n", "secrets/.env", False),
        ("/secrets/\n", "app/secrets/.env", True),
        ("other/\n", "secrets/.env", True),
        ("secrets/\n!secrets/.env\n", "secrets/.env", False),
        ("secrets/.env\n", "secrets/.env", False),
        ("/.env\n", "api/.env", True),
    ],
)
def test_ignored_parent_directory_excludes_env_file(
    tmp_path, rules, env_path, reported
):
    make_healthy_repository(tmp_path)
    (tmp_path / ".gitignore").write_text(rules, encoding="utf-8")
    target = tmp_path / env_path
    target.parent.mkdir(parents=True)
    target.write_text("A=1\n", encoding="utf-8")

    status = _secret_check(tmp_path).status

    assert (status is CheckStatus.WARNING) is reported


@pytest.mark.parametrize(
    ("rules", "env_path", "reported"),
    [
        ("config/*.env\n", "config/prod.env", False),
        ("config/*.env\n", "config/sub/prod.env", True),
        ("a/**/b.env\n", "a/b.env", False),
        ("a/**/b.env\n", "a/x/y/b.env", False),
        ("a/**/b.env\n", "other/b.env", True),
        ("**/config/prod.env\n", "x/config/prod.env", False),
        ("secrets/**\n", "secrets/a/.env", False),
        ("\\#x.env\n", "#x.env", False),
        (".env.[pl]*\n", ".env.prod", False),
        (".env.[!p]*\n", ".env.prod", True),
        (".env.[]p]*\n", ".env.prod", False),
        (".env.[]x]*\n", ".env.prod", True),
        (".env.[!]x]*\n", ".env.prod", False),
        (".env.[!]p]*\n", ".env.prod", True),
        (".env[[]*\n", ".env", True),
        ("[z-a]*\n", ".env", True),
        ("[z-a]*\n.env\n", ".env", False),
    ],
)
def test_gitignore_globs_follow_git_semantics(tmp_path, rules, env_path, reported):
    make_healthy_repository(tmp_path)
    (tmp_path / ".gitignore").write_text(rules, encoding="utf-8")
    target = tmp_path / env_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("A=1\n", encoding="utf-8")

    status = _secret_check(tmp_path).status

    assert (status is CheckStatus.WARNING) is reported


def test_env_variants_in_subdirectories_follow_their_own_gitignore(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / ".gitignore").write_text("*.pyc\n", encoding="utf-8")
    for package in ("api", "web"):
        (tmp_path / package).mkdir()
        (tmp_path / package / ".env.local").write_text("A=1\n", encoding="utf-8")
    (tmp_path / "web" / "production.env").write_text("A=1\n", encoding="utf-8")
    (tmp_path / "api" / ".gitignore").write_text(".env.*\n", encoding="utf-8")

    check = _secret_check(tmp_path)

    assert check.status is CheckStatus.WARNING
    assert check.paths == (
        "web/.env.local (environment file not excluded by .gitignore)",
        "web/production.env (environment file not excluded by .gitignore)",
    )


def test_secret_findings_still_fail_with_an_unignored_env_file(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / ".gitignore").write_text("*.pyc\n", encoding="utf-8")
    (tmp_path / ".env").write_text("API_KEY=abc123def456\n", encoding="utf-8")

    check = _secret_check(tmp_path)

    assert check.status is CheckStatus.FAIL
    assert check.paths == (".env:1 (credential assignment)",)


@pytest.mark.parametrize(
    "test_file",
    [
        "test_utils.py",
        "pkg/utils_test.py",
        "server_test.go",
        "cmd/api/handler_test.go",
        "src/button.test.tsx",
        "src/api.spec.ts",
        "lib/util.test.mjs",
        "spec_helper_spec.rb",
        "src/FooTest.java",
        "src/BarTests.kt",
    ],
)
def test_tests_check_accepts_conventionally_named_test_files(tmp_path, test_file):
    path = tmp_path / test_file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x\n", encoding="utf-8")

    assert _tests_status(tmp_path) is CheckStatus.PASS


@pytest.mark.parametrize(
    "file_name",
    ["latest.py", "contest.go", "attest.js", "test.py", "button.test", "Test.java"]
    + ["protest.rb", "tests.md", "test_notes.txt", "node_modules/pkg/a.test.js"],
)
def test_tests_check_ignores_lookalike_file_names(tmp_path, file_name):
    path = tmp_path / file_name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x\n", encoding="utf-8")

    assert _tests_status(tmp_path) is CheckStatus.FAIL


def _documents(root):
    return {c.id: c for c in evaluate_repository(scan_repository(root))}


@pytest.mark.parametrize("text", ["", " \n\t\r\n\n"])
def test_empty_readme_and_license_fail(tmp_path, text):
    make_healthy_repository(tmp_path)
    (tmp_path / "README.md").write_text(text, encoding="utf-8")
    (tmp_path / "LICENSE").write_text(text, encoding="utf-8")

    checks = _documents(tmp_path)

    assert checks["readme"].status is CheckStatus.FAIL
    assert checks["readme"].summary == "README file is empty."
    assert checks["readme"].paths == ("README.md",)
    assert checks["license"].status is CheckStatus.FAIL
    assert checks["license"].summary == "License file is empty."
    assert checks["license"].paths == ("LICENSE",)


@pytest.mark.parametrize("text", ["", " \n\t\r\n\n"])
def test_empty_gitignore_fails(tmp_path, text):
    make_healthy_repository(tmp_path)
    (tmp_path / ".gitignore").write_text(text, encoding="utf-8")

    check = _documents(tmp_path)["gitignore"]

    assert check.status is CheckStatus.FAIL
    assert check.summary == ".gitignore file is empty."
    assert check.paths == (".gitignore",)


def test_gitignore_with_only_a_comment_passes(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / ".gitignore").write_text("# nothing yet\n", encoding="utf-8")

    assert _documents(tmp_path)["gitignore"].status is CheckStatus.PASS


def test_one_non_empty_candidate_is_enough(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / "README.md").write_text("", encoding="utf-8")
    (tmp_path / "README.rst").write_text("Project", encoding="utf-8")

    assert _documents(tmp_path)["readme"].status is CheckStatus.PASS


def test_unreadable_readme_still_counts_as_present(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / "README.md").write_bytes(b"\xff\xfe\x00")

    assert _documents(tmp_path)["readme"].status is CheckStatus.PASS


@pytest.mark.parametrize(
    "line",
    [
        '"characters_per_token": 4.937561365867849,',
        "tokens_per_token = 3",
        'tokenizer = Tokenizer(models.WordLevel({"[UNK]": 0}, unk_token="[UNK]"))',
        'pad_token = "<pad>"',
        'eos_token: "</s>"',
        '"tiktoken": "0.14.0",',
        "tiktoken==0.14.0",
        'database_url: str = "sqlite+aiosqlite:///./data/app.db"',
        "DATABASE_URL=sqlite:///app.db",
        "DATABASE_URL=postgres://localhost:5432/app",
        'settings = dict(database_url="sqlite:///./app.db")',
    ],
)
def test_non_secret_token_and_url_names_are_not_risks(tmp_path, line):
    assert _secret_paths(tmp_path, "settings.py", line) == ()


@pytest.mark.parametrize(
    "line",
    [
        "DATABASE_URL=postgres://app:hunter22@db.internal/app",
        'database_url = "postgres://app:hunter22@db.internal/app"',
        "DATABASE_URL=hunter22hunter22",
        "API_TOKEN=abc123xyz789",
        'access_token = "abcd1234efgh"',
        'per_token_secret_token = "abcd1234efgh"',
        "mytiktoken = abcd1234efgh",
    ],
)
def test_real_credentials_near_non_secret_names_are_still_risks(tmp_path, line):
    assert _secret_paths(tmp_path, "settings.py", line) != ()


@pytest.mark.parametrize(
    "line",
    [
        'export OPENAI_API_KEY="sk-..."',
        'export MISTRAL_API_KEY="..."',
        "API_KEY=sk-...",
        'connect(password="…")',
        "openai_api_key: SecretStr | None = Field(default=None)",
        "token: str | bytes | None = None",
        "api_key: Optional[SecretStr] = Field(default=None)",
        "      apiKey: options.apiKey,",
        "    'x-api-key': apiKey,",
        "client = Client(api_key=api_key)",
        "        api_key=api_key,",
        "    apiKey: req.apiKey,  // from the request",
        'self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")',
        "api_key = api_key or default_key",
        'self.password = password or ""',
    ],
)
def test_ellipsis_union_and_passed_references_are_not_risks(tmp_path, line):
    assert _secret_paths(tmp_path, "client.txt", line) == ()


@pytest.mark.parametrize(
    "line",
    [
        "API_KEY=abc123xyz789",
        "password: hunter2",
        'token = "abcd1234efgh"',
        "API_KEY=abc,def123",
        'api_key = "sk-abcdefgh...tail"',
        "password: options.password",
        'password = password or "hunter22"',
    ],
)
def test_literals_near_placeholders_and_references_are_still_risks(tmp_path, line):
    assert _secret_paths(tmp_path, "client.txt", line) != ()


def test_skipped_checks_are_not_evaluated(tmp_path):
    snapshot = scan_repository(tmp_path)

    results = evaluate_repository(snapshot, frozenset({"tests", "ci", "secret-risk"}))

    assert [result.id for result in results] == ["readme", "license", "gitignore"]


def test_unknown_skipped_check_is_rejected(tmp_path):
    snapshot = scan_repository(tmp_path)

    with pytest.raises(ValueError, match="nope"):
        evaluate_repository(snapshot, frozenset({"nope"}))


def test_pgp_private_key_block_is_a_risk(tmp_path):
    content = (
        "-----BEGIN PGP PRIVATE KEY BLOCK-----\nfake\n"
        "-----END PGP PRIVATE KEY BLOCK-----\n"
    )

    assert _secret_paths(tmp_path, "pgp.asc", content) == ("pgp.asc:1 (private key)",)


def test_pgp_public_key_block_is_not_a_risk(tmp_path):
    content = (
        "-----BEGIN PGP PUBLIC KEY BLOCK-----\nfake\n"
        "-----END PGP PUBLIC KEY BLOCK-----\n"
    )

    assert _secret_paths(tmp_path, "pgp.asc", content) == ()


def test_ansible_vault_encrypted_value_is_not_a_risk(tmp_path):
    content = "db_password: !vault |\n  $ANSIBLE_VAULT;1.1;AES256\n  3633\n"

    assert _secret_paths(tmp_path, "vars.yml", content) == ()


def test_literal_password_next_to_a_vault_value_is_still_a_risk(tmp_path):
    content = (
        "db_password: !vault |\n  $ANSIBLE_VAULT;1.1;AES256\n"
        "api_password: hunter22xyz\n"
    )

    assert _secret_paths(tmp_path, "vars.yml", content) == (
        "vars.yml:3 (credential assignment)",
    )


def _secret_repository(tmp_path):
    make_healthy_repository(tmp_path)
    for directory in ("src", "tests/unit"):
        (tmp_path / directory).mkdir(parents=True, exist_ok=True)
    (tmp_path / "tests" / "unit" / "test_client.py").write_text(
        'client = Client(api_key="fixture-value-123")\n', encoding="utf-8"
    )
    return scan_repository(tmp_path)


@pytest.mark.parametrize(
    "pattern", ["tests/**", "tests", "tests/", "test_*.py", "tests/unit/*.py"]
)
def test_exclude_leaves_matching_files_out_of_the_secret_scan(tmp_path, pattern):
    snapshot = _secret_repository(tmp_path)

    assert evaluate_repository(snapshot)[-1].status is CheckStatus.FAIL
    excluded = evaluate_repository(snapshot, exclude=(pattern,))[-1]

    assert excluded.status is CheckStatus.PASS


def test_exclude_does_not_hide_secrets_in_other_files(tmp_path):
    snapshot = _secret_repository(tmp_path)
    (tmp_path / "src" / "client.py").write_text(
        'client = Client(api_key="fixture-value-456")\n', encoding="utf-8"
    )
    snapshot = scan_repository(tmp_path)

    secret_check = evaluate_repository(snapshot, exclude=("tests/**",))[-1]

    assert secret_check.status is CheckStatus.FAIL
    assert secret_check.paths == ("src/client.py:1 (credential assignment)",)


def test_exclude_anchors_a_pattern_with_a_slash_to_the_scanned_directory(tmp_path):
    snapshot = _secret_repository(tmp_path)

    secret_check = evaluate_repository(snapshot, exclude=("unit/*.py",))[-1]

    assert secret_check.status is CheckStatus.FAIL


def test_exclude_also_covers_unignored_environment_files(tmp_path):
    make_healthy_repository(tmp_path)
    (tmp_path / "examples").mkdir()
    (tmp_path / "examples" / "demo.env").write_text("DEBUG=1\n", encoding="utf-8")
    snapshot = scan_repository(tmp_path)

    assert evaluate_repository(snapshot)[-1].status is CheckStatus.WARNING
    assert evaluate_repository(snapshot, exclude=("examples/",))[-1].status is (
        CheckStatus.PASS
    )

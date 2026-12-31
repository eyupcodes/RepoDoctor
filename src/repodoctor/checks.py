import re
from collections.abc import Callable, Sequence
from functools import lru_cache
from pathlib import PurePosixPath

from repodoctor.models import CheckResult, CheckStatus, RepositorySnapshot

_README_NAMES = frozenset({"README", "README.MD", "README.TXT", "README.RST"})
_LICENSE_BASES = ("LICENSE", "LICENCE", "COPYING", "UNLICENSE")
_LICENSE_NAMES = frozenset(
    f"{base}{ext}" for base in _LICENSE_BASES for ext in ("", ".MD", ".TXT")
) | frozenset(
    f"{base}{ext}"
    for base in ("LICENSE-MIT", "LICENSE-APACHE")
    for ext in ("", ".MD", ".TXT")
)


# Root-level configuration files of CI services other than GitHub Actions.
_CI_FILES = frozenset(
    {
        ".gitlab-ci.yml",
        ".circleci/config.yml",
        "azure-pipelines.yml",
        "Jenkinsfile",
        ".travis.yml",
        "bitbucket-pipelines.yml",
    }
)


def _has_ci(snapshot: RepositorySnapshot) -> bool:
    return any(
        path in _CI_FILES
        or (
            path.rpartition("/")[0] == ".github/workflows"
            and path.lower().endswith((".yml", ".yaml"))
        )
        for path in snapshot.files
    )


_ROOT_TEST_DIRECTORIES = frozenset({"tests", "test", "__tests__", "spec", "specs"})
# Names accepted at any depth; plain ``test`` is too often a fixture folder.
_NESTED_TEST_DIRECTORIES = frozenset({"tests", "__tests__"})


# Conventionally named test files for layouts without a test directory: Go and
# JS/TS keep tests next to the code, small Python projects use flat files.
_TEST_FILE_NAME = re.compile(
    r"""^(?:
        test_.+\.py | .+_test\.py | .+_test\.go | .+_spec\.rb | .+_test\.rb
        | .+\.(?:test|spec)\.(?:[cm]?[jt]sx?)
        | .+Tests?\.(?:java|kt)
    )$""",
    re.VERBOSE,
)


def _has_tests(snapshot: RepositorySnapshot) -> bool:
    return any(
        path in _ROOT_TEST_DIRECTORIES
        or path.rpartition("/")[2] in _NESTED_TEST_DIRECTORIES
        for path in snapshot.directories
    ) or any(_TEST_FILE_NAME.match(path.rpartition("/")[2]) for path in snapshot.files)


def _is_readme(path: str) -> bool:
    if "/" in path:
        return False
    return path.upper() in _README_NAMES


def _is_license(path: str) -> bool:
    if "/" in path:
        return False
    return path.upper() in _LICENSE_NAMES


STRUCTURAL_CHECKS = (
    (
        "readme",
        "README file",
        lambda snapshot: any(_is_readme(p) for p in snapshot.files),
    ),
    (
        "license",
        "license file",
        lambda snapshot: any(_is_license(p) for p in snapshot.files),
    ),
    ("gitignore", ".gitignore file", lambda snapshot: ".gitignore" in snapshot.files),
    (
        "tests",
        "test directory",
        _has_tests,
    ),
    (
        "ci",
        "CI workflow",
        _has_ci,
    ),
)
# Match assignments like KEY=VALUE, KEY: VALUE, optionally prefixed with `export`,
# where KEY contains a high-signal secret indicator (``API_KEY`` and ``apiKey``
# alike). Broadened from the original narrow list to cover GITHUB_TOKEN,
# AWS_SECRET_ACCESS_KEY, CLIENT_SECRET, SECRET_KEY (Django/Flask), etc.
# The key may be quoted, as in JSON or a Python dict literal (``"api_key": "..."``),
# including a single-line object that opens with ``{`` or a YAML list item
# (``- KEY=v``). A declaration may start with modifiers (``const``, ``final``,
# ``private static``...), a ``String`` type or a PHP ``$``, and the key may carry a
# type annotation (``password: str = "..."``); ``ENV``/``ARG`` cover Dockerfiles.
CREDENTIAL_PATTERN = re.compile(
    r"^\s*(?:-\s+)?(?:\{\s*|(?:(?:export|const|let|var|val|final|static|private|public|protected|readonly|ENV|ARG)\s+)*(?:(?:String|string|str)\s+)?)"
    r"\$?[\"']?[A-Z0-9_.-]*?(?:API[_-]?KEY|SECRET[_-]?KEY(?:_BASE)?|SECRET|TOKEN|PASSWORD|PASSWD|ACCESS[_-]?KEY|PRIVATE[_-]?KEY|DATABASE_URL)\b[\"']?"
    r"(?:\s*:\s*[A-Za-z_][\w.]*(?:\[[\w., ]*\])?"
    r"(?:\s*\|\s*[A-Za-z_][\w.]*(?:\[[\w., ]*\])?)*(?=\s*=))?"
    r"\s*[:=]\s*(?:[fFrRbBuU]{0,2}[\"'])?([^\"'\s#;]+)",
    re.IGNORECASE,
)
# A secret-named key with a quoted literal value anywhere on a line: keyword arguments
# (``connect(password="...")``) and dict/object entries (``{"token": "..."}``). The
# value must be quoted and at least four characters, which keeps comparisons
# (``token == "x"``) and prompts (``getpass("password: ")``) out.
INLINE_CREDENTIAL_PATTERN = re.compile(
    r"(?<![\w.$-])[\"']?[A-Z0-9_.-]*?(?:API[_-]?KEY|SECRET[_-]?KEY(?:_BASE)?|SECRET|TOKEN|PASSWORD|PASSWD|ACCESS[_-]?KEY|PRIVATE[_-]?KEY|DATABASE_URL)\b[\"']?"
    r"\s*[:=]\s*[fFrRbBuU]{0,2}[\"']([^\"'\s#;]{4,})",
    re.IGNORECASE,
)
PRIVATE_KEY_PATTERN = re.compile(
    r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY(?: BLOCK)?-----"
)
# Provider token formats distinctive enough to flag wherever they appear on a line.
KNOWN_TOKEN_PATTERN = re.compile(
    r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"
    r"|\bgithub_pat_[A-Za-z0-9_]{50,}\b"
    r"|\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"
    r"|\bxox[abprs]-[A-Za-z0-9-]{10,}"
    r"|\b[sr]k_live_[A-Za-z0-9]{16,}\b"
    r"|\bAIza[0-9A-Za-z_-]{35}\b"
    r"|\bsk-(?:ant-)?[A-Za-z0-9_-]{32,}"
    r"|\bhf_[A-Za-z0-9]{34,}\b"
    r"|\bnpm_[A-Za-z0-9]{36}\b"
    r"|\bglpat-[A-Za-z0-9_-]{20,}"
    r"|\bpypi-AgEIcHlwaS5vcmc[A-Za-z0-9_-]{50,}"
    r"|\bSG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}\b"
    r"|\bgsk_[A-Za-z0-9]{40,}\b"
    r"|\bdo[por]_v1_[a-f0-9]{64}\b"
    r"|\bshp(?:at|ca|pa)_[a-f0-9]{32}\b"
    r"|\bdckr_pat_[A-Za-z0-9_-]{20,}"
    r"|\bSK[0-9a-f]{32}\b"
    r"|\bkey-[0-9a-f]{32}\b"
    r"|\bxai-[A-Za-z0-9]{80}\b"
    r"|\bglsa_[A-Za-z0-9]{32}_[a-f0-9]{8}\b"
    r"|\bpplx-[A-Za-z0-9]{48}\b"
    r"|\bGOCSPX-[A-Za-z0-9_-]{28}(?![A-Za-z0-9_-])"
    r"|\bAGE-SECRET-KEY-1[QPZRY9X8GF2TVDW0S3JN54KHCE6MUA7L]{58}\b"
    r"|\b[0-9]{8,10}:AA[A-Za-z0-9_-]{33}\b"
    r"|\blin_api_[A-Za-z0-9]{40}\b"
    r"|\br8_[A-Za-z0-9]{37}\b"
    r"|\bdapi[0-9a-f]{32}\b"
    r"|\bntn_[A-Za-z0-9]{40,}\b"
    r"|\bPMAK-[0-9a-f]{24}-[0-9a-f]{34}\b"
    r"|\bwhsec_[A-Za-z0-9]{32,}\b"
    r"|\bfigd_[A-Za-z0-9_-]{40,}"
    # Webhook URLs: only the secret part is matched, so the placeholder check sees
    # ``T00000000/B00000000/XXXX`` and not the host name.
    r"|(?<=hooks\.slack\.com/services/)T[A-Z0-9]{8,}/B[A-Z0-9]{8,}/[A-Za-z0-9]{24}\b"
    r"|(?:(?<=discord\.com/api/webhooks/)|(?<=discordapp\.com/api/webhooks/))"
    r"[0-9]{17,20}/[A-Za-z0-9_-]{60,}"
)
# A literal bearer token (``Authorization: Bearer <token>``). Templates (``${T}``,
# ``{token}``, ``<token>``) fall outside the character class; requiring a digit keeps
# plain words and identifiers out.
BEARER_PATTERN = re.compile(
    r"\bBearer\s+((?=[A-Za-z0-9._~+/=-]*\d)[A-Za-z0-9._~+/=-]{20,})"
)
BEARER_PLACEHOLDER = re.compile(r"^(?:your|example|changeme|token|xxx)", re.IGNORECASE)
# ``scheme://[user]:password@host`` with a literal password. The password may not
# contain ``/``, ``@`` or whitespace; ``user@host`` and ``host:port`` never match.
URL_PASSWORD_PATTERN = re.compile(
    r"\b[a-z][a-z0-9+.-]*://[^\s:/@]*:([^\s:/@]+)@", re.IGNORECASE
)
# Passwords in URLs that are templates (``${PW}``, ``$PW``, ``{pw}``, ``<pw>``,
# ``%s``, ``%(pw)s``) or the usual dummy words used in documentation.
URL_PASSWORD_PLACEHOLDER = re.compile(
    r"^(?:[$<{%].*|(?:password|passwd|pass|pwd|secret|changeme|example|x+|\*+)"
    r"|your[_-].*)$",
    re.IGNORECASE,
)
# A line carrying this marker (usually in a comment) was reviewed and is skipped.
IGNORE_MARKER = "repodoctor: ignore"
# Template expressions (``${{ secrets.X }}``, ``{{ vault_x }}``) and command
# substitutions (``$(cat file)``, backticks) compute the value instead of containing it.
PLACEHOLDERS = re.compile(
    r"^(?:example|changeme|placeholder|your[_-].*|<.*>|\$\{?\w+\}?"
    r"|\$?\{\{.*|\$\(.*|`.*"
    r"|\{\w*\}|%s|%\(\w+\)s|\*{3,}|x{3,}|[\w-]*(?:\.{3}|…))$",
    re.IGNORECASE,
)


# Unquoted right-hand sides that reference a secret instead of containing one:
# GitHub Actions expressions, calls and subscripts (``os.getenv(``, ``os.environ[``),
# ``process.env.X``, PHP/shell variables (``$_ENV[...]``), ``await``/``new`` and
# similar computed values, null/boolean literals and bare type annotations
# (``token: str = None``). Dotted attribute chains such as ``self.token`` or
# ``args.password`` count as references after ``=`` only (see ``_is_reference``);
# in YAML ``key: a.b.c`` can be a real value.
REFERENCE_VALUE = re.compile(
    r"!vault\b|\$\{\{|(?:process|import\.meta)\.env\.|(?:await|new|function|lambda)\b|\$[A-Za-z_]|[A-Za-z_][\w.]*\s*[(\[]|(?:none|null|nil|true|false|str|int|bool|bytes)\b",
    re.IGNORECASE,
)


# Keys that end in ``token`` but hold no secret: token counts (``characters_per_token``)
# and tokenizer special tokens (``unk_token``, ``pad_token``...), plus the
# ``tiktoken`` package name (``tiktoken==0.14.0``).
NON_SECRET_KEY = re.compile(
    r"(?:(?:per|unk|pad|eos|bos|sep|cls|mask)[_-]|(?<![A-Za-z0-9])tik)token"
    r"[\"']?\s*[:=]\s*$",
    re.IGNORECASE,
)
# A URL without ``user:password@`` carries no credential (``sqlite:///app.db``).
CREDENTIAL_FREE_URL = re.compile(r"^[a-z][a-z0-9+.-]*://[^@]*$", re.IGNORECASE)


def _is_non_secret(line: str, match: re.Match[str]) -> bool:
    """True for secret-looking keys that cannot hold a secret (see above)."""
    start = match.start(1)
    prefix = line[match.start() : start].rstrip("\"'fFrRbBuU")
    if NON_SECRET_KEY.search(prefix):
        return True
    return (
        "database_url" in prefix.lower()
        and CREDENTIAL_FREE_URL.match(match.group(1)) is not None
    )


ATTRIBUTE_CHAIN = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+(?![\w.])")
# An identifier or attribute chain that ends an argument or object property
# (``apiKey: options.apiKey,``, ``api_key=api_key)``) is code, not a literal. So is
# a fallback chain (``api_key or os.getenv(...)``) unless it ends in a quoted,
# non-empty literal (``password or "hunter22"``).
PASSED_REFERENCE = re.compile(
    r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*"
    r"(?=[,)]+\s*(?:$|#|//)|\s+or\s+(?:[\"']{2}|(?![\"'])))"
)


def _is_reference(line: str, credential: re.Match[str]) -> bool:
    """True when the assigned value is a code/config reference rather than a literal."""
    start = credential.start(1)
    if start > 0 and line[start - 1] in "\"'":
        return False
    if REFERENCE_VALUE.match(line, start) is not None:
        return True
    if PASSED_REFERENCE.match(line, start) is not None:
        return True
    return "=" in line[:start] and ATTRIBUTE_CHAIN.match(line, start) is not None


def _is_placeholder_token(token: str) -> bool:
    """Treat tokens with almost no character variety (``ghp_xxxx...``) as examples."""
    return len(set(token)) < 10


# Environment files are named ``.env``, ``.env.<name>`` or ``<name>.env``; the
# suffixes below mark committed templates that hold no real values.
_ENV_TEMPLATE_SUFFIXES = frozenset(
    {"example", "sample", "template", "dist", "defaults"}
)


def _is_env_file(name: str) -> bool:
    lowered = name.lower()
    if lowered == ".env" or (lowered.endswith(".env") and len(lowered) > 4):
        return True
    return (
        lowered.startswith(".env.")
        and lowered.rpartition(".")[2] not in _ENV_TEMPLATE_SUFFIXES
    )


def _class_end(pattern: str, start: int) -> int:
    """Index of the ``]`` closing the ``[`` at ``start``, or -1 if it never closes.

    As in git, a ``!``/``^`` right after ``[`` negates the class and a ``]`` that
    comes first in the class is a literal member.
    """
    i = start + 1
    if i < len(pattern) and pattern[i] in "!^":
        i += 1
    return pattern.find("]", i + 1)


@lru_cache(maxsize=256)
def _glob_regex(pattern: str) -> re.Pattern[str]:
    """Compile one ``.gitignore`` glob with git's rules.

    ``*`` and ``?`` stay inside one path segment, ``**/`` matches zero or more
    directories, a trailing ``/**`` matches everything inside, ``[...]`` is a
    character class and a backslash escapes the next character.
    """
    out: list[str] = []
    i = 0
    while i < len(pattern):
        char = pattern[i]
        if pattern.startswith("**/", i) and (i == 0 or pattern[i - 1] == "/"):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("/**", i) and i + 3 == len(pattern):
            out.append("/.+")
            i += 3
        elif char == "*":
            while i < len(pattern) and pattern[i] == "*":
                i += 1
            out.append("[^/]*")
        elif char == "?":
            out.append("[^/]")
            i += 1
        elif char == "\\" and i + 1 < len(pattern):
            out.append(re.escape(pattern[i + 1]))
            i += 2
        elif char == "[" and (end := _class_end(pattern, i)) != -1:
            body = pattern[i + 1 : end].replace("\\", "\\\\").replace("[", "\\[")
            if body[0] in "!^":
                body = "^" + body[1:]
            out.append(f"[{body}]")
            i = end + 1
        else:
            out.append(re.escape(char))
            i += 1
    try:
        return re.compile("".join(out))
    except re.error:
        # git treats a class it cannot make sense of (``[z-a]``) as matching nothing.
        return re.compile(r"(?!)")


def _gitignore_matches(pattern: str, relative: str, is_dir: bool = False) -> bool:
    """Whether one ``.gitignore`` pattern matches ``relative`` (a posix path).

    ``is_dir`` says ``relative`` names a directory; a pattern with a trailing
    slash only ever matches directories.
    """
    pattern = pattern.rstrip()
    if pattern.endswith("/"):
        if not is_dir:
            return False
        pattern = pattern.rstrip("/")
    anchored = "/" in pattern  # a leading slash anchors the rule too
    pattern = pattern.lstrip("/")
    target = relative if anchored else PurePosixPath(relative).name
    return bool(pattern) and _glob_regex(pattern).fullmatch(target) is not None


def _ignore_state(
    rules: dict[str, tuple[str, ...]], parts: tuple[str, ...], is_dir: bool
) -> bool:
    """Apply each ``.gitignore`` on the way down to ``parts``; the last match wins."""
    ignored = False
    for depth in range(len(parts)):
        directory = "/".join(parts[:depth])
        gitignore = f"{directory}/.gitignore" if directory else ".gitignore"
        relative = "/".join(parts[depth:])
        for line in rules.get(gitignore, ()):
            rule = line.strip()
            if not rule or rule.startswith("#"):
                continue
            negated = rule.startswith("!")
            if _gitignore_matches(rule[1:] if negated else rule, relative, is_dir):
                ignored = not negated
    return ignored


def _is_gitignored(snapshot: RepositorySnapshot, path: str) -> bool:
    """Approximate git: each ``.gitignore`` on the way down, last matching rule wins.

    Like git, a file inside an ignored directory stays ignored even when a later
    rule would re-include it.
    """
    rules = {content.path: content.lines for content in snapshot.contents}
    parts = PurePosixPath(path).parts
    return any(
        _ignore_state(rules, parts[:depth], is_dir=True)
        for depth in range(1, len(parts))
    ) or _ignore_state(rules, parts, is_dir=False)


def _unignored_env_files(
    snapshot: RepositorySnapshot, exclude: Sequence[str] = ()
) -> tuple[str, ...]:
    return tuple(
        f"{path} (environment file not excluded by .gitignore)"
        for path in snapshot.files
        if _is_env_file(PurePosixPath(path).name)
        and not _is_excluded(path, exclude)
        and not _is_gitignored(snapshot, path)
    )


def _is_gitignore(path: str) -> bool:
    return path == ".gitignore"


_DOCUMENT_CHECKS = {
    "readme": _is_readme,
    "license": _is_license,
    "gitignore": _is_gitignore,
}


def _blank_documents(
    snapshot: RepositorySnapshot, matches: Callable[[str], bool]
) -> tuple[str, ...]:
    """Return the matching files if every one was read and holds only whitespace.

    A file that could not be read (too large, binary, unreadable) is not known to
    be blank, and one non-blank candidate is enough to count as documented.
    """
    candidates = [path for path in snapshot.files if matches(path)]
    lines_by_path = {content.path: content.lines for content in snapshot.contents}
    if candidates and all(
        path in lines_by_path and not any(line.strip() for line in lines_by_path[path])
        for path in candidates
    ):
        return tuple(candidates)
    return ()


def _structural_results(snapshot: RepositorySnapshot) -> tuple[CheckResult, ...]:
    results = []
    for identifier, label, predicate in STRUCTURAL_CHECKS:
        is_present = predicate(snapshot)
        blank = (
            _blank_documents(snapshot, _DOCUMENT_CHECKS[identifier])
            if is_present and identifier in _DOCUMENT_CHECKS
            else ()
        )
        if blank:
            results.append(
                CheckResult(
                    id=identifier,
                    status=CheckStatus.FAIL,
                    summary=f"{label[0].upper()}{label[1:]} is empty.",
                    paths=blank,
                )
            )
            continue
        results.append(
            CheckResult(
                id=identifier,
                status=CheckStatus.PASS if is_present else CheckStatus.FAIL,
                summary=f"Found {label}." if is_present else f"Missing {label}.",
            )
        )
    return tuple(results)


def _is_excluded(path: str, patterns: Sequence[str]) -> bool:
    """Whether ``path`` or one of its parent directories matches an exclude glob.

    Globs use ``.gitignore`` syntax: a pattern with a slash is anchored to the
    scanned directory, one without matches a name at any depth.
    """
    if not patterns:
        return False
    parts = PurePosixPath(path).parts
    candidates = [("/".join(parts[:depth]), True) for depth in range(1, len(parts))]
    candidates.append((path, False))
    return any(
        _gitignore_matches(pattern, relative, is_dir)
        for pattern in patterns
        for relative, is_dir in candidates
    )


def _secret_result(
    snapshot: RepositorySnapshot, exclude: Sequence[str] = ()
) -> CheckResult:
    findings: set[tuple[str, int, str]] = set()
    for content in snapshot.contents:
        if _is_excluded(content.path, exclude):
            continue
        for line_number, line in enumerate(content.lines, start=1):
            if IGNORE_MARKER in line:
                continue
            private_key = PRIVATE_KEY_PATTERN.search(line)
            known_token = next(
                (
                    m
                    for m in KNOWN_TOKEN_PATTERN.finditer(line)
                    if not _is_placeholder_token(m.group())
                ),
                None,
            )
            bearer = next(
                (
                    m
                    for m in BEARER_PATTERN.finditer(line)
                    if not BEARER_PLACEHOLDER.match(m.group(1))
                    and not _is_placeholder_token(m.group(1))
                ),
                None,
            )
            credential = CREDENTIAL_PATTERN.search(line)
            inline_credential = next(
                (
                    m
                    for m in INLINE_CREDENTIAL_PATTERN.finditer(line)
                    if not PLACEHOLDERS.match(m.group(1))
                    and not _is_non_secret(line, m)
                ),
                None,
            )
            url_password = next(
                (
                    m
                    for m in URL_PASSWORD_PATTERN.finditer(line)
                    if not URL_PASSWORD_PLACEHOLDER.match(m.group(1))
                ),
                None,
            )
            if private_key:
                findings.add((content.path, line_number, "private key"))
            elif known_token:
                findings.add((content.path, line_number, "known token format"))
            elif bearer:
                findings.add((content.path, line_number, "bearer token"))
            elif inline_credential or (
                credential
                and not PLACEHOLDERS.match(credential.group(1))
                and not _is_reference(line, credential)
                and not _is_non_secret(line, credential)
            ):
                findings.add((content.path, line_number, "credential assignment"))
            elif url_password:
                findings.add((content.path, line_number, "url credential"))

    if findings:
        return CheckResult(
            id="secret-risk",
            status=CheckStatus.FAIL,
            summary=f"Found {len(findings)} potential secret risk(s).",
            paths=tuple(
                f"{path}:{line_number} ({kind})"
                for path, line_number, kind in sorted(findings)
            ),
        )
    unignored_env = _unignored_env_files(snapshot, exclude)
    if unignored_env:
        return CheckResult(
            id="secret-risk",
            status=CheckStatus.WARNING,
            summary="Environment files are not excluded by .gitignore.",
            paths=(*unignored_env, *snapshot.diagnostics),
        )
    if snapshot.diagnostics:
        return CheckResult(
            id="secret-risk",
            status=CheckStatus.WARNING,
            summary="Some files could not be inspected.",
            paths=snapshot.diagnostics,
        )
    return CheckResult(
        id="secret-risk", status=CheckStatus.PASS, summary="No secret risks found."
    )


SECRET_CHECK_ID = "secret-risk"
CHECK_IDS = (*(identifier for identifier, _, _ in STRUCTURAL_CHECKS), SECRET_CHECK_ID)


def evaluate_repository(
    snapshot: RepositorySnapshot,
    skip: frozenset[str] = frozenset(),
    exclude: Sequence[str] = (),
) -> tuple[CheckResult, ...]:
    """Run every check except the ids in ``skip``.

    Files matching a glob in ``exclude`` are not read by ``secret-risk``.
    """
    unknown = skip.difference(CHECK_IDS)
    if unknown:
        raise ValueError(f"Unknown check id(s): {', '.join(sorted(unknown))}")
    results = (*_structural_results(snapshot), _secret_result(snapshot, exclude))
    return tuple(result for result in results if result.id not in skip)

#!/usr/bin/env python3
"""Privacy guard for AIRIX: blocks personal data in files, commit messages and history.

Commands
  files [PATH ...]           check tracked files (all of them when no path is given)
  staged                     check the staged version of every added or changed file
  commit-msg FILE            check a commit message (git commit-msg hook)
  pre-push REMOTE URL        check every outgoing commit and tag (git pre-push hook, stdin)
  commits --from A --to B    check a commit range (CI); --allow-bots accepts GitHub bot commits
  add-value                  add personal values to the local denylist as keyed fingerprints
                             (prompts without echo; nothing is printed or stored in plain text)

File rules: absolute home paths, email addresses other than the allowed noreply addresses,
machine host names and device names, environment files, local-only files, database files,
files over 1 MB, screenshot file names and image or PDF metadata.
Commit rules: allowed identities only, +0000 offsets, no co-author trailers, no attribution
or session lines, Conventional Commit subjects of at most 72 characters.

Optional local denylist: ``.privacy-denylist.local`` at the repository root (git-ignored,
never committed, never read in CI). ``#`` starts a comment. A line ``re: <regex>`` is a
case-insensitive pattern. A line ``hmac:<hex>`` is the fingerprint of a personal value:
the HMAC-SHA256 of its normalised form (lower case, trimmed, single spaces; phone numbers as
digits, with +91 and 0-prefixed variants) under a random 32-byte key. The key is kept on one
``key:<hex>`` line in the same file; ``add-value`` creates it on first use. Add values with
``add-value``. Every text, path, commit message and identity is split into candidate tokens
(emails, host and dotted names, words, digit runs, path segments and runs of 2-6 words),
which are normalised, keyed, hashed and compared with the fingerprints. Output never shows a
value, a fingerprint or the key.

Runs on Python 3.9 or later with the standard library only.
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
import hmac
import re
import secrets
import subprocess
import sys
from pathlib import Path, PurePosixPath

OWNER = ("Kabir Sinha", "222482936+kabir-sinha@users.noreply.github.com")
# Kabir Sinha is the only allowed identity (author, committer, tagger). Bots need --allow-bots.
CONTRIBUTORS: tuple[tuple[str, str], ...] = ()
ALLOWED_EMAILS = {OWNER[1].lower()} | {email.lower() for _, email in CONTRIBUTORS}
HANDLE = OWNER[1].split("+", 1)[1].split("@", 1)[0]
UTC_OFFSET = "+0000"
ZERO_SHA = "0" * 40

DENYLIST_FILE = ".privacy-denylist.local"
PATTERN_PREFIX = "re:"
FINGERPRINT_PREFIX = "hmac:"
FINGERPRINT_RE = re.compile(r"^hmac:[0-9a-f]{64}$")
KEY_PREFIX = "key:"
KEY_RE = re.compile(r"^key:\s*([0-9a-f]{64})$")
KEY_BYTES = 32
MAX_RUN_WORDS = 6
WORD_RE = re.compile(r"[a-z0-9]+")
DOTTED_RE = re.compile(r"[a-z0-9_-]+(?:\.[a-z0-9_-]+)+")
ANY_EMAIL_RE = re.compile(r"[a-z0-9._%+-]+@[a-z0-9.-]+")
DIGIT_RUN_RE = re.compile(r"\+?\d[\d\s().-]{4,}\d")
SEGMENT_SPLIT_RE = re.compile(r"[\s/\\?&=#:;,'\"()<>\[\]{}|*!]+")
PHONE_VALUE_RE = re.compile(r"^\+?[\d\s().-]+$")

MAX_BYTES = 1_000_000
# Third-party source data that is larger than 1 MB by nature (ODbL, see NOTICE).
# backend/fares_cleaned.csv: generated demonstration data, the audited quote database.
# backend/fares_scraped.csv: quotes collected from the bundled booking site.
LARGE_FILE_ALLOW = frozenset({
    "backend/dgca_data/city_traffic.csv", "backend/fares_cleaned.csv", "backend/fares_scraped.csv",
})
# Lockfiles hold package names and hashes: local patterns would only raise false alarms.
PATTERN_EXEMPT = frozenset({"frontend/package-lock.json"})

# Built from pieces so this file does not trip its own rules.
MAC_HOME = "/" + "Users/"
MAC_HOME_BYTES = tuple(MAC_HOME.encode(enc) for enc in ("utf-8", "utf-16-le", "utf-16-be"))
LINE_RULES = (
    ("Linux home path", re.compile(r"(?<![\w.-])/" + r"home/[a-z_][a-z0-9_-]*")),
    ("Windows home path", re.compile(r"\b[A-Za-z]:\\+" + r"Users\\+[^\\\s]+", re.IGNORECASE)),
    (
        "machine host name (.local)",
        re.compile(r"(?<![\w./@-])[A-Za-z0-9][A-Za-z0-9-]*\.local\b(?![\w.-])"),
    ),
    (
        "device name",
        re.compile(r"\b(?:" + "|".join(("[\\w-]*mac" + "book[\\w-]*", "i" + "mac", "mac" + "-?mini",
                                               "mac" + "-?studio")) + r")\b", re.IGNORECASE),
    ),
    ("chip name", re.compile(r"\bApple\s+M\d\b")),
)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
ALLOWED_EMAIL_PATTERNS = (
    re.compile(r"^[\w.+-]+@example\.(?:com|org|net)$", re.IGNORECASE),
    re.compile(r"^\d+\+[\w-]+\[bot\]@users\.noreply\.github\.com$"),
    re.compile(r"^noreply@github\.com$"),
)
BOT_EMAIL_RE = re.compile(r"^\d+\+[\w-]+\[bot\]@users\.noreply\.github\.com$")
GITHUB_COMMITTER = ("GitHub", "noreply@github.com")

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".heif", ".tif", ".tiff",
                  ".bmp", ".ico"}
SCREENSHOT_NAME_RE = re.compile(r"^(?:screenshot|screen shot|cleanshot|simulator screen)",
                                re.IGNORECASE)
STORE_SUFFIXES = {".db", ".sqlite", ".sqlite3", ".journal"}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_METADATA_CHUNKS = {"tEXt", "iTXt", "zTXt", "eXIf", "tIME", "caBX", "iCCP"}
WEBP_METADATA_CHUNKS = {"EXIF", "XMP ", "ICCP"}
JPEG_METADATA_MARKERS = (b"Exif\x00\x00", b"http://ns.adobe.com/xap/", b"ICC_PROFILE\x00")
PDF_INFO_KEYS = (b"/Author", b"/Creator", b"/Producer", b"/CreationDate", b"/ModDate", b"/Title")

CO_AUTHOR_RE = re.compile(r"^\s*co-authored-by\s*:", re.IGNORECASE)
GENERATED_RE = re.compile(r"\bgenerated\s+(?:with|by)\b", re.IGNORECASE)
SESSION_TRAILER_RE = re.compile(r"^\s*[\w-]*session[\w-]*\s*:", re.IGNORECASE)
SESSION_URL_RE = re.compile(r"https?://\S*session", re.IGNORECASE)
COMMIT_TYPES = ("build", "chore", "ci", "docs", "feat", "fix", "perf", "refactor", "revert",
                "style", "test")
SUBJECT_RE = re.compile(r"^(?:" + "|".join(COMMIT_TYPES) + r")(?:\([a-z0-9._/-]+\))?!?: \S")
MAX_SUBJECT = 72


# ---------------------------------------------------------------- masking and git
def mask(value: str) -> str:
    return " ".join(word[:1] + "****" for word in value.split()) or "****"


def mask_email(address: str) -> str:
    local, _, domain = address.partition("@")
    if address.lower() in ALLOWED_EMAILS or any(p.match(address) for p in ALLOWED_EMAIL_PATTERNS):
        return address
    first = domain.split(".", 1)
    rest = "." + first[1] if len(first) > 1 else ""
    return f"{local[:1]}***@{first[0][:1]}***{rest}"


def git(*args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", *args], input=data, capture_output=True, check=True).stdout


def repo_root() -> Path:
    return Path(git("rev-parse", "--show-toplevel").decode().strip())


# ---------------------------------------------------------------- local denylist
def normalise(value: str) -> str:
    return " ".join(value.lower().split())


# The fingerprint key. load_denylist() sets it from the "key:" line; until then (and for a
# denylist without fingerprints) a random per-process key is used, so plain values can still
# be compared in memory. It is never printed.
_key: bytes = secrets.token_bytes(KEY_BYTES)


def fingerprint(form: str) -> str:
    digest = hmac.new(_key, form.encode("utf-8"), hashlib.sha256).hexdigest()
    return FINGERPRINT_PREFIX + digest


def value_forms(value: str) -> set[str]:
    """Normalised forms of one personal value: as written, as words, and phone variants."""
    forms = {normalise(value), " ".join(WORD_RE.findall(value.lower()))}
    digits = re.sub(r"\D", "", value)
    if PHONE_VALUE_RE.match(value.strip()) and 10 <= len(digits) <= 13:
        national = digits[-10:]
        forms |= {national, "91" + national, "0" + national}
    return {form for form in forms if form}


def read_key(path: Path) -> bytes | None:
    """The key from the "key:" line, or None. Exits on a malformed or repeated key line."""
    if not path.is_file():
        return None
    found = None
    for number, raw in enumerate(path.read_text("utf-8").splitlines(), start=1):
        entry = raw.split("#", 1)[0].strip()
        if not entry.startswith(KEY_PREFIX):
            continue
        match = KEY_RE.match(entry)
        if not match:
            raise SystemExit(f"privacy-guard: {DENYLIST_FILE} line {number} is not a valid key")
        if found is not None:
            raise SystemExit(f"privacy-guard: {DENYLIST_FILE} line {number} is a second key")
        found = bytes.fromhex(match.group(1))
    return found


def load_denylist(root: Path) -> tuple[str, ...]:
    """Patterns ("re: ...") and fingerprints ("hmac:..."). Plain values are fingerprinted
    in memory, with a warning that names the line only. The key is never returned."""
    global _key
    path = root / DENYLIST_FILE
    if not path.is_file():
        return ()
    key = read_key(path)
    if key is not None:
        _key = key
    entries = []
    for number, raw in enumerate(path.read_text("utf-8").splitlines(), start=1):
        entry = raw.split("#", 1)[0].strip()
        if not entry or entry.startswith(KEY_PREFIX):
            continue
        if entry.startswith("sha256:"):
            raise SystemExit(f"privacy-guard: {DENYLIST_FILE} line {number} is an unkeyed "
                             f"fingerprint; remove it and add the value again with 'add-value'")
        if entry.startswith(PATTERN_PREFIX):
            try:
                re.compile(entry[len(PATTERN_PREFIX):].strip(), re.IGNORECASE)
            except re.error as exc:  # a typo must never silently disable a check
                raise SystemExit(f"privacy-guard: {DENYLIST_FILE} line {number} "
                                 f"is not a valid regex") from exc
            entries.append(entry)
        elif entry.startswith(FINGERPRINT_PREFIX):
            if not FINGERPRINT_RE.match(entry):
                raise SystemExit(f"privacy-guard: {DENYLIST_FILE} line {number} "
                                 f"is not a valid fingerprint")
            if key is None:
                raise SystemExit(f"privacy-guard: {DENYLIST_FILE} has fingerprints "
                                 f"but no key line")
            entries.append(entry)
        else:
            print(f"privacy-guard: {DENYLIST_FILE} line {number} is a plain value; "
                  f"replace it with 'add-value'", file=sys.stderr)
            entries.extend(fingerprint(form) for form in value_forms(entry))
    return tuple(dict.fromkeys(entries))


def label(value: str, values: tuple[str, ...]) -> str:
    if value.startswith(PATTERN_PREFIX):
        patterns = [v for v in values if v.startswith(PATTERN_PREFIX)]
        return f"local pattern #{patterns.index(value) + 1}"
    return "local denylist value (fingerprint match)"


def candidate_forms(text: str) -> set[str]:
    """Normalised candidate tokens of a text, to compare with the fingerprints."""
    lowered = text.lower()
    found = set(ANY_EMAIL_RE.findall(lowered)) | set(DOTTED_RE.findall(lowered))
    found |= {segment for segment in SEGMENT_SPLIT_RE.split(lowered) if segment}
    for line in lowered.splitlines():
        found.add(normalise(line))
        words = WORD_RE.findall(line)
        found.update(words)
        for size in range(2, MAX_RUN_WORDS + 1):
            for start in range(len(words) - size + 1):
                found.add(" ".join(words[start:start + size]))
    for run in DIGIT_RUN_RE.findall(lowered):
        digits = re.sub(r"\D", "", run)
        found |= {digits, digits[-10:], digits[-11:], digits[-12:]}
    return found


def denied(text: str, values: tuple[str, ...], patterns: bool = True) -> list[str]:
    if not values:
        return []
    cleaned = re.sub(re.escape(HANDLE), " ", text, flags=re.IGNORECASE)
    hits = []
    if patterns:
        for value in values:
            if value.startswith(PATTERN_PREFIX) and re.search(
                    value[len(PATTERN_PREFIX):].strip(), cleaned, re.IGNORECASE):
                hits.append(value)
    prints = {v for v in values if v.startswith(FINGERPRINT_PREFIX)}
    if prints:
        matched = {fingerprint(form) for form in candidate_forms(cleaned)} & prints
        hits.extend(sorted(matched))
    return hits


def ensure_key(path: Path) -> None:
    """Creates the key line (a random 32-byte key) if the denylist has none. Never prints it."""
    if read_key(path) is not None:
        return
    text = path.read_text("utf-8") if path.is_file() else ""
    if any(line.split("#", 1)[0].strip().startswith(FINGERPRINT_PREFIX)
           for line in text.splitlines()):
        raise SystemExit(f"privacy-guard: {DENYLIST_FILE} has fingerprints but no key line")
    with open(path, "a", encoding="utf-8") as handle:
        if text and not text.endswith("\n"):
            handle.write("\n")
        handle.write(KEY_PREFIX + secrets.token_hex(KEY_BYTES) + "\n")
    path.chmod(0o600)


def cmd_add_value() -> int:
    """Prompts for values without echo and appends their keyed fingerprints to the denylist."""
    path = repo_root() / DENYLIST_FILE
    ensure_key(path)
    existing = set(load_denylist(repo_root()))
    added = 0
    print("Enter one personal value per prompt; an empty line finishes. Input is not shown.")
    while True:
        value = getpass.getpass("value: ")
        if not value.strip():
            break
        new = [fp for fp in sorted({fingerprint(f) for f in value_forms(value)}) if fp not in existing]
        if new:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write("\n".join(new) + "\n")
            existing.update(new)
            added += 1
        del value
    path.chmod(0o600)
    print(f"privacy-guard: {added} value(s) added as fingerprints")
    return 0


# ---------------------------------------------------------------- file rules
def email_allowed(address: str) -> bool:
    return address.lower() in ALLOWED_EMAILS or any(p.match(address) for p in ALLOWED_EMAIL_PATTERNS)


def check_path(name: str, denylist: tuple[str, ...]) -> list[str]:
    problems = []
    path = PurePosixPath(name)
    base = path.name.lower()
    if base == ".env" or base.startswith(".env."):
        problems.append("environment file (.env*) must never be committed")
    if base.endswith(".local") or ".local." in base:
        problems.append("local-only file (*.local, *.local.*) must never be committed")
    if path.suffix.lower() in STORE_SUFFIXES:
        problems.append("database file (regenerated by the pipeline, never committed)")
    if SCREENSHOT_NAME_RE.match(path.name):
        problems.append("screenshot file name; rename it and check it shows nothing personal")
    if base == ".ds_store":
        problems.append("Finder metadata file")
    problems += [f"path matches {label(v, denylist)}" for v in denied(name, denylist)]
    return problems


def check_line(lineno: int, line: str) -> list[str]:
    problems = []
    if MAC_HOME in line:
        problems.append(f"line {lineno}: absolute macOS home path")
    for kind, pattern in LINE_RULES:
        if pattern.search(line):
            problems.append(f"line {lineno}: {kind}")
    for match in EMAIL_RE.finditer(line):
        if not email_allowed(match.group(0)):
            problems.append(f"line {lineno}: email address not allowed: {mask_email(match.group(0))}")
    return problems


def png_chunks(data: bytes) -> set[str]:
    chunks, pos = set(), 8
    while pos + 8 <= len(data):
        length = int.from_bytes(data[pos:pos + 4], "big")
        chunks.add(data[pos + 4:pos + 8].decode("latin-1"))
        pos += 12 + length
    return chunks


def image_problems(name: str, raw: bytes) -> list[str]:
    problems = []
    if raw[:8] == PNG_SIGNATURE:
        bad = sorted(png_chunks(raw) & PNG_METADATA_CHUNKS)
        if bad:
            problems.append(f"PNG carries metadata chunks {bad}")
    elif raw[:2] == b"\xff\xd8" and any(m in raw[:65536] for m in JPEG_METADATA_MARKERS):
        problems.append("JPEG carries EXIF/XMP metadata")
    elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        chunks, pos = set(), 12
        while pos + 8 <= len(raw):
            size = int.from_bytes(raw[pos + 4:pos + 8], "little")
            chunks.add(raw[pos:pos + 4].decode("latin-1"))
            pos += 8 + size + (size & 1)
        bad = sorted(chunks & WEBP_METADATA_CHUNKS)
        if bad:
            problems.append(f"WebP carries metadata chunks {bad}")
    elif raw[:4] == b"\x00\x00\x01\x00":  # ICO: check every embedded PNG
        count = int.from_bytes(raw[4:6], "little")
        for i in range(count):
            entry = raw[6 + 16 * i:22 + 16 * i]
            size, offset = int.from_bytes(entry[8:12], "little"), int.from_bytes(entry[12:16], "little")
            image = raw[offset:offset + size]
            if image[:8] == PNG_SIGNATURE:
                bad = sorted(png_chunks(image) & PNG_METADATA_CHUNKS)
                if bad:
                    problems.append(f"ICO image {i + 1} carries PNG metadata chunks {bad}")
    elif raw[:6] in (b"GIF87a", b"GIF89a") and (b"\x21\xfe" in raw or b"XMP DataXMP" in raw):
        problems.append("GIF carries a comment or XMP metadata")
    elif raw[:5] == b"%PDF-":
        keys = [k.decode() for k in PDF_INFO_KEYS if k in raw]
        if keys or b"<x:xmpmeta" in raw:
            problems.append(f"PDF carries document metadata {keys or ['XMP']}")
    if name.lower().endswith(".svg") and (b"<metadata" in raw or b"sodipodi:docname" in raw):
        problems.append("SVG carries editor metadata")
    return problems


def check_content(name: str, raw: bytes, denylist: tuple[str, ...]) -> list[str]:
    if len(raw) > MAX_BYTES and name not in LARGE_FILE_ALLOW:
        return [f"file is {len(raw):,} bytes (> 1 MB)"]
    problems = image_problems(name, raw)
    patterns = name not in PATTERN_EXEMPT
    if any(enc in raw for enc in MAC_HOME_BYTES[1:]):
        problems.append("absolute macOS home path in UTF-16 content")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        if MAC_HOME_BYTES[0] in raw:
            problems.append("absolute macOS home path in binary content")
        text = raw.decode("latin-1")
        problems += [f"binary content matches {label(v, denylist)}"
                     for v in denied(text, denylist, patterns)]
        return problems
    for lineno, line in enumerate(text.splitlines(), start=1):
        problems += check_line(lineno, line)
        problems += [f"line {lineno}: {label(v, denylist)}" for v in denied(line, denylist, patterns)]
    return problems


def report(results: dict[str, list[str]], what: str) -> int:
    failed = False
    for name, problems in results.items():
        for problem in problems:
            print(f"privacy-guard: {name}: {problem}")
            failed = True
    if failed:
        print(f"privacy-guard: {what} blocked. Remove the personal data, then try again.")
    return 1 if failed else 0


def cmd_files(paths: list[str]) -> int:
    root = repo_root()
    denylist = load_denylist(root)
    names = paths or git("-C", str(root), "ls-files", "-z").decode().split("\0")
    results = {}
    for name in filter(None, names):
        file = root / name
        problems = check_path(name, denylist)
        if file.is_file() and not file.is_symlink():
            problems += check_content(name, file.read_bytes(), denylist)
        results[name] = problems
    code = report(results, "check")
    if code == 0:
        print(f"privacy-guard: {len(results)} file(s) checked, all clean")
    return code


def cmd_staged() -> int:
    root = repo_root()
    denylist = load_denylist(root)
    names = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").decode().split("\0")
    results = {}
    for name in filter(None, names):
        results[name] = check_path(name, denylist) + check_content(
            name, git("show", f":{name}"), denylist)
    return report(results, "commit")


# ---------------------------------------------------------------- commit rules
def check_message(text: str, denylist: tuple[str, ...], check_subject: bool = True) -> list[str]:
    problems = []
    lines = [line for line in text.splitlines() if not line.startswith("#")]
    for number, line in enumerate(lines, start=1):
        where = f"message line {number}"
        if CO_AUTHOR_RE.match(line):
            problems.append(f"{where}: co-author trailer is not allowed")
        if GENERATED_RE.search(line):
            problems.append(f"{where}: attribution line is not allowed")
        if SESSION_TRAILER_RE.match(line) or SESSION_URL_RE.search(line):
            problems.append(f"{where}: session line or link is not allowed")
        problems += [p.replace(f"line {number}:", f"{where}:", 1) for p in check_line(number, line)]
        problems += [f"{where}: {label(v, denylist)}" for v in denied(line, denylist)]
    if check_subject:
        subject = next((line for line in lines if line.strip()), "")
        if not SUBJECT_RE.match(subject):
            problems.append("subject is not 'type(scope): summary' (Conventional Commits)")
        if len(subject) > MAX_SUBJECT:
            problems.append(f"subject is {len(subject)} characters (max {MAX_SUBJECT})")
    return problems


def cmd_commit_msg(path: str) -> int:
    problems = check_message(Path(path).read_text("utf-8"), load_denylist(repo_root()))
    for problem in problems:
        print(f"commit-msg: {problem}")
    if problems:
        print("commit-msg: commit blocked. Use 'type(scope): summary', no trailers, "
              "nothing personal.")
    return 1 if problems else 0


def split_ident(ident: str) -> tuple[str, str, str]:
    """'Name <email> 1700000000 +0000' -> (name, email, offset)."""
    match = re.match(r"^(.*) <([^>]*)> \d+ ([+-]\d{4})$", ident.strip())
    if not match:
        return ident, "", ""
    return match.group(1), match.group(2), match.group(3)


def check_identity(role: str, name: str, email: str, offset: str, denylist: tuple[str, ...],
                   allowed: set[tuple[str, str]]) -> list[str]:
    problems = []
    if (name, email) not in allowed:
        shown = name if (name, email) in {OWNER, *CONTRIBUTORS, GITHUB_COMMITTER} else mask(name)
        problems.append(f"{role} identity not allowed: {shown} <{mask_email(email)}>")
    elif denied(f"{name} {email}", denylist) and (name, email) not in {OWNER, *CONTRIBUTORS}:
        problems.append(f"{role} identity contains a local denylist value")
    if offset != UTC_OFFSET and not (role == "committer" and (name, email) == GITHUB_COMMITTER):
        problems.append(f"{role} offset {offset[:2]}*** is not {UTC_OFFSET}")
    return problems


def check_commits(rev_args: list[str], denylist: tuple[str, ...], allow_bots: bool,
                  label_: str) -> tuple[int, bool]:
    shas = git("rev-list", *rev_args, "--").decode().split()
    failed = False
    for sha in shas:
        raw = git("cat-file", "commit", sha).decode("utf-8", "replace")
        header, _, message = raw.partition("\n\n")
        fields = {}
        for line in header.splitlines():
            key, _, value = line.partition(" ")
            fields.setdefault(key, value)
        a_name, a_email, a_off = split_ident(fields.get("author", ""))
        c_name, c_email, c_off = split_ident(fields.get("committer", ""))
        is_bot = allow_bots and bool(BOT_EMAIL_RE.match(a_email))
        authors = {OWNER, *CONTRIBUTORS}
        committers = {OWNER}
        if allow_bots:
            committers.add(GITHUB_COMMITTER)
        problems = []
        if is_bot:
            if (c_name, c_email) not in committers | {(a_name, a_email)}:
                problems.append(f"committer identity not allowed: {mask(c_name)} "
                                f"<{mask_email(c_email)}>")
        else:
            problems += check_identity("author", a_name, a_email, a_off, denylist, authors)
            problems += check_identity("committer", c_name, c_email, c_off, denylist, committers)
        if "gpgsig" in fields:
            problems.append("signed commit (signatures are not used in this repository)")
        problems += check_message(message, denylist, check_subject=not is_bot)
        for problem in problems:
            print(f"{label_}: {sha[:7]}: {problem}")
            failed = True
    return len(shas), failed


def check_tag(ref: str, sha: str, denylist: tuple[str, ...], label_: str) -> bool:
    if git("cat-file", "-t", sha).decode().strip() != "tag":
        return False  # lightweight tag: its commits are checked separately
    raw = git("cat-file", "tag", sha).decode("utf-8", "replace")
    header, _, message = raw.partition("\n\n")
    tagger = next((line[7:] for line in header.splitlines() if line.startswith("tagger ")), "")
    name, email, offset = split_ident(tagger)
    problems = check_identity("tagger", name, email, offset, denylist, {OWNER})
    if "-----BEGIN PGP SIGNATURE-----" in message:
        problems.append("signed tag (signatures are not used in this repository)")
    problems += check_message(message, denylist, check_subject=False)
    for problem in problems:
        print(f"{label_}: {ref}: {problem}")
    return bool(problems)


def cmd_pre_push(remote: str) -> int:
    root = repo_root()
    denylist = load_denylist(root)
    failed, total = False, 0
    for line in sys.stdin.read().splitlines():
        parts = line.split()
        if len(parts) != 4:
            continue
        local_ref, local_sha, _remote_ref, remote_sha = parts
        if local_sha == ZERO_SHA:
            continue  # deletion pushes no commits
        if local_ref.startswith("refs/tags/"):
            failed |= check_tag(local_ref, local_sha, denylist, "pre-push")
        target = f"{local_sha}^{{commit}}"
        if remote_sha == ZERO_SHA:
            rev_args = [target, "--not", f"--remotes={remote}"]
        else:
            rev_args = [f"{remote_sha}..{target}"]
        count, bad = check_commits(rev_args, denylist, False, "pre-push")
        total, failed = total + count, failed or bad
    if failed:
        print("pre-push: blocked. Recreate these commits with TZ=UTC and an allowed identity.")
        return 1
    print(f"pre-push: {total} commit(s) checked, all clean")
    return 0


def cmd_commits(from_ref: str, to_ref: str, allow_bots: bool) -> int:
    denylist = load_denylist(repo_root())
    if not from_ref or set(from_ref) == {"0"}:
        rev_args = [to_ref]
    else:
        known = subprocess.run(["git", "cat-file", "-e", f"{from_ref}^{{commit}}"],
                               capture_output=True).returncode == 0
        rev_args = [f"{from_ref}..{to_ref}"] if known else [to_ref]
    count, failed = check_commits(rev_args, denylist, allow_bots, "commit-check")
    if failed:
        print("commit-check: blocked.")
        return 1
    print(f"commit-check: {count} commit(s) checked, all clean")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="privacy_guard.py", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    files = sub.add_parser("files")
    files.add_argument("paths", nargs="*")
    sub.add_parser("staged")
    sub.add_parser("add-value")
    msg = sub.add_parser("commit-msg")
    msg.add_argument("message_file")
    push = sub.add_parser("pre-push")
    push.add_argument("remote")
    push.add_argument("url", nargs="?")
    rng = sub.add_parser("commits")
    rng.add_argument("--from", dest="from_ref", default="")
    rng.add_argument("--to", dest="to_ref", required=True)
    rng.add_argument("--allow-bots", action="store_true",
                     help="accept GitHub bot authors and GitHub's committer identity")
    args = parser.parse_args(argv)
    if args.command == "files":
        return cmd_files(args.paths)
    if args.command == "staged":
        return cmd_staged()
    if args.command == "add-value":
        return cmd_add_value()
    if args.command == "commit-msg":
        return cmd_commit_msg(args.message_file)
    if args.command == "pre-push":
        return cmd_pre_push(args.remote)
    return cmd_commits(args.from_ref, args.to_ref, args.allow_bots)


if __name__ == "__main__":
    sys.exit(main())

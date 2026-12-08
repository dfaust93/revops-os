"""Small structural/credential tripwire; independent content review is also required."""

import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", "build", "dist"}
FORBIDDEN_SUFFIXES = {".duckdb", ".db", ".sqlite", ".pem", ".key"}
PATTERNS = [
    re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    re.compile(r"\bAKIA[A-Z0-9]{16}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b"),
    re.compile(r"/(?:Users|home)/[A-Za-z0-9_.-]+/"),
]


def check(draft=False, tracked=False):
    problems = []
    if not draft and (ROOT / ".publication-blocked").exists():
        problems.append("Publication is locked pending independent review")
    if tracked:
        top = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=ROOT, text=True).strip()
        if Path(top).resolve() != ROOT:
            return ["Tracked checks require this directory to be its own Git repository"]
        names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
        paths = [ROOT / name for name in names if name]
        if not paths:
            return ["Tracked payload is empty"]
    else:
        paths = [p for p in ROOT.rglob("*") if p.is_file()
                 and not any(part in SKIP or part.endswith(".egg-info")
                             for part in p.relative_to(ROOT).parts)]
    for path in paths:
        relative = path.relative_to(ROOT)
        if path.is_symlink():
            problems.append(f"Symlink requires explicit review: {relative}")
            continue
        if path.suffix in FORBIDDEN_SUFFIXES or path.name.startswith(".env"):
            problems.append(f"Local data or secret file: {relative}")
        if path.name == ".publication-blocked" and tracked:
            problems.append("Publication lock must never be tracked")
        if path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
            continue
        try:
            content = path.read_text()
        except UnicodeError:
            problems.append(f"Unexpected binary requires review: {relative}")
            continue
        if any(pattern.search(content) for pattern in PATTERNS):
            problems.append(f"Credential or machine-path pattern: {relative}")
    return problems


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draft", action="store_true", help="Allow a local publication lock")
    parser.add_argument("--tracked", action="store_true", help="Inspect this repository's tracked payload")
    args = parser.parse_args()
    findings = check(args.draft, args.tracked)
    if findings:
        raise SystemExit("\n".join(findings))
    print("Structural and credential-pattern checks passed; independent review is separate.")

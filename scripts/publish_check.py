"""Fail if a file that would be published contains something it should not.

    uv run python scripts/publish_check.py [folder]

Built-in checks: absolute home paths, token-like strings, email addresses other than no-reply ones, files over 5 MB.
Personal terms (a real name, an employer) are not written in this repository. Put them, comma separated, in the environment variable
PUBLISH_FORBIDDEN or one per line in the file named by PUBLISH_FORBIDDEN_FILE, outside the repository.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
PATTERNS = {
    "home path": re.compile(r"/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+"),
    "token": re.compile(r"\b(sk-[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|AKIA[0-9A-Z]{16})\b"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com)[A-Za-z0-9.-]+\.[a-z]{2,}", re.I),
}
ALLOWED_EMAIL = re.compile(r"noreply|example\.com|users\.noreply")
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache"}


def files():
    try:
        out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True)
        return [ROOT / p for p in out.stdout.splitlines()]
    except (subprocess.CalledProcessError, FileNotFoundError):
        return [p for p in ROOT.rglob("*") if p.is_file() and not (set(p.relative_to(ROOT).parts) & SKIP_DIRS)]


def forbidden_terms():
    terms = [t.strip() for t in os.environ.get("PUBLISH_FORBIDDEN", "").split(",") if t.strip()]
    path = os.environ.get("PUBLISH_FORBIDDEN_FILE")
    if path and Path(path).exists():
        terms += [ln.strip() for ln in Path(path).read_text().splitlines() if ln.strip()]
    return terms


def main():
    problems, terms = [], forbidden_terms()
    for p in files():
        if not p.is_file() or p.name == "publish_check.py":
            continue
        if p.stat().st_size > 5_000_000:
            problems.append(f"{p.relative_to(ROOT)}: over 5 MB")
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for label, pat in PATTERNS.items():
            for m in pat.finditer(text):
                if label == "email" and ALLOWED_EMAIL.search(m.group(0)):
                    continue
                problems.append(f"{p.relative_to(ROOT)}: {label}: {m.group(0)[:40]}")
        low = text.lower()
        for t in terms:
            if t.lower() in low:
                problems.append(f"{p.relative_to(ROOT)}: forbidden term")
    if problems:
        print("\n".join(sorted(set(problems))))
        sys.exit(1)
    print("publish check passed:", len(terms), "personal terms checked")


if __name__ == "__main__":
    main()

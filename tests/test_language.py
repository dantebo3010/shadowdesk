"""Public text must not over-promise. See docs/language.md."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BANNED = [
    "hedge fund",
    "personal fund",
    "ai fund",
    "guaranteed",
    "beat the market",
    "beats the market",
    "while you sleep",
    "set and forget",
    "winning strateg",
    "passive income",
    "trades for you",
    "proven strateg",
    "copy my trades",
    "signals for subscribers",
    "fully autonomous",
    "institutional-grade",
]
EXCLUDED = {"language.md", "regulatory.md", "venue-terms.md", "ecosystem.md"}


def public_files():
    files = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
    files += [ROOT / n for n in ("AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md", "SECURITY.md")]
    files += sorted((ROOT / "skills").rglob("*.md")) + sorted((ROOT / "commands").glob("*.md"))
    files += [
        ROOT / "integrations" / "m9m" / "README.md",
        ROOT / "templates" / "venue" / "README.md",
    ]
    return [f for f in files if f.name not in EXCLUDED and f.exists()]


def test_no_banned_phrases_in_public_text():
    problems = []
    for f in public_files():
        text = f.read_text(encoding="utf-8").lower()
        problems += [f"{f.name}: {p!r}" for p in BANNED if p in text]
    assert problems == []


#: Not to appear anywhere in the repository, even inside another word. Built
#: from parts so this file does not contain it.
SUBSTRING = "pl" + "ay"
SKIP_DIRS = {".git", ".venv", "__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache"}
#: LICENSE is the Apache-2.0 text, which we may not change; uv.lock is generated.
SKIP_FILES = {"LICENSE", "uv.lock"}


def repo_text_files():
    for path in sorted(ROOT.rglob("*")):
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS or part.startswith(".shadowdesk") for part in rel.parts):
            continue
        if not path.is_file() or path.name in SKIP_FILES:
            continue
        try:
            yield rel, path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue


def test_banned_substring_appears_nowhere():
    hits = [
        f"{rel}:{n}"
        for rel, text in repo_text_files()
        for n, line in enumerate(text.splitlines(), 1)
        if SUBSTRING in line.lower()
    ]
    assert hits == []

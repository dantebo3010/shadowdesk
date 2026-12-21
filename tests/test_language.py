"""Public text must not over-promise. See docs/language.md."""

import re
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
        if re.search(r"\bplay\b", text):
            problems.append(f"{f.name}: 'play'")
    assert problems == []

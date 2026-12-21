"""The knowledge base: git-versioned Markdown with YAML front matter.

Lives under ``desk/knowledge/`` (configurable). One file per item::

    ---
    id: strategy-crypto-trend
    kind: strategy-card
    title: Crypto trend filter
    status: reviewed            # draft | reviewed | retired
    author: human:alice         # or agent:<name>
    created: 2026-12-20
    reviewed: 2026-12-21
    reviewed_by: human:bob
    stage: shadow               # strategy cards: sim | shadow | paper | live
    links: [signal-trend]
    artefact: {type: sig, path: ../../examples/signals/trend.sig, sha256: ...}
    ---
    Free text.

Kinds: ``strategy-card``, ``research-note``, ``hypothesis``, ``post-mortem``,
``mandate`` and ``artefact`` (a reference to something outside the knowledge
base: a sigc ``.sig`` signal, an autoxgb model or model card, an eventindex
event set, a lexcore provision pin or a carveout rule pack, with its SHA-256).

Every gate decision cites the items behind it (strategy card, signal or model,
mandate) by id and SHA-256 of the file, and ``shadowdesk verify`` reports any
cited item whose content has changed since.

Agent-written items start as ``draft``; only a person can mark one
``reviewed`` (``shadowdesk review``). A strategy card must be ``reviewed``
before its strategy can be promoted past shadow.

Search is a local SQLite FTS5 index: no vector database, no network.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml

ITEM_KINDS = ("strategy-card", "research-note", "hypothesis", "post-mortem", "mandate", "artefact")
ARTEFACT_TYPES = (
    "sig",
    "autoxgb-model",
    "autoxgb-model-card",
    "eventindex-events",
    "lexcore-pin",
    "carveout-pack",
    "file",
)
STATUSES = ("draft", "reviewed", "retired")
STAGES = ("sim", "shadow", "paper", "live")
_FM = re.compile(r"\A---\n(.*?)\n---\n?(.*)\Z", re.S)


class KnowledgeError(ValueError):
    pass


@dataclass
class Item:
    path: Path
    meta: dict[str, Any]
    body: str
    sha256: str
    problems: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return str(self.meta.get("id", ""))

    @property
    def kind(self) -> str:
        return str(self.meta.get("kind", ""))

    @property
    def status(self) -> str:
        return str(self.meta.get("status", "draft"))

    @property
    def title(self) -> str:
        return str(self.meta.get("title", self.id))

    def citation(self) -> dict[str, Any]:
        out = {"id": self.id, "kind": self.kind, "sha256": self.sha256, "status": self.status}
        art = self.meta.get("artefact")
        if isinstance(art, dict) and art.get("sha256"):
            out["artefact_sha256"] = art["sha256"]
        return out


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_item(path: Path) -> Item:
    text = path.read_text(encoding="utf-8")
    m = _FM.match(text)
    if not m:
        raise KnowledgeError(f"{path}: no front matter")
    meta = yaml.safe_load(m.group(1)) or {}
    if not isinstance(meta, dict):
        raise KnowledgeError(f"{path}: front matter must be a mapping")
    return Item(path, meta, m.group(2), file_sha256(path))


def validate(item: Item, root: Path) -> list[str]:
    p: list[str] = []
    m = item.meta
    for key in ("id", "kind", "title", "status", "author", "created"):
        if not m.get(key):
            p.append(f"missing {key}")
    if m.get("kind") and m["kind"] not in ITEM_KINDS:
        p.append(f"unknown kind {m['kind']!r}")
    if m.get("status") and m["status"] not in STATUSES:
        p.append(f"unknown status {m['status']!r}")
    author = str(m.get("author", ""))
    if author and not author.startswith(("human:", "agent:")):
        p.append("author must be human:<id> or agent:<name>")
    if m.get("status") == "reviewed" and not str(m.get("reviewed_by", "")).startswith("human:"):
        p.append("a reviewed item needs reviewed_by: human:<id>")
    if m.get("stage") and m["stage"] not in STAGES:
        p.append(f"unknown stage {m['stage']!r}")
    art = m.get("artefact")
    if art is not None:
        if not isinstance(art, dict) or art.get("type") not in ARTEFACT_TYPES:
            p.append(f"artefact.type must be one of {ARTEFACT_TYPES}")
        elif art.get("path"):
            ap = (item.path.parent / str(art["path"])).resolve()
            if not ap.is_file():
                p.append(f"artefact file {art['path']} not found")
            elif art.get("sha256") and file_sha256(ap) != art["sha256"]:
                p.append(f"artefact {art['path']} changed: sha256 does not match")
    return p


class KnowledgeBase:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def items(self) -> dict[str, Item]:
        out: dict[str, Item] = {}
        if not self.root.is_dir():
            return out
        for path in sorted(self.root.rglob("*.md")):
            try:
                item = parse_item(path)
            except KnowledgeError:
                continue
            item.problems = validate(item, self.root)
            if item.id in out:
                item.problems.append(f"duplicate id (also {out[item.id].path.name})")
            out[item.id] = item
        return out

    def get(self, item_id: str) -> Item:
        items = self.items()
        if item_id not in items:
            raise KnowledgeError(f"no knowledge item {item_id!r} in {self.root}")
        return items[item_id]

    def check(self) -> dict[str, list[str]]:
        return {i.id or str(i.path): i.problems for i in self.items().values() if i.problems}

    def cite(self, ids: list[str]) -> list[dict[str, Any]]:
        items = self.items()
        out = []
        for i in ids:
            if i not in items:
                raise KnowledgeError(f"cited knowledge item {i!r} does not exist")
            out.append(items[i].citation())
        return out

    def write(
        self,
        *,
        kind: str,
        title: str,
        body: str,
        author: str,
        links: list[str] | None = None,
        artefact: dict[str, Any] | None = None,
        item_id: str | None = None,
        today: date | None = None,
        extra: dict[str, Any] | None = None,
    ) -> Item:
        if kind not in ITEM_KINDS:
            raise KnowledgeError(f"kind must be one of {ITEM_KINDS}")
        if not author.startswith(("human:", "agent:")):
            raise KnowledgeError("author must be human:<id> or agent:<name>")
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:48] or "item"
        iid = item_id or f"{kind}-{slug}"
        items = self.items()
        if iid in items:
            raise KnowledgeError(f"an item with id {iid!r} already exists")
        meta: dict[str, Any] = {
            "id": iid,
            "kind": kind,
            "title": title,
            # Agent-written items always start as drafts; people may also start drafts.
            "status": "draft",
            "author": author,
            "created": (today or date.today()).isoformat(),
            "reviewed": None,
            "links": list(links or []),
        }
        if artefact:
            meta["artefact"] = artefact
        if extra:
            meta.update({k: v for k, v in extra.items() if k not in meta})
        path = self.root / kind / f"{iid}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        _write(path, meta, body)
        return parse_item(path)

    def update(self, item_id: str, **fields: Any) -> Item:
        item = self.get(item_id)
        meta = {**item.meta, **fields}
        _write(item.path, meta, item.body)
        return parse_item(item.path)


def _write(path: Path, meta: dict[str, Any], body: str) -> None:
    fm = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
    path.write_text(f"---\n{fm}\n---\n{body.rstrip()}\n", encoding="utf-8")


# ------------------------------------------------------------------ search


def build_index(kb: KnowledgeBase, db_path: str | Path) -> int:
    """(Re)build the SQLite FTS5 index. Returns the number of items indexed."""
    db = Path(db_path)
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    try:
        con.execute("DROP TABLE IF EXISTS kb")
        con.execute(
            "CREATE VIRTUAL TABLE kb USING fts5(id UNINDEXED, kind UNINDEXED, "
            "status UNINDEXED, sha256 UNINDEXED, title, body)"
        )
        items = kb.items()
        con.executemany(
            "INSERT INTO kb VALUES (?,?,?,?,?,?)",
            [(i.id, i.kind, i.status, i.sha256, i.title, i.body) for i in items.values()],
        )
        con.commit()
        return len(items)
    finally:
        con.close()


def search(db_path: str | Path, query: str, limit: int = 10) -> list[dict[str, Any]]:
    con = sqlite3.connect(Path(db_path))
    try:
        terms = [t for t in re.findall(r"\w+", query) if t]
        if not terms:
            return []
        q = " OR ".join(f'"{t}"' for t in terms)
        rows = con.execute(
            "SELECT id, kind, status, sha256, title, snippet(kb, 5, '[', ']', '...', 12) "
            "FROM kb WHERE kb MATCH ? ORDER BY rank LIMIT ?",
            (q, limit),
        ).fetchall()
    finally:
        con.close()
    return [
        {"id": r[0], "kind": r[1], "status": r[2], "sha256": r[3], "title": r[4], "snippet": r[5]}
        for r in rows
    ]

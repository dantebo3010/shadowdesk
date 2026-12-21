"""autoxgb integration: use a trained autoxgb model's predictions as a signal.

autoxgb (https://github.com/esploro-group/autoxgb, PyPI name ``autoxgboost``
once published) trains XGBoost models with walk-forward validation and writes
model cards. shadowdesk loads a model from an autoxgb workspace and calls the
real ``autoxgb.workspace.Workspace`` API:

* ``Workspace(root).get_model(model_id)`` for the stored training record;
* ``Workspace(root).predict(model_id, records=[...])`` for scores;
* the model card at ``<root>/models/<model_id>/model_card.md``, if one was
  generated (``Workspace.model_card`` or the ``generate_model_card`` MCP
  tool). Its SHA-256 is recorded with every decision that used the model.
  Without a card, the hash of ``meta.json`` is recorded and the evidence says
  ``card: missing``.

Features are computed from bars by :func:`bar_features`, with only data up
to the decision bar. The model must have been trained on columns with the
same names (``ret_1``, ``ret_5``, ``ret_20``, ``vol_20``, ``range_1``).
"""

from __future__ import annotations

import hashlib
import math
import os
from pathlib import Path
from typing import Any

from shadowdesk.models import Bar

FEATURES = ("ret_1", "ret_5", "ret_20", "vol_20", "range_1")


def bar_features(bars: list[Bar]) -> dict[str, float] | None:
    """Features at the last bar, using that bar and earlier ones only."""
    if len(bars) < 21:
        return None
    c = [b.close for b in bars]
    rets = [c[i] / c[i - 1] - 1 for i in range(len(c) - 20, len(c))]
    m = sum(rets) / len(rets)
    vol = math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1))
    last = bars[-1]
    return {
        "ret_1": c[-1] / c[-2] - 1,
        "ret_5": c[-1] / c[-6] - 1,
        "ret_20": c[-1] / c[-21] - 1,
        "vol_20": vol,
        "range_1": (last.high - last.low) / last.close if last.close else 0.0,
    }


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class AutoxgbScorer:
    """Scores symbols with an autoxgb model. Read-only: it never trains or deletes."""

    def __init__(self, root: str | Path, model_id: str, *, workspace: Any = None) -> None:
        self.root = Path(root)
        self.model_id = model_id
        if workspace is None:
            # Scoring a handful of rows per bar: one thread is fastest, and keeps a
            # sim from occupying every core. Set before xgboost loads.
            os.environ.setdefault("OMP_NUM_THREADS", "1")
            try:
                from autoxgb.workspace import Workspace
            except ImportError as exc:
                raise RuntimeError(
                    "the autoxgb integration needs autoxgb (Python 3.12+): uv sync --extra autoxgb"
                ) from exc
            workspace = Workspace(self.root)
        self._ws = workspace
        self.meta: dict[str, Any] = self._ws.get_model(model_id)
        self.card = self._card_identity()

    def _card_identity(self) -> dict[str, Any]:
        folder = self.root / "models" / self.model_id
        card = folder / "model_card.md"
        meta = folder / "meta.json"
        if card.is_file():
            return {
                "model_id": self.model_id,
                "card": "model_card.md",
                "card_sha256": _sha256_file(card),
            }
        out: dict[str, Any] = {"model_id": self.model_id, "card": "missing"}
        if meta.is_file():
            out["meta_sha256"] = _sha256_file(meta)
        return out

    def score(self, features_by_symbol: dict[str, dict[str, float]]) -> dict[str, float]:
        """Probability of the positive class (or the raw prediction) per symbol."""
        symbols = sorted(features_by_symbol)
        if not symbols:
            return {}
        records = [features_by_symbol[s] for s in symbols]
        out = self._ws.predict(self.model_id, records=records, max_rows=len(records))
        if out.get("probabilities") is not None:
            classes = [str(c) for c in out.get("classes", [])]
            pos = classes.index("1") if "1" in classes else len(classes) - 1
            values = [float(row[pos]) for row in out["probabilities"]]
        else:
            values = [float(v) for v in out["predictions"]]
        return dict(zip(symbols, values, strict=True))

    def evidence(self) -> dict[str, Any]:
        return {**self.card, "task": self.meta.get("task"), "target": self.meta.get("target")}

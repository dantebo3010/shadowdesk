"""sigc integration: load ``.sig`` signals and turn them into target weights.

sigc (https://github.com/esploro-group/sigc) is a typed signal language with
a Rust compiler that rejects look-ahead. shadowdesk uses it in two steps:

1. **Compile check (real sigc).** :func:`compile_check` runs the real
   compiler, through the ``pysigc`` Python bindings if they are installed, or
   the ``sigc compile`` CLI if it is on ``PATH``. A signal that reads future
   bars fails here, and shadowdesk refuses to use it. The result (and the
   file's SHA-256) is recorded with every decision.
2. **Signal values.** sigc computes a per-date signal and weight panel
   internally (``sig_runtime::SignalPanel``), but neither ``pysigc`` nor the
   CLI exposes it yet: ``pysigc.backtest`` and ``sigc run --output`` return
   only aggregate metrics. Until they do, :class:`ReferenceEvaluator`
   evaluates the ``signal`` block of a ``.sig`` file over shadowdesk's bars
   for a documented subset of sigc operators (see ``SUPPORTED``). If a future
   ``pysigc`` grows ``signal_panel``, :func:`signal_values` uses it instead.

The ``portfolio`` block is not used: shadowdesk maps the latest signal value
per symbol to a long-only weight (``max(signal, 0)``, normalised and capped)
and then sends the resulting orders through the risk gate like any other.
"""

from __future__ import annotations

import ast
import importlib
import math
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from shadowdesk.journal import sha256_text

Series = list[float]
Panel = dict[str, Series]
NAN = float("nan")

SUPPORTED = (
    "ret",
    "lag",
    "delta",
    "log",
    "exp",
    "abs",
    "sign",
    "sqrt",
    "clip",
    "where",
    "max",
    "min",
    "rolling_mean",
    "rolling_std",
    "rolling_max",
    "rolling_min",
    "ts_zscore",
    "ema",
    "zscore",
    "rank",
    "demean",
    "winsor",
)


class SigError(ValueError):
    pass


@dataclass
class SigProgram:
    path: Path
    source: str
    sha256: str
    data_names: list[str]
    params: dict[str, float]
    signal_name: str
    statements: list[tuple[str, ast.expr]] = field(default_factory=list)
    emit: ast.expr | None = None

    def to_evidence(self) -> dict[str, Any]:
        return {
            "file": self.path.name,
            "sha256": self.sha256,
            "signal": self.signal_name,
            "params": self.params,
        }


def _strip_comment(line: str) -> str:
    out, in_str = [], False
    for i, ch in enumerate(line):
        if ch == '"':
            in_str = not in_str
        if not in_str and line[i : i + 2] == "//":
            break
        out.append(ch)
    return "".join(out).rstrip()


def _parse_expr(text: str, where: str) -> ast.expr:
    try:
        node = ast.parse(text.strip(), mode="eval").body
    except SyntaxError as exc:
        raise SigError(f"{where}: cannot read expression {text.strip()!r}") from exc
    for sub in ast.walk(node):
        if not isinstance(
            sub,
            ast.BinOp
            | ast.UnaryOp
            | ast.Compare
            | ast.Call
            | ast.Name
            | ast.Constant
            | ast.Load
            | ast.keyword
            | ast.operator
            | ast.unaryop
            | ast.cmpop,
        ):
            raise SigError(f"{where}: unsupported syntax {type(sub).__name__} in {text.strip()!r}")
        if isinstance(sub, ast.Call) and not isinstance(sub.func, ast.Name):
            raise SigError(f"{where}: only plain function calls are supported")
    return node


def load_sig(path: str | Path) -> SigProgram:
    p = Path(path)
    source = p.read_text(encoding="utf-8")
    section: str | None = None
    data_names: list[str] = []
    params: dict[str, float] = {}
    signal_name = ""
    statements: list[tuple[str, ast.expr]] = []
    emit: ast.expr | None = None
    for lineno, raw in enumerate(source.splitlines(), start=1):
        line = _strip_comment(raw)
        if not line.strip():
            continue
        where = f"{p.name}:{lineno}"
        if not line[0].isspace():
            head = line.strip().rstrip(":")
            if head == "data":
                section = "data"
            elif head == "params":
                section = "params"
            elif head.startswith("signal "):
                if signal_name:  # only the first signal block is used
                    section = "skip"
                    continue
                section = "signal"
                signal_name = head.split(None, 1)[1].strip()
            else:
                section = "skip"
            continue
        body = line.strip()
        if section == "data":
            name = body.split(":", 1)[0].strip()
            data_names.append(name)
        elif section == "params":
            name, _, value = body.partition("=")
            params[name.strip()] = float(value.strip())
        elif section == "signal":
            if body.startswith("emit "):
                emit = _parse_expr(body[5:], where)
            else:
                name, sep, expr = body.partition("=")
                if not sep:
                    raise SigError(f"{where}: expected 'name = expression' or 'emit ...'")
                statements.append((name.strip(), _parse_expr(expr, where)))
    if not signal_name or emit is None:
        raise SigError(f"{p.name}: no signal block with an emit line")
    return SigProgram(
        p, source, sha256_text(source), data_names, params, signal_name, statements, emit
    )


# --------------------------------------------------------------------- compile


def compile_check(
    program: SigProgram, *, pysigc: Any = None, sigc_bin: str | None = None
) -> dict[str, Any]:
    """Compile with the real sigc. Returns ``{"checked": bool, "ok": bool, ...}``.

    ``ok`` is False only when sigc ran and rejected the file (for example,
    look-ahead). When sigc is not installed, ``checked`` is False and the
    caller decides whether that is acceptable (``require_compile_check``).
    """
    mod: Any = pysigc
    if mod is None:
        try:
            mod = importlib.import_module("pysigc")
        except ImportError:
            mod = None
    if mod is not None:
        try:
            compiled = mod.compile(program.source)
        except Exception as exc:
            return {"checked": True, "ok": False, "via": "pysigc", "error": str(exc)}
        return {
            "checked": True,
            "ok": True,
            "via": "pysigc",
            "nodes": getattr(compiled, "nodes", None),
        }
    from shadowdesk.stack import which

    exe = sigc_bin or which("sigc")
    if exe:
        proc = subprocess.run(
            [exe, "compile", str(program.path)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        ok = proc.returncode == 0
        out = {"checked": True, "ok": ok, "via": "sigc-cli"}
        if not ok:
            out["error"] = (proc.stderr or proc.stdout).strip()[-2000:]
        return out
    return {
        "checked": False,
        "ok": True,
        "via": None,
        "note": "sigc not installed; look-ahead check skipped",
    }


# ------------------------------------------------------------------ evaluator


def _num(x: Any) -> float:
    return float(x)


def _map(p: Panel, fn: Callable[[float], float]) -> Panel:
    return {s: [fn(v) if not math.isnan(v) else NAN for v in xs] for s, xs in p.items()}


def _zip(a: Any, b: Any, fn: Callable[[float, float], float]) -> Any:
    if isinstance(a, dict) and isinstance(b, dict):
        return {s: [_safe(fn, x, y) for x, y in zip(a[s], b[s], strict=True)] for s in a}
    if isinstance(a, dict):
        return {s: [_safe(fn, x, float(b)) for x in xs] for s, xs in a.items()}
    if isinstance(b, dict):
        return {s: [_safe(fn, float(a), y) for y in ys] for s, ys in b.items()}
    return _safe(fn, float(a), float(b))


def _safe(fn: Callable[[float, float], float], x: float, y: float) -> float:
    if math.isnan(x) or math.isnan(y):
        return NAN
    try:
        return fn(x, y)
    except (ZeroDivisionError, ValueError, OverflowError):
        return NAN


def _rolling(p: Panel, n: int, fn: Callable[[list[float]], float]) -> Panel:
    out: Panel = {}
    for s, xs in p.items():
        col = []
        for i in range(len(xs)):
            window = xs[max(0, i - n + 1) : i + 1]
            if i + 1 < n or any(math.isnan(v) for v in window):
                col.append(NAN)
            else:
                col.append(fn(window))
        out[s] = col
    return out


def _mean(w: list[float]) -> float:
    return sum(w) / len(w)


def _std(w: list[float]) -> float:
    if len(w) < 2:
        return NAN
    m = _mean(w)
    return math.sqrt(sum((v - m) ** 2 for v in w) / (len(w) - 1))


def _xs(p: Panel, fn: Callable[[list[float]], list[float]]) -> Panel:
    syms = sorted(p)
    n = len(p[syms[0]]) if syms else 0
    out: Panel = {s: [NAN] * n for s in syms}
    for i in range(n):
        vals = [p[s][i] for s in syms]
        idx = [k for k, v in enumerate(vals) if not math.isnan(v)]
        if not idx:
            continue
        res = fn([vals[k] for k in idx])
        for k, r in zip(idx, res, strict=True):
            out[syms[k]][i] = r
    return out


def _xs_zscore(v: list[float]) -> list[float]:
    if len(v) < 2:
        return [0.0] * len(v)
    m, sd = _mean(v), _std(v)
    return [0.0 if not sd else (x - m) / sd for x in v]


def _xs_rank(v: list[float]) -> list[float]:
    if len(v) == 1:
        return [0.5]
    order = sorted(range(len(v)), key=lambda k: v[k])
    ranks = [0.0] * len(v)
    for r, k in enumerate(order):
        ranks[k] = r / (len(v) - 1)
    return ranks


def _winsor(v: list[float], pct: float) -> list[float]:
    s = sorted(v)
    lo = s[math.floor(pct * (len(s) - 1))]
    hi = s[math.ceil((1 - pct) * (len(s) - 1))]
    return [min(max(x, lo), hi) for x in v]


class ReferenceEvaluator:
    """Evaluates a sigc ``signal`` block over a close-price panel.

    This is a stopgap until sigc exposes its signal panel (see module docs).
    It covers ``SUPPORTED`` operators only, with sigc's documented meaning;
    anything else is an error, never a guess.
    """

    def __init__(self, program: SigProgram) -> None:
        self.program = program

    def run(self, closes: Panel) -> Panel:
        env: dict[str, Any] = dict(self.program.params)
        for name in self.program.data_names or ["prices"]:
            env[name] = closes
        for name, expr in self.program.statements:
            env[name] = self._eval(expr, env)
        assert self.program.emit is not None
        result = self._eval(self.program.emit, env)
        if not isinstance(result, dict):
            raise SigError("the emitted signal must be a panel, not a number")
        return result

    def _eval(self, node: ast.expr, env: dict[str, Any]) -> Any:
        if isinstance(node, ast.Constant):
            return _num(node.value)
        if isinstance(node, ast.Name):
            if node.id not in env:
                raise SigError(f"unknown name {node.id!r}")
            return env[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            v = self._eval(node.operand, env)
            return _map(v, lambda x: -x) if isinstance(v, dict) else -v
        if isinstance(node, ast.BinOp):
            a, b = self._eval(node.left, env), self._eval(node.right, env)
            ops: dict[type, Callable[[float, float], float]] = {
                ast.Add: lambda x, y: x + y,
                ast.Sub: lambda x, y: x - y,
                ast.Mult: lambda x, y: x * y,
                ast.Div: lambda x, y: x / y,
                ast.Pow: lambda x, y: x**y,
            }
            fn = ops.get(type(node.op))
            if fn is None:
                raise SigError(f"unsupported operator {type(node.op).__name__}")
            return _zip(a, b, fn)
        if isinstance(node, ast.Compare):
            if len(node.ops) != 1:
                raise SigError("chained comparisons are not supported")
            a, b = self._eval(node.left, env), self._eval(node.comparators[0], env)
            cmp: dict[type, Callable[[float, float], float]] = {
                ast.Gt: lambda x, y: float(x > y),
                ast.Lt: lambda x, y: float(x < y),
                ast.GtE: lambda x, y: float(x >= y),
                ast.LtE: lambda x, y: float(x <= y),
            }
            fn = cmp.get(type(node.ops[0]))
            if fn is None:
                raise SigError("unsupported comparison")
            return _zip(a, b, fn)
        if isinstance(node, ast.Call):
            assert isinstance(node.func, ast.Name)
            args = [self._eval(a, env) for a in node.args]
            kwargs = {k.arg: self._eval(k.value, env) for k in node.keywords if k.arg}
            return self._call(node.func.id, args, kwargs)
        raise SigError(f"unsupported expression {ast.dump(node)}")

    def _call(self, name: str, args: list[Any], kw: dict[str, Any]) -> Any:
        def n_arg(i: int, key: str, default: float | None = None) -> int:
            v = args[i] if len(args) > i else kw.get(key, default)
            if v is None:
                raise SigError(f"{name} needs a window length")
            return int(v)

        x = args[0] if args else None
        if name not in SUPPORTED:
            raise SigError(
                f"operator {name!r} is not in shadowdesk's reference evaluator; "
                f"supported: {', '.join(SUPPORTED)}"
            )
        if name in ("max", "min"):
            if len(args) != 2:
                raise SigError(f"{name} takes two arguments")
            pick: Callable[[float, float], float] = max if name == "max" else min
            return _zip(args[0], args[1], pick)
        if not isinstance(x, dict) and name not in ("where", "clip", "abs", "sign"):
            raise SigError(f"{name} expects a panel")
        if name in ("ret", "lag", "delta"):
            n = n_arg(1, "periods", 1) if name == "ret" else n_arg(1, "n", 1)
            out: Panel = {}
            for s, xs in x.items():  # type: ignore[union-attr]
                col = []
                for i, v in enumerate(xs):
                    prev = xs[i - n] if i >= n else NAN
                    if name == "lag":
                        col.append(prev)
                    elif name == "delta":
                        col.append(v - prev)
                    else:
                        col.append(v / prev - 1 if prev and not math.isnan(prev) else NAN)
                out[s] = col
            return out
        if name == "log":
            return _map(x, lambda v: math.log(v) if v > 0 else NAN)  # type: ignore[arg-type]
        if name == "exp":
            return _map(x, math.exp)  # type: ignore[arg-type]
        if name == "sqrt":
            return _map(x, lambda v: math.sqrt(v) if v >= 0 else NAN)  # type: ignore[arg-type]
        if name == "abs":
            return _map(x, abs) if isinstance(x, dict) else abs(x)  # type: ignore[arg-type]
        if name == "sign":

            def sg(v: float) -> float:
                return float((v > 0) - (v < 0))

            return _map(x, sg) if isinstance(x, dict) else sg(float(x))  # type: ignore[arg-type]
        if name == "clip":
            lo, hi = float(args[1]), float(args[2])
            if isinstance(x, dict):
                return _map(x, lambda v: min(max(v, lo), hi))
            return min(max(float(x), lo), hi)  # type: ignore[arg-type]
        if name == "where":
            cond, a, b = args[0], args[1], args[2]
            if not isinstance(cond, dict):
                raise SigError("where expects a panel condition")
            out = {}
            for s, cs in cond.items():
                av = a[s] if isinstance(a, dict) else [float(a)] * len(cs)
                bv = b[s] if isinstance(b, dict) else [float(b)] * len(cs)
                out[s] = [
                    NAN if math.isnan(c) else (av[i] if c else bv[i]) for i, c in enumerate(cs)
                ]
            return out
        if name == "rolling_mean":
            return _rolling(x, n_arg(1, "n"), _mean)  # type: ignore[arg-type]
        if name == "rolling_std":
            return _rolling(x, n_arg(1, "n"), _std)  # type: ignore[arg-type]
        if name == "rolling_max":
            return _rolling(x, n_arg(1, "n"), max)  # type: ignore[arg-type]
        if name == "rolling_min":
            return _rolling(x, n_arg(1, "n"), min)  # type: ignore[arg-type]
        if name == "ts_zscore":

            def z(w: list[float]) -> float:
                sd = _std(w)
                return NAN if not sd or math.isnan(sd) else (w[-1] - _mean(w)) / sd

            return _rolling(x, n_arg(1, "n"), z)  # type: ignore[arg-type]
        if name == "ema":
            n = n_arg(1, "n")
            alpha = 2.0 / (n + 1)
            out = {}
            for s, xs in x.items():  # type: ignore[union-attr]
                col, prev = [], NAN
                for v in xs:
                    if math.isnan(v):
                        col.append(prev)
                        continue
                    prev = v if math.isnan(prev) else alpha * v + (1 - alpha) * prev
                    col.append(prev)
                out[s] = col
            return out
        if name == "zscore":
            return _xs(x, _xs_zscore)  # type: ignore[arg-type]
        if name == "rank":
            return _xs(x, _xs_rank)  # type: ignore[arg-type]
        if name == "demean":
            return _xs(x, lambda v: [a - _mean(v) for a in v])  # type: ignore[arg-type]
        if name == "winsor":
            pct = float(args[1] if len(args) > 1 else kw.get("p", 0.05))
            return _xs(x, lambda v: _winsor(v, pct))  # type: ignore[arg-type]
        raise SigError(f"operator {name!r} is not implemented")  # pragma: no cover


def signal_values(
    program: SigProgram, closes: Panel, *, pysigc: Any = None
) -> tuple[dict[str, float], str]:
    """Latest signal value per symbol, and which engine computed it."""
    mod: Any = pysigc
    if mod is None:
        try:
            mod = importlib.import_module("pysigc")
        except ImportError:
            mod = None
    if mod is not None and hasattr(mod, "signal_panel"):
        panel = mod.signal_panel(program.source, closes)
        return {s: float(v[-1]) for s, v in panel["signals"].items()}, "pysigc.signal_panel"
    panel = ReferenceEvaluator(program).run(closes)
    return {s: (v[-1] if v else NAN) for s, v in panel.items()}, "shadowdesk-reference"


def weights_from_signal(
    values: dict[str, float], max_weight: float, gross: float = 1.0
) -> dict[str, float]:
    """Long-only weights: positive signal only, normalised to ``gross``, capped."""
    pos = {s: v for s, v in values.items() if not math.isnan(v) and v > 0}
    total = sum(pos.values())
    if total <= 0:
        return {s: 0.0 for s in values}
    return {s: min(max_weight, gross * pos.get(s, 0.0) / total) for s in values}

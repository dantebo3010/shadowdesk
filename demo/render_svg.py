"""Render a demo transcript (from demo/demo.sh) as an animated SVG terminal.

    python3 -I demo/render_svg.py transcript.jsonl demo/shadowdesk-demo.svg

Standard library only. The SVG loops: each step's caption and command appear,
the command is typed, then its output scrolls in. Real step times are
compressed (a long build shows as a short pause); the text is exactly what the
commands printed, with the home folder written as ~.
"""

from __future__ import annotations

import html
import json
import re
import sys
import textwrap
from pathlib import Path

COLS = 122
ROWS = 30
FONT = 13
LH = 17
CW = 7.83  # monospace advance at 13px
PAD = 16
BAR = 30
WIDTH = round(COLS * CW + 2 * PAD)
HEIGHT = BAR + ROWS * LH + 2 * PAD

BG, FG, DIM, GOLD, WHITE, GREEN = "#14324f", "#e9e4d8", "#a9b4c2", "#d9b85c", "#ffffff", "#9fd3a6"
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def lines_of(text: str, indent: int = 7) -> list[str]:
    out: list[str] = []
    for raw in ANSI.sub("", text).replace("\t", "    ").splitlines():
        raw = raw.rstrip()
        if len(raw) <= COLS:
            out.append(raw)
            continue
        out += textwrap.wrap(
            raw, COLS, subsequent_indent=" " * indent, break_on_hyphens=False, drop_whitespace=True
        )
    return out


def build(steps: list[dict]) -> str:
    rows: list[tuple[str, str]] = []  # (text, css class)
    shown: list[float] = []  # time each row appears
    typing: list[tuple[int, float, float]] = []  # (row, start, end) for commands
    t = 0.6
    for s in steps:
        if rows:
            rows.append(("", "o"))
            shown.append(t)
        for part in textwrap.wrap("# " + s["caption"], COLS, subsequent_indent="# "):
            rows.append((part, "c"))
            shown.append(t)
        t += 0.5
        if not s.get("command"):
            t += 1.2
            continue
        cmd = "$ " + s["command"]
        rows.append((cmd, "k"))
        shown.append(t)
        dur = min(1.6, 0.25 + 0.03 * len(cmd))
        typing.append((len(rows) - 1, t, t + dur))
        t += dur + 0.35
        t += max(0.3, min(2.2, float(s.get("seconds", 0)) * 0.25))  # compressed run time
        out = lines_of(s.get("output", ""))
        for line in out:
            cls = "g" if line.lstrip().startswith(("ok ", "journal: OK")) else "o"
            rows.append((line, cls))
            shown.append(t)
            t += 0.045
        t += min(5.0, 1.4 + 0.06 * len(out))
    total = t + 5.0

    # Scrolling: the tape moves up one row whenever a new row would fall off.
    scroll: list[tuple[float, int]] = [(0.0, 0)]
    for i, at in enumerate(shown):
        off = max(0, i - ROWS + 1)
        if off != scroll[-1][1]:
            scroll.append((at, off))

    def pct(x: float) -> str:
        return f"{100 * x / total:.3f}%"

    css = [
        f"svg{{font-family:ui-monospace,SFMono-Regular,'DejaVu Sans Mono',Menlo,Consolas,monospace;"
        f"font-size:{FONT}px}}",
        f".o{{fill:{FG}}}.c{{fill:{GOLD}}}.k{{fill:{WHITE};font-weight:700}}.g{{fill:{GREEN}}}",
        "text{white-space:pre}",
        f".a{{animation-duration:{total:.2f}s;animation-iteration-count:infinite;"
        "animation-timing-function:step-end}",
    ]
    frames = " ".join(f"{pct(at)}{{transform:translateY({-off * LH}px)}}" for at, off in scroll)
    css.append(f"@keyframes tape{{{frames} 100%{{transform:translateY({-scroll[-1][1] * LH}px)}}}}")
    # One keyframes rule per distinct appearance time.
    times = sorted(set(shown))
    names = {at: f"r{i}" for i, at in enumerate(times)}
    for at, name in names.items():
        css.append(f"@keyframes {name}{{0%{{opacity:0}}{pct(at)}{{opacity:1}}100%{{opacity:1}}}}")
    body: list[str] = []
    for i, ((text, cls), at) in enumerate(zip(rows, shown, strict=True)):
        y = PAD + BAR + (i + 1) * LH - 4
        body.append(
            f'<text x="{PAD}" y="{y}" class="{cls} a" style="animation-name:{names[at]}">'
            f"{html.escape(text, quote=False)}</text>"
        )
    # Typing: a background-coloured cover slides off each command, a few characters at a time.
    for n, (row, start, end) in enumerate(typing):
        text = rows[row][0]
        width = len(text) * CW + 4
        chunks = max(2, min(12, len(text) // 6))
        steps_css = [f"0%{{transform:translateX(0px)}}{pct(start)}{{transform:translateX(0px)}}"]
        for k in range(1, chunks + 1):
            at = start + (end - start) * k / chunks
            steps_css.append(f"{pct(at)}{{transform:translateX({width * k / chunks:.1f}px)}}")
        steps_css.append(f"100%{{transform:translateX({width:.1f}px)}}")
        css.append(f"@keyframes t{n}{{{''.join(steps_css)}}}")
        y = PAD + BAR + row * LH + 1
        body.append(
            f'<rect x="{PAD + 16}" y="{y}" width="{width:.1f}" height="{LH}" fill="{BG}" '
            f'class="a" style="animation-name:t{n}"/>'
        )
    dots = "".join(
        f'<circle cx="{PAD + 8 + 18 * i}" cy="{BAR // 2 + 2}" r="6" fill="{c}"/>'
        for i, c in enumerate(("#c0645a", "#d9b85c", "#7fae7a"))
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        'aria-label="Terminal session: install shadowdesk, run setup and doctor, simulate the '
        'stack desk, verify a journal, search the knowledge base and list the MCP tools">'
        f"<style>{''.join(css)}</style>"
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="8" fill="{BG}"/>'
        f'<rect width="{WIDTH}" height="{BAR}" rx="8" fill="#0d2338"/>'
        f'<rect y="{BAR - 8}" width="{WIDTH}" height="8" fill="#0d2338"/>{dots}'
        f'<text x="{WIDTH // 2}" y="{BAR // 2 + 6}" text-anchor="middle" fill="{DIM}">'
        "shadowdesk: install, setup, doctor, sim, verify, knowledge, MCP</text>"
        f'<svg x="0" y="{BAR}" width="{WIDTH}" height="{HEIGHT - BAR}" '
        f'viewBox="0 {BAR} {WIDTH} {HEIGHT - BAR}">'
        f'<g class="a" style="animation-name:tape">{"".join(body)}</g></svg></svg>\n'
    )


def main() -> None:
    src, dest = Path(sys.argv[1]), Path(sys.argv[2])
    steps = [json.loads(x) for x in src.read_text(encoding="utf-8").splitlines() if x.strip()]
    home = sys.argv[3] if len(sys.argv) > 3 else None
    if home:
        for s in steps:
            for k in ("output", "command"):
                if s.get(k):
                    s[k] = s[k].replace(home, "~")
    dest.write_text(build(steps), encoding="utf-8")
    print(f"wrote {dest} ({dest.stat().st_size // 1024} KB, {len(steps)} steps)")


if __name__ == "__main__":
    main()

#!/usr/bin/env bash
# The shadowdesk terminal demo: install, setup, doctor, a sim of the stack desk,
# journal verification, the knowledge base and the MCP tools.
#
#   bash demo/demo.sh                    run it in your terminal
#   DEMO_TRANSCRIPT=t.jsonl bash demo/demo.sh
#                                        also record each step (for demo/render_svg.py)
#
# It installs shadowdesk with `uv tool install` and runs `shadowdesk setup`, so it
# changes your machine the way the README's install does. To keep it apart, set
# HOME to an empty folder first (see demo/README.md). SHADOWDESK_SRC picks what to
# install (default: the GitHub repository).
set -euo pipefail

SRC="${SHADOWDESK_SRC:-git+https://github.com/esploro-group/shadowdesk}"
OUT="${DEMO_TRANSCRIPT:-}"
[ -n "$OUT" ] && : > "$OUT"
export PATH="$HOME/.local/bin:$PATH"
cd "$HOME"

# step CAPTION SHOWN [RUN]: print a caption and the command as typed, run it
# (RUN if given, else SHOWN) and, when recording, save the output and its time.
step() {
  local caption="$1" shown="$2" run="${3:-$2}" t0 t1 output status
  printf '\n\033[33m# %s\033[0m\n\033[1m$ %s\033[0m\n' "$caption" "$shown"
  t0=$(date +%s.%N)
  set +e
  output=$(bash -c "$run" 2>&1)
  status=$?
  set -e
  t1=$(date +%s.%N)
  printf '%s\n' "$output"
  if [ -n "$OUT" ]; then
    python3 -I -c 'import json,sys; print(json.dumps({"caption": sys.argv[1], "command": sys.argv[2], "output": sys.argv[3], "seconds": float(sys.argv[5]) - float(sys.argv[4]), "status": int(sys.argv[6])}))' \
      "$caption" "$shown" "$output" "$t0" "$t1" "$status" >> "$OUT"
  fi
  [ "$status" -eq 0 ] || { echo "step failed: $shown" >&2; exit "$status"; }
}

# note TEXT: a closing caption, printed and recorded.
note() {
  printf '\n\033[33m# %s\033[0m\n' "$1"
  if [ -n "$OUT" ]; then
    python3 -I -c 'import json,sys; print(json.dumps({"caption": sys.argv[1]}))' "$1" >> "$OUT"
  fi
}

step "Install the command (once)" \
  "uv tool install --python 3.12 git+https://github.com/esploro-group/shadowdesk" \
  "uv tool install --python 3.12 '$SRC' 2>&1 | grep -E '^(Resolved|Installed)'"

step "Fetch every component at its pinned version, and wire them into a desk" \
  "shadowdesk setup"

step "Every component: installed, version, pin, and a check that it works" \
  "shadowdesk doctor"

step "From here on, offline. Simulate the stack desk on SYNTHETIC data" \
  "shadowdesk sim ~/.shadowdesk/desk/stack.yaml --out runs"

step "Check the hash-chained journal and the proof records it references" \
  "shadowdesk verify runs/crypto-model"

step "The knowledge base: full-text search finds the regulation setup pinned from lexcore" \
  "shadowdesk kb search ~/.shadowdesk/desk/stack.yaml manipulation"

step "The entry itself: provision id, SHA-256, licence and source; every decision cites it" \
  "cat ~/.shadowdesk/desk/knowledge/artefact/lexcore-eurlex-32023r1114-art91-1.md"

step "The MCP server Claude Code and Codex use: its tools, over stdio" \
  "shadowdesk mcp --list-tools"

note "Add it to Claude Code: claude mcp add --scope user shadowdesk -- shadowdesk mcp"
note "Or to Codex: codex mcp add shadowdesk -- shadowdesk mcp"
note "Not investment advice. shadowdesk is software you run yourself; it is not a fund, adviser or broker."

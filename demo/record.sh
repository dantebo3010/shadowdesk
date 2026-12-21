#!/usr/bin/env bash
# Re-record demo/shadowdesk-demo.svg: run demo/demo.sh in a fresh, empty HOME,
# then render the transcript. Needs uv, Python 3.12, cargo and Go on PATH.
#
#   bash demo/record.sh            (or: make demo)
#
# SHADOWDESK_SRC chooses what gets installed: this checkout by default, so the
# recording shows the code in front of you. The install line on screen is the
# README's (from GitHub).
set -euo pipefail

REPO=$(cd "$(dirname "$0")/.." && pwd)
WORK=${DEMO_WORK:-$(mktemp -d -t shadowdesk-demo.XXXXXX)}
mkdir -p "$WORK/home"

# Keep the build caches of the real HOME (an empty HOME would fetch them again).
export UV_CACHE_DIR=${UV_CACHE_DIR:-$HOME/.cache/uv}
export UV_PYTHON_DOWNLOADS=never
export RUSTUP_HOME=${RUSTUP_HOME:-$HOME/.rustup}
export CARGO_HOME=${CARGO_HOME:-$HOME/.cargo}
if command -v go >/dev/null; then
  export GOMODCACHE=${GOMODCACHE:-$(go env GOMODCACHE)} GOCACHE=${GOCACHE:-$(go env GOCACHE)}
  export GOPATH=${GOPATH:-$(go env GOPATH)}
fi
unset SHADOWDESK_HOME SHADOWDESK_CONFIG UV_TOOL_DIR UV_TOOL_BIN_DIR VIRTUAL_ENV

export SHADOWDESK_SRC=${SHADOWDESK_SRC:-$REPO}
export DEMO_TRANSCRIPT="$WORK/transcript.jsonl"
HOME="$WORK/home" bash "$REPO/demo/demo.sh"
python3 -I "$REPO/demo/render_svg.py" "$DEMO_TRANSCRIPT" "$REPO/demo/shadowdesk-demo.svg" "$WORK/home"
echo "transcript: $DEMO_TRANSCRIPT"

#!/usr/bin/env bash
# Step 2 of developer setup: install and check the tools a development session needs:
# git, Python 3.10+, pixi, the GitHub CLI (signed in), and graphify (with its
# /graphify skill and the workspace's Claude Code hooks). Then build the
# example-device pixi environment.
#
# Usage: utils/scripts/install-tools.sh   (after setup-workspace.sh)
# Safe to re-run: anything already installed is only checked.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$(dirname "$SCRIPT_DIR")")"
OS="$(uname -s)"
problems=""

ok()   { printf '  %-10s %s\n' "$1" "$2"; }
bad()  { printf '  %-10s %s\n' "$1" "$2" >&2; problems="$problems $1"; }
have() { command -v "$1" >/dev/null 2>&1; }

echo "Workspace: $ROOT"
echo

# git
if have git; then ok git "$(git --version)"; else bad git "missing: install git first"; fi

# Python 3.10+ (graphify needs it)
PY=""
for c in python3 python; do
  if have "$c" && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then PY="$c"; break; fi
done
if [ -n "$PY" ]; then ok python "$($PY --version 2>&1)"; else bad python "Python 3.10+ not found"; fi

# pixi
if ! have pixi; then
  echo "  pixi       installing..."
  curl -fsSL https://pixi.sh/install.sh | bash
  export PATH="$HOME/.pixi/bin:$PATH"
fi
if have pixi; then ok pixi "$(pixi --version)"; else bad pixi "install failed: see https://pixi.sh"; fi

# GitHub CLI
if ! have gh; then
  if [ "$OS" = "Darwin" ] && have brew; then
    echo "  gh         installing with Homebrew..."
    brew install gh
  elif have conda; then
    echo "  gh         installing with conda..."
    conda install -y -c conda-forge gh
  fi
fi
if have gh; then
  ok gh "$(gh --version | head -1)"
  if ! gh auth status >/dev/null 2>&1; then
    echo "  gh         not signed in; starting gh auth login"
    gh auth login
  fi
  if gh auth status >/dev/null 2>&1; then ok gh "signed in"; else bad gh "not signed in: run gh auth login"; fi
else
  bad gh "missing: see https://cli.github.com"
fi

# graphify (PyPI package name is graphifyy; the command is graphify)
if ! have graphify; then
  echo "  graphify   installing..."
  if have pipx; then pipx install graphifyy
  elif have uv; then uv tool install graphifyy
  elif [ -n "$PY" ]; then "$PY" -m pip install --user graphifyy || "$PY" -m pip install --user --break-system-packages graphifyy
  fi
  hash -r
fi
if have graphify; then
  ok graphify "$(command -v graphify)"
  graphify install >/dev/null && ok graphify "/graphify skill installed for Claude Code" \
    || bad graphify "graphify install failed"
else
  bad graphify "not on PATH after install: add your pip/pipx bin folder to PATH and re-run"
fi

# Workspace hooks: make Claude Code consult the graph before grep/read.
# Written here, not tracked, because the graphify path differs per machine.
if have graphify; then
  G="$(command -v graphify)"
  mkdir -p "$ROOT/.claude"
  S="$ROOT/.claude/settings.json"
  if [ -e "$S" ] && ! grep -q 'graphify hook-guard' "$S"; then
    bad hooks ".claude/settings.json exists without graphify hooks; add them by hand (see utils/scripts/install-tools.sh)"
  else
    cat > "$S" <<JSON
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Bash|Grep", "hooks": [ { "type": "command", "command": "$G hook-guard search", "timeout": 10 } ] },
      { "matcher": "Read|Glob", "hooks": [ { "type": "command", "command": "$G hook-guard read", "timeout": 10 } ] }
    ],
    "SessionStart": [
      { "matcher": "compact", "hooks": [ { "type": "command", "command": "$G hook-guard compact", "timeout": 10 } ] }
    ]
  }
}
JSON
    ok hooks ".claude/settings.json points at $G"
  fi
fi

# example-device environment
if have pixi && [ -f "$ROOT/example-device/pixi.toml" ]; then
  echo "  pixi env   installing example-device environment..."
  if (cd "$ROOT/example-device" && pixi install >/dev/null); then ok "pixi env" "example-device ready"
  else bad "pixi env" "pixi install failed in example-device"; fi
fi

echo
if [ -n "$problems" ]; then
  echo "Needs attention:$problems" >&2
  exit 1
fi
echo "Tools ready. Next: git config --global orchestra.member <your dev-log folder>"
echo "Then build the graph once from $ROOT: open Claude Code there and run /graphify ."

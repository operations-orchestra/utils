#!/usr/bin/env bash
# Step 1 of developer setup: put every Operations Orchestra repository side by side
# in one workspace folder, and install the workspace-level files (CLAUDE.md,
# .graphifyignore) that live in no repository of their own.
#
# Usage (from a fresh folder):
#   mkdir operations-orchestra && cd operations-orchestra
#   git clone git@github.com:operations-orchestra/utils.git
#   utils/scripts/setup-workspace.sh
#
# Options:
#   --https   clone over HTTPS instead of SSH
#   --force   overwrite workspace files that differ from the tracked copies
#
# Safe to re-run: existing checkouts are left alone and only reported.
set -euo pipefail

ORG="operations-orchestra"
REPOS="aggregator anonymizer dev-log example-device orchestrator record sparsifier summarizer utils"

PROTOCOL="ssh"
FORCE=0
for arg in "$@"; do
  case "$arg" in
    --https) PROTOCOL="https" ;;
    --force) FORCE=1 ;;
    -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UTILS_DIR="$(dirname "$SCRIPT_DIR")"
ROOT="$(dirname "$UTILS_DIR")"
TEMPLATES="$UTILS_DIR/workspace"

command -v git >/dev/null || { echo "git is not installed" >&2; exit 1; }

url_for() {
  if [ "$PROTOCOL" = "https" ]; then
    echo "https://github.com/$ORG/$1.git"
  else
    echo "git@github.com:$ORG/$1.git"
  fi
}

echo "Workspace: $ROOT"
echo
failed=""
for repo in $REPOS; do
  dir="$ROOT/$repo"
  if [ -d "$dir/.git" ]; then
    printf '  %-15s present  (branch %s)\n' "$repo" "$(git -C "$dir" branch --show-current)"
  elif [ -e "$dir" ]; then
    printf '  %-15s EXISTS BUT IS NOT A GIT CHECKOUT, skipped\n' "$repo"
    failed="$failed $repo"
  else
    printf '  %-15s cloning...\n' "$repo"
    if ! git clone --quiet "$(url_for "$repo")" "$dir"; then
      printf '  %-15s CLONE FAILED\n' "$repo"
      failed="$failed $repo"
    fi
  fi
done

echo
for f in CLAUDE.md .graphifyignore; do
  src="$TEMPLATES/$f"
  dst="$ROOT/$f"
  if [ ! -e "$dst" ]; then
    cp "$src" "$dst"; echo "  $f installed"
  elif cmp -s "$src" "$dst"; then
    echo "  $f up to date"
  elif [ "$FORCE" = 1 ]; then
    cp "$src" "$dst"; echo "  $f replaced (--force)"
  else
    echo "  $f differs from utils/workspace/$f; kept yours (re-run with --force to replace)"
  fi
done

echo
if [ -n "$failed" ]; then
  echo "Not set up:$failed" >&2
  [ "$PROTOCOL" = "ssh" ] && echo "If SSH keys are not set up for GitHub, re-run with --https." >&2
  exit 1
fi
echo "Workspace ready. Next: utils/scripts/install-tools.sh"

"""setup-workspace.sh clones every repository the workspace needs (summarizer-text step 1)."""
from __future__ import annotations

import re
from pathlib import Path

UTILS = Path(__file__).resolve().parents[1]
SCRIPT = (UTILS / "scripts/setup-workspace.sh").read_text()


def _repos() -> set[str]:
    return set(re.search(r'^REPOS="([^"]*)"', SCRIPT, re.M).group(1).split())


def test_record_is_cloned():
    assert "record" in _repos()


def test_every_repository_the_image_admits_is_cloned():
    admitted = re.findall(r"^!([a-z-]+)/$", (UTILS / "Dockerfile.dockerignore").read_text(), re.M)
    assert admitted and set(admitted) <= _repos()

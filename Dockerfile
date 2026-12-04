# syntax=docker/dockerfile:1.7
# ─────────────────────────────────────────────────────────────────────────────
#  Operations Orchestra: one image holding every Orchestra package.
#
#  Build context is the operations-orchestra/ directory (the parent of this repo),
#  so all sibling repositories are visible. From operations-orchestra/:
#
#    docker build -f utils/Dockerfile -t operations-orchestra .
#
#  What goes into the image is decided by utils/Dockerfile.dockerignore, which is
#  an allowlist: only the component repositories' code. The shift list, the people
#  directory and overlay, model weights, dev-log, planning/ and graphify-out/ are
#  never copied in. They are mounted at run time (see docker-compose.yml).
#
#  The environment is built from example-device/pixi.lock (--locked), so the image
#  holds exactly the versions the tests run with.
# ─────────────────────────────────────────────────────────────────────────────

# Keep equal to the pixi that wrote example-device/pixi.lock (`pixi --version`):
# a different pixi may judge the lock file out of date and refuse --locked.
ARG PIXI_VERSION=0.84.2

# ── Build stage: solve nothing, install the locked environment ──────────────
FROM ghcr.io/prefix-dev/pixi:${PIXI_VERSION} AS build

WORKDIR /opt/orchestra
# The editable package in pixi.toml needs its sources, so copy the tree first.
COPY . .

WORKDIR /opt/orchestra/example-device
RUN pixi install --locked -e default

# A shell-hook activates the environment (incl. PYTHONPATH to every sibling
# repository, from [activation.env]) without needing pixi at run time.
RUN pixi shell-hook --locked -e default -s bash > /opt/orchestra/shell-hook.sh \
 && printf '#!/bin/bash\nset -e\nsource /opt/orchestra/shell-hook.sh\nexec "$@"\n' \
      > /opt/orchestra/entrypoint.sh \
 && chmod 0755 /opt/orchestra/entrypoint.sh

# Fail the build early if a package cannot be imported, a spaCy pipeline
# (en_core_web_sm, and en_core_web_trf, the Pass 2 default, both pinned in
# pixi.lock) does not load, torch is not the CPU build, or the suite is red.
RUN bash -c 'source /opt/orchestra/shell-hook.sh \
 && python -c "import record, utils, aggregator, anonymizer, summarizer, sparsifier, orchestrator, adapters.base, rapidfuzz, yaml, spacy, torch, spacy_curated_transformers" \
 && python -c "import spacy; spacy.load(\"en_core_web_sm\"); spacy.load(\"en_core_web_trf\")" \
 && python -c "import torch; assert not torch.cuda.is_available()" \
 && pytest -q -p no:cacheprovider'

# ── Runtime stage: no pixi, no compilers ────────────────────────────────────
FROM ubuntu:24.04 AS runtime

# Same path as in the build stage: the editable install and the shell-hook
# refer to /opt/orchestra.
COPY --from=build /opt/orchestra /opt/orchestra

# Run as an unprivileged user. Mount points for run-time data are created empty
# and owned by that user; the real data is mounted read-only over them.
RUN useradd --create-home --uid 10001 orchestra \
 && mkdir -p /run/orchestra/shiftlist /run/orchestra/oncall /run/orchestra/people /models \
 && chown -R orchestra:orchestra /run/orchestra

ENV ORCHESTRA_SHIFTLIST=/run/orchestra/shiftlist \
    ORCHESTRA_ONCALL=/run/orchestra/oncall \
    ORCHESTRA_PEOPLE=/run/orchestra/people \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER orchestra
WORKDIR /opt/orchestra/example-device

ENTRYPOINT ["/opt/orchestra/entrypoint.sh"]
CMD ["bash"]

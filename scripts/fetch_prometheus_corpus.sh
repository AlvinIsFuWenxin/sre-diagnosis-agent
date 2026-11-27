#!/usr/bin/env bash
# Fetch the pinned Prometheus docs (Apache-2.0) into corpus/prometheus-docs.
# The files are untrusted data: read them, never run anything from them. See docs/corpus.md.
set -euo pipefail

SHA=a8a024746f7022f015a005c3fa58e64e08ac545a
DEST="$(cd "$(dirname "$0")/.." && pwd)/corpus/prometheus-docs"

if [ ! -d "$DEST/.git" ]; then
  [ -e "$DEST" ] && { echo "$DEST exists but is not a checkout; remove it first" >&2; exit 1; }
  mkdir -p "$DEST"
  git -C "$DEST" init -q
  git -C "$DEST" remote add origin https://github.com/prometheus/docs.git
fi
git -C "$DEST" sparse-checkout set --cone docs
if [ "$(git -C "$DEST" rev-parse HEAD 2>/dev/null || true)" != "$SHA" ]; then
  timeout 180 git -C "$DEST" fetch -q --depth 1 --filter=blob:none origin "$SHA"
  git -C "$DEST" checkout -q FETCH_HEAD
fi
echo "at $(git -C "$DEST" rev-parse HEAD)"

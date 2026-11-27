#!/usr/bin/env bash
# Fetch the pinned Kubernetes docs subset (CC BY 4.0) into corpus/k8s-website.
# The files are untrusted data: read them, never run anything from them. See docs/corpus.md.
set -euo pipefail

SHA=61712ddb619690242534e6e86bb5646c88f16c2e
DEST="$(cd "$(dirname "$0")/.." && pwd)/corpus/k8s-website"
PATHS=(
  content/en/docs/tasks/debug
  content/en/docs/concepts/workloads/pods
  content/en/docs/concepts/configuration
)

if [ -d "$DEST/.git" ] && [ "$(git -C "$DEST" rev-parse HEAD 2>/dev/null || true)" = "$SHA" ]; then
  echo "already at $SHA"; exit 0
fi
if [ -e "$DEST" ]; then
  echo "$DEST exists but is not at $SHA; remove it first" >&2; exit 1
fi

mkdir -p "$DEST"
git -C "$DEST" init -q
git -C "$DEST" remote add origin https://github.com/kubernetes/website.git
git -C "$DEST" sparse-checkout set --cone "${PATHS[@]}"
timeout 180 git -C "$DEST" fetch -q --depth 1 --filter=blob:none origin "$SHA"
git -C "$DEST" checkout -q FETCH_HEAD
echo "fetched $(git -C "$DEST" rev-parse HEAD)"

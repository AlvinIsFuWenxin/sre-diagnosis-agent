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
  content/zh-cn/docs/tasks/debug
  content/en/docs/concepts/workloads/controllers  # only deployment.md is ingested (see docs/corpus.md)
)

if [ ! -d "$DEST/.git" ]; then
  [ -e "$DEST" ] && { echo "$DEST exists but is not a checkout; remove it first" >&2; exit 1; }
  mkdir -p "$DEST"
  git -C "$DEST" init -q
  git -C "$DEST" remote add origin https://github.com/kubernetes/website.git
fi
git -C "$DEST" sparse-checkout set --cone "${PATHS[@]}"
if [ "$(git -C "$DEST" rev-parse HEAD 2>/dev/null || true)" != "$SHA" ]; then
  timeout 180 git -C "$DEST" fetch -q --depth 1 --filter=blob:none origin "$SHA"
  git -C "$DEST" checkout -q FETCH_HEAD
else
  timeout 180 git -C "$DEST" checkout -q HEAD  # materialise newly added sparse paths
fi
echo "at $(git -C "$DEST" rev-parse HEAD)"

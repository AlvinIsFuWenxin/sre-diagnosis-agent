#!/usr/bin/env bash
# Index this project's own docs and code for the `agent` topic (table chunks_agent_self).
# Only fixed paths are copied (README, docs, topics, src); .env files and everything else stay out.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
stage=corpus/self
rm -rf "$stage" && mkdir -p "$stage"
cp README.md "$stage/README.md"
cp -R docs "$stage/docs" && find "$stage/docs" -type f ! -name '*.md' -delete
cp -R topics "$stage/topics"
mkdir -p "$stage/src" && (cd src && find sre_agent -name '*.py' -print0 | while IFS= read -r -d '' f; do mkdir -p "../$stage/src/$(dirname "$f")"; cp "$f" "../$stage/src/$f"; done)
# Refuse to index anything that looks like a credential.
if grep -rIlE '((sk|pk)-lf-[0-9a-f]{8,}|LF_[A-Z_]+=[0-9a-f]{8,}|api[_-]?key *= *["'"'"'][A-Za-z0-9]{16,})' "$stage"; then
  echo "refusing: possible credential in the staged files" >&2; exit 1
fi
timeout 900 uv run python -m sre_agent.ingest_cli "$stage" --table "chunks_agent_self${TABLE_SUFFIX:-}" --suffix .md --suffix .py --suffix .toml

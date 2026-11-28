#!/usr/bin/env bash
# Rebuild every topic table with one embedding model into tables named <table><SUFFIX>.
#   ./scripts/ingest_all.sh _bge bge-m3 1024
# Needs the corpus checkouts (scripts/fetch_*.sh) and the model pulled in Ollama. Safe to rerun.
set -euo pipefail
suffix="${1:?suffix, e.g. _bge}"; model="${2:?embedding model}"; dim="${3:?embedding dimension}"
root="$(cd "$(dirname "$0")/.." && pwd)"; cd "$root"
export SRE_AGENT_EMBEDDING_MODEL="$model" SRE_AGENT_EMBEDDING_DIM="$dim"
ingest() { timeout 1800 uv run python -m sre_agent.ingest_cli "$@"; }
ingest corpus/k8s-website/content/en/docs --format hugo \
  --subdir tasks/debug --subdir concepts/workloads/pods --subdir concepts/configuration \
  --url-base https://kubernetes.io/docs --table "chunks_sre_docs$suffix" --meta domain=kubernetes --meta lang=en
ingest corpus/prometheus-docs/docs --format hugo \
  --subdir concepts --subdir guides --subdir instrumenting --subdir introduction --subdir operating \
  --subdir practices --subdir tutorials --subdir visualization \
  --url-base https://prometheus.io/docs --table "chunks_sre_docs$suffix" --meta domain=prometheus --meta lang=en
stage=corpus/k8s-deployment-only; rm -rf "$stage"; mkdir -p "$stage/concepts/workloads/controllers"
cp corpus/k8s-website/content/en/docs/concepts/workloads/controllers/deployment.md "$stage/concepts/workloads/controllers/"
ingest "$stage" --format hugo --subdir concepts/workloads/controllers --url-base https://kubernetes.io/docs \
  --table "chunks_sre_docs$suffix" --meta domain=kubernetes --meta lang=en
TABLE_SUFFIX="$suffix" ./scripts/ingest_self.sh

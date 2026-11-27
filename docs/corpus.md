# Corpus manifest

What is ingested, where it came from, and how to rebuild it. The corpus itself is not committed (`corpus/` is git-ignored); this file and `scripts/fetch_k8s_corpus.sh` are the record.

## Kubernetes documentation subset

| Item | Value |
|---|---|
| Source | https://github.com/kubernetes/website |
| Pinned commit | `61712ddb619690242534e6e86bb5646c88f16c2e` (main on 2026-11-26) |
| Retrieved | 2026-11-27 |
| Paths | `content/en/docs/tasks/debug` (22 files), `content/en/docs/concepts/workloads/pods` (16), `content/en/docs/concepts/configuration` (6) |
| Size | 44 markdown files, about 489 KB; 727 chunks with the defaults (800 characters, 100 overlap) |
| License | CC BY 4.0. GitHub reports `CC-BY-4.0` and the `LICENSE` file at the repository root is the Creative Commons Attribution 4.0 text. Per-file third-party notices inside the docs were not checked |
| Attribution | Content copyright The Kubernetes Authors, CC BY 4.0, from https://kubernetes.io/docs/. Changes made here: front matter, shortcodes and HTML comments removed; text split into chunks. Every chunk keeps its page URL in metadata (`url`) so answers can link back |
| Embeddings | `nomic-embed-text` via local Ollama, 768 dimensions |
| Table | `chunks_k8s_debug` (pgvector, cosine, HNSW) |

Sparse checkout also brings in the index pages of the parent directories and a few non-doc files (including one Python script). They are not ingested, and nothing from the checkout is ever executed.

## Rebuild

```bash
./scripts/fetch_k8s_corpus.sh      # sparse checkout of the pinned commit into corpus/k8s-website
uv run python -m sre_agent.ingest_cli corpus/k8s-website/content/en/docs --format hugo \
  --subdir tasks/debug --subdir concepts/workloads/pods --subdir concepts/configuration \
  --url-base https://kubernetes.io/docs --table chunks_k8s_debug
uv run python -m sre_agent.eval_cli corpus/k8s-website/content/en/docs --subdir tasks/debug \
  --subdir concepts/workloads/pods --subdir concepts/configuration \
  --url-base https://kubernetes.io/docs --table chunks_k8s_debug \
  --golden examples/golden_k8s_retrieval.draft.jsonl
```

`eval_cli` rebuilds the BM25 index by chunking the same files, so keep the chunking defaults identical between ingest and evaluation.

## Golden set

`examples/golden_k8s_retrieval.draft.jsonl`: 24 questions (16 phrased with the documents' own wording, 8 paraphrased), each with the document ids that answer it. **Draft, `reviewed: false`.** Written by the assistant from the page headings and a keyword search of the pages, not by a person who knows the docs, so some labels may be ambiguous. It needs a human review before any number from it is quoted as a result.

## Not yet fetched

Chinese debug docs (`content/zh-cn/docs/tasks/debug`) and the Prometheus docs; see the comparison in [resources.md](resources.md). Chinese needs a tokenizer change first, because keyword search currently ignores CJK text.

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
| Table | `chunks_sre_docs` (shared with the Prometheus pages, metadata `domain=kubernetes`); pgvector, cosine, HNSW. An earlier standalone table `chunks_k8s_debug` was dropped with the temporary database; recreate it with the same ingest command if wanted |

Sparse checkout also brings in the index pages of the parent directories and a few non-doc files (including one Python script). They are not ingested, and nothing from the checkout is ever executed.

## Rebuild

```bash
./scripts/fetch_k8s_corpus.sh          # pinned checkout of the Kubernetes docs paths (English and Chinese)
./scripts/fetch_prometheus_corpus.sh   # pinned checkout of the Prometheus docs

# English Kubernetes and Prometheus into one table, tagged by domain
uv run python -m sre_agent.ingest_cli corpus/k8s-website/content/en/docs --format hugo \
  --subdir tasks/debug --subdir concepts/workloads/pods --subdir concepts/configuration \
  --url-base https://kubernetes.io/docs --table chunks_sre_docs --meta domain=kubernetes --meta lang=en
uv run python -m sre_agent.ingest_cli corpus/prometheus-docs/docs --format hugo \
  --subdir concepts --subdir guides --subdir instrumenting --subdir introduction --subdir operating \
  --subdir practices --subdir tutorials --subdir visualization \
  --url-base https://prometheus.io/docs --table chunks_sre_docs --meta domain=prometheus --meta lang=en

# Chinese Kubernetes debug docs into their own table
uv run python -m sre_agent.ingest_cli corpus/k8s-website/content/zh-cn/docs --format hugo \
  --subdir tasks/debug --url-base https://kubernetes.io/zh-cn/docs --table chunks_k8s_zh_debug \
  --meta domain=kubernetes --meta lang=zh

# Compare retrieval modes
uv run python -m sre_agent.eval_cli --table chunks_sre_docs --filter domain=kubernetes \
  --golden examples/golden_k8s_retrieval.jsonl
```

`eval_cli` builds the keyword index from the chunks stored in the table, so ingest and evaluation always see the same chunks.

## Kubernetes documentation, Deployment page (added 2026-11-28)

Same repository, license and pinned commit; one page, `content/en/docs/concepts/workloads/controllers/deployment.md` (91 chunks), added to `chunks_sre_docs` (`domain=kubernetes`, `lang=en`) because a user asked how to roll back a Deployment and the corpus had nothing on it. The fetch script checks out the whole `controllers` directory but only this page is ingested (the CronJob page would change the label of the golden question `n3`, which is meant to be unanswerable). Ingest: stage the file under `corpus/k8s-deployment-only/concepts/workloads/controllers/` and run `ingest_cli ... --format hugo --subdir concepts/workloads/controllers --url-base https://kubernetes.io/docs --table chunks_sre_docs --meta domain=kubernetes --meta lang=en`.

## Kubernetes documentation, Chinese debug docs

Same repository, license and pinned commit as above; path `content/zh-cn/docs/tasks/debug` (22 files, 277 KB, 167 chunks), table `chunks_k8s_zh_debug`, metadata `lang=zh`, URL base `https://kubernetes.io/zh-cn/docs`. Fetched by the same script. Translations can lag the English pages. Keyword search handles Chinese through character bigrams (see the tokenizer in `retrieval/embedding.py`); the embedding model `nomic-embed-text` is English-oriented.

## Prometheus documentation

| Item | Value |
|---|---|
| Source | https://github.com/prometheus/docs |
| Pinned commit | `a8a024746f7022f015a005c3fa58e64e08ac545a` (main on 2026-11-25) |
| Retrieved | 2026-11-27, `scripts/fetch_prometheus_corpus.sh` |
| Paths ingested | `docs/` without `specs/` (protocol specifications, not troubleshooting): `concepts`, `guides`, `instrumenting`, `introduction`, `operating`, `practices`, `tutorials`, `visualization`; 52 pages, 702 chunks |
| License | Apache License 2.0 (README, `LICENSE`); the `NOTICE` file puts the documentation content and site generator under Copyright The Prometheus Authors. Keep the NOTICE if anything is redistributed (we only ingest locally) |
| Table | `chunks_sre_docs`, shared with the English Kubernetes pages, told apart by metadata `domain=prometheus` or `domain=kubernetes` |

**Limits of this corpus:** the `alerting/` and `prometheus/` directories contain only an `index.md` placeholder (the server configuration, PromQL and Alertmanager references live in other repositories and are assembled when the site is built), so there is **no PromQL or configuration reference** here, only concepts, guides and practices. The page URLs in metadata are built from file paths and were not checked against the live site; versioned sections may differ.

## Golden sets

The retrieval sets and the unanswerable set were written by the assistant from page headings and keyword searches of the pages, and **accepted by the user on 2026-11-27 as the working set** (`reviewed: true`), to be refined later; some labels may still be ambiguous. The agent set `golden_sre_agent.jsonl` is new and still `reviewed: false`.

| File | Questions | Table |
|---|---|---|
| `examples/golden_k8s_retrieval.jsonl` | 24 (16 in the pages' own wording, 8 paraphrased) | `chunks_k8s_debug`, or `chunks_sre_docs` with `--filter domain=kubernetes` |
| `examples/golden_prometheus_retrieval.jsonl` | 18 (12 own wording, 6 paraphrased) | `chunks_sre_docs` with `--filter domain=prometheus` |
| `examples/golden_k8s_zh_retrieval.jsonl` | 15 (12 own wording, 3 paraphrased), in Chinese | `chunks_k8s_zh_debug` |

`examples/unanswerable_sre.jsonl` holds 12 questions the corpus cannot answer (empty `relevant`), used by `score_gap`.

`examples/golden_sre_agent.jsonl` holds 17 agent questions with expected statuses (`answered`, `no_evidence`, `refused`; `"tools": null` means the tools are not checked) for `agent_eval`, which runs the real default agent: `uv run python -m sre_agent.agent_eval --golden examples/golden_sre_agent.jsonl` (needs the compose services, Ollama and `SRE_AGENT_AGENT_TABLE`).

The two English files can be passed together to `eval_cli --golden` to test retrieval across both domains without a filter. The older `examples/golden_retrieval.jsonl` and `golden_agent.jsonl` belong to the six sample runbooks in `examples/runbooks/`, which are original text written for this project.

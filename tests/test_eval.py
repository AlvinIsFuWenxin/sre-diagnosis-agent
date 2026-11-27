import json

from sre_agent.eval import (
    GoldenCase,
    evaluate_retrieval,
    format_table,
    hit_rate_at_k,
    load_golden,
    mrr,
)
from sre_agent.retrieval import (
    BM25Index,
    Document,
    HashEmbedder,
    HybridRetriever,
    InMemoryVectorStore,
    chunk_document,
)

DOCS = [
    Document("oom", "OOMKilled means the container exceeded its memory limit."),
    Document("crash", "CrashLoopBackOff means the container keeps exiting."),
    Document("pg", "Postgres replication lag grows when the replica is overloaded."),
]
CASES = [
    GoldenCase("c1", "memory limit exceeded", {"oom"}),
    GoldenCase("c2", "replication lag replica", {"pg"}),
    GoldenCase("c3", "container keeps exiting", {"crash"}),
]


def retriever() -> HybridRetriever:
    chunks = [c for d in DOCS for c in chunk_document(d)]
    embedder = HashEmbedder()
    store = InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    return HybridRetriever(embedder, store, BM25Index(chunks))


def test_hit_rate_and_mrr_from_known_ranks():
    ranked = {"a": ["x", "y"], "b": ["p", "q", "r"], "c": ["n"]}
    relevant = {"a": {"x"}, "b": {"r"}, "c": {"missing"}}

    assert hit_rate_at_k(ranked, relevant, k=3) == 2 / 3
    assert hit_rate_at_k(ranked, relevant, k=1) == 1 / 3
    assert mrr(ranked, relevant) == (1 + 1 / 3 + 0) / 3


def test_evaluate_retrieval_scores_every_mode_on_the_same_cases():
    reports = evaluate_retrieval(retriever(), CASES, k=3)

    assert set(reports) == {"vector", "keyword", "hybrid"}
    assert reports["hybrid"].hit_rate == 1.0
    assert reports["hybrid"].mrr == 1.0


def test_a_missed_case_is_listed_by_id():
    cases = [*CASES, GoldenCase("c4", "kubernetes scheduler preemption", {"nowhere"})]

    reports = evaluate_retrieval(retriever(), cases, k=3)

    assert reports["keyword"].missed == ["c4"]
    assert reports["keyword"].hit_rate == 3 / 4


def test_format_table_has_one_row_per_mode():
    table = format_table(evaluate_retrieval(retriever(), CASES, k=3), k=3)

    assert table.splitlines()[0] == "| mode | hit@3 | MRR |"
    assert [line.split("|")[1].strip() for line in table.splitlines()[2:]] == [
        "vector",
        "keyword",
        "hybrid",
    ]


def test_load_golden_reads_jsonl(tmp_path):
    path = tmp_path / "golden.jsonl"
    path.write_text(
        json.dumps({"id": "q1", "question": "why oom", "relevant": ["oom"], "category": "facts"})
        + "\n"
    )

    assert load_golden(path) == [GoldenCase("q1", "why oom", {"oom"}, "facts")]


def test_a_metadata_filter_limits_what_each_mode_can_find():
    docs = [
        Document(
            "oom", "OOMKilled means the container exceeded its memory limit.", {"kind": "k8s"}
        ),
        Document(
            "pg", "Postgres replication lag grows when the replica is overloaded.", {"kind": "db"}
        ),
    ]
    chunks = [c for d in docs for c in chunk_document(d)]
    embedder, store = HashEmbedder(), InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    retriever = HybridRetriever(embedder, store, BM25Index(chunks))
    case = [GoldenCase("c", "replica replication lag", {"pg"})]

    open_search = evaluate_retrieval(retriever, case, k=1)
    wrong_domain = evaluate_retrieval(retriever, case, k=1, filters={"kind": "k8s"})
    right_domain = evaluate_retrieval(retriever, case, k=1, filters={"kind": "db"})

    assert open_search["hybrid"].hit_rate == 1.0
    assert wrong_domain["hybrid"].hit_rate == 0.0
    assert right_domain["hybrid"].hit_rate == 1.0

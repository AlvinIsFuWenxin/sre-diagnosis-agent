import math

import pytest

from sre_agent.llm import FakeLLM, text_response
from sre_agent.retrieval import (
    BM25Index,
    Document,
    HashEmbedder,
    HybridRetriever,
    InMemoryVectorStore,
    chunk_document,
    rewrite_query,
    rrf,
)

DOCS = [
    Document("oom", "OOMKilled means the container exceeded its memory limit.", {"kind": "k8s"}),
    Document("crash", "CrashLoopBackOff means the container keeps exiting.", {"kind": "k8s"}),
    Document(
        "pg", "Postgres replication lag grows when the replica is overloaded.", {"kind": "db"}
    ),
]


def build(docs=DOCS, reranker=None):
    chunks = [c for d in docs for c in chunk_document(d)]
    embedder = HashEmbedder()
    store = InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    return HybridRetriever(embedder, store, BM25Index(chunks), reranker=reranker)


# chunking
def test_short_document_is_a_single_chunk_with_inherited_metadata():
    chunks = chunk_document(Document("d", "hello world", {"kind": "k8s"}))

    assert [(c.id, c.text, c.metadata) for c in chunks] == [("d#0", "hello world", {"kind": "k8s"})]


def test_long_document_is_split_on_paragraphs_within_the_size_limit():
    text = "\n\n".join(f"paragraph {i} " + "x" * 40 for i in range(10))

    chunks = chunk_document(Document("d", text), max_chars=120)

    assert len(chunks) > 1
    assert all(0 < len(c.text) <= 120 for c in chunks)
    assert [c.id for c in chunks] == [f"d#{i}" for i in range(len(chunks))]


def test_oversized_paragraph_is_hard_split_with_overlap():
    chunks = chunk_document(Document("d", "a" * 250), max_chars=100, overlap=20)

    assert all(len(c.text) <= 100 for c in chunks)
    assert len(chunks) == 3
    assert chunks[1].text[:20] == chunks[0].text[-20:]
    assert chunks[2].text[:20] == chunks[1].text[-20:]


# embedding
def test_hash_embedder_is_deterministic_and_unit_length():
    e = HashEmbedder(dim=32)
    a, b = e.embed(["memory limit exceeded"]), e.embed(["memory limit exceeded"])

    assert a == b
    assert len(a[0]) == 32
    assert math.isclose(sum(x * x for x in a[0]), 1.0)


# vector store
def test_vector_search_ranks_the_matching_chunk_first_and_honours_filters():
    r = build()

    top = r.search("memory limit", k=3, mode="vector")
    assert top[0].chunk.id == "oom#0"

    only_db = r.search("memory limit", k=3, mode="vector", filters={"kind": "db"})
    assert [h.chunk.id for h in only_db] == ["pg#0"]


# bm25
def test_bm25_prefers_the_document_with_the_rare_term():
    r = build()

    assert r.search("replication", k=3, mode="keyword")[0].chunk.id == "pg#0"
    assert r.search("zzz-not-present", k=3, mode="keyword") == []


# fusion
def test_rrf_rewards_agreement_between_rankings():
    fused = rrf([["a", "b"], ["b", "c"]])

    assert [i for i, _ in fused] == ["b", "a", "c"]


# hybrid
def test_hybrid_returns_hits_found_by_either_retriever():
    r = build()

    ids = [h.chunk.id for h in r.search("replication memory", k=3, mode="hybrid")]

    assert "pg#0" in ids and "oom#0" in ids


def test_reranker_has_the_final_say_on_order():
    class Reverse:
        def rerank(self, query, hits):
            return list(reversed(hits))

    plain = [h.chunk.id for h in build().search("container", k=3, mode="hybrid")]
    reranked = [
        h.chunk.id for h in build(reranker=Reverse()).search("container", k=3, mode="hybrid")
    ]

    assert reranked == list(reversed(plain))


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError, match="mode"):
        build().search("x", mode="telepathy")


# query rewriting
def test_rewrite_query_asks_the_llm_and_trims_the_reply():
    fake = FakeLLM([text_response("  pod OOMKilled memory limit \n")])

    assert rewrite_query(fake, "why does my pod keep dying") == "pod OOMKilled memory limit"
    assert "why does my pod keep dying" in fake.calls[0]["messages"][0]["content"]


# chinese text
def test_tokenize_keeps_ascii_words_and_splits_chinese_into_bigrams():
    from sre_agent.retrieval.embedding import tokenize

    assert tokenize("Pod 调试失败 OOM") == ["pod", "调试", "试失", "失败", "oom"]


def test_a_lone_chinese_character_is_kept_as_a_token():
    from sre_agent.retrieval.embedding import tokenize

    assert tokenize("a 的") == ["a", "的"]


def test_bm25_finds_chinese_documents():
    from sre_agent.retrieval import Chunk

    chunks = [
        Chunk("a#0", "a", "调试 Pod 的状态与日志"),
        Chunk("b#0", "b", "配置文件和密钥的使用"),
    ]

    assert (
        BM25Index(chunks).search("调试状态", k=1)[0].chunk.id == "a#0"
    )  # no ASCII word to lean on


# relevance gate
def test_a_minimum_vector_score_turns_off_topic_questions_into_no_results():
    chunks = [c for d in DOCS for c in chunk_document(d)]
    embedder = HashEmbedder()
    store = InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    gated = HybridRetriever(embedder, store, BM25Index(chunks), min_vector_score=0.2)
    open_ = HybridRetriever(embedder, store, BM25Index(chunks))

    assert gated.search("memory limit exceeded", k=3)[0].chunk.id == "oom#0"
    assert open_.search("zebra quantum violin", k=3) != []  # ungated search still returns something
    assert gated.search("zebra quantum violin", k=3) == []
    assert gated.search("zebra quantum violin", k=3, mode="vector") == []


def test_the_gate_does_not_apply_to_pure_keyword_search():
    chunks = [c for d in DOCS for c in chunk_document(d)]
    embedder = HashEmbedder()
    store = InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    gated = HybridRetriever(embedder, store, BM25Index(chunks), min_vector_score=0.99)

    assert gated.search("replication", k=1, mode="keyword")[0].chunk.id == "pg#0"

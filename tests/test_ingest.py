from sre_agent.retrieval import (
    BM25Index,
    HashEmbedder,
    HybridRetriever,
    InMemoryVectorStore,
    ingest,
    load_documents,
)


class CountingEmbedder(HashEmbedder):
    def __init__(self):
        super().__init__()
        self.batches: list[int] = []

    def embed(self, texts):
        self.batches.append(len(texts))
        return super().embed(texts)


def make_tree(root):
    (root / "oom.md").write_text("# OOMKilled\n\nThe container exceeded its memory limit.\n")
    (root / "sub").mkdir()
    (root / "sub" / "lag.txt").write_text("Replication lag grows when the replica is overloaded.")
    (root / "diagram.png").write_bytes(b"\x89PNG")
    (root / "empty.md").write_text("   \n")


def test_load_documents_reads_text_files_with_source_and_title(tmp_path):
    make_tree(tmp_path)

    docs = {d.id: d for d in load_documents(tmp_path)}

    assert set(docs) == {"oom", "sub/lag"}
    assert docs["oom"].metadata == {"source": "oom.md", "title": "OOMKilled"}
    assert docs["sub/lag"].metadata["title"] == "lag"


def test_ingest_embeds_in_batches_and_makes_the_corpus_searchable(tmp_path):
    make_tree(tmp_path)
    embedder, store = CountingEmbedder(), InMemoryVectorStore()

    report = ingest(load_documents(tmp_path), embedder, store, batch_size=1)

    assert (report.documents, len(report.chunks)) == (2, 2)
    assert embedder.batches == [1, 1]
    retriever = HybridRetriever(embedder, store, BM25Index(report.chunks))
    assert retriever.search("replication lag", k=1)[0].chunk.doc_id == "sub/lag"

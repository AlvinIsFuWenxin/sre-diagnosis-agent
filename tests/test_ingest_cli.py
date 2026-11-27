from sre_agent.ingest_cli import main
from sre_agent.retrieval import HashEmbedder, InMemoryVectorStore


def test_cli_ingests_a_directory_and_reports_counts(tmp_path, capsys):
    (tmp_path / "oom.md").write_text("# OOMKilled\n\nMemory limit exceeded.")
    store = InMemoryVectorStore()

    report = main([str(tmp_path)], embedder=HashEmbedder(), store=store)

    assert (report.documents, len(report.chunks)) == (1, 1)
    assert "ingested 1 documents, 1 chunks" in capsys.readouterr().out
    assert store.search(HashEmbedder().embed(["memory limit"])[0], k=1)[0].chunk.id == "oom#0"


def test_cli_fails_loudly_on_a_missing_directory(tmp_path, capsys):
    import pytest

    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path / "nope")], embedder=HashEmbedder(), store=InMemoryVectorStore())

    assert exc.value.code == 2

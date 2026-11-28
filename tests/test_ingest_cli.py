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


def test_cli_ingests_hugo_docs_from_chosen_subtrees_with_citable_urls(tmp_path):
    docs = tmp_path / "docs"
    (docs / "tasks" / "debug").mkdir(parents=True)
    (docs / "concepts").mkdir(parents=True)
    (docs / "tasks" / "debug" / "debug-pods.md").write_text(
        "---\ntitle: Debug Pods\n---\n\nA pod stuck in Pending cannot be scheduled.\n"
    )
    (docs / "concepts" / "skipped.md").write_text("---\ntitle: Skipped\n---\n\nNot wanted.\n")
    store = InMemoryVectorStore()

    report = main(
        [
            str(docs),
            "--format",
            "hugo",
            "--subdir",
            "tasks/debug",
            "--url-base",
            "https://kubernetes.io/docs",
        ],
        embedder=HashEmbedder(),
        store=store,
    )

    assert report.documents == 1
    hit = store.search(HashEmbedder().embed(["pod pending scheduled"])[0], k=1)[0]
    assert hit.chunk.metadata["url"] == "https://kubernetes.io/docs/tasks/debug/debug-pods/"


def test_cli_can_tag_every_document_with_extra_metadata(tmp_path):
    (tmp_path / "oom.md").write_text("# OOMKilled\n\nMemory limit exceeded.")
    store = InMemoryVectorStore()

    main([str(tmp_path), "--meta", "domain=kubernetes"], embedder=HashEmbedder(), store=store)

    hit = store.search(HashEmbedder().embed(["memory limit"])[0], k=1)[0]
    assert (
        hit.chunk.metadata["domain"] == "kubernetes" and hit.chunk.metadata["title"] == "OOMKilled"
    )


def test_cli_can_ingest_source_files_with_chosen_suffixes(tmp_path):
    (tmp_path / "guard.py").write_text('"""Refuse prompt injection before the model runs."""\n')
    (tmp_path / "notes.md").write_text("# Notes\n\nA note.")
    (tmp_path / "skip.json").write_text("{}")
    store = InMemoryVectorStore()

    report = main(
        [str(tmp_path), "--suffix", ".py", "--suffix", ".md"],
        embedder=HashEmbedder(),
        store=store,
    )

    assert report.documents == 2  # .json is not asked for

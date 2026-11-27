from pathlib import Path

from sre_agent.eval import load_agent_cases, load_golden
from sre_agent.retrieval import load_documents

EXAMPLES = Path(__file__).parent.parent / "examples"


def test_every_golden_retrieval_case_points_at_a_real_document():
    doc_ids = {d.id for d in load_documents(EXAMPLES / "runbooks")}
    cases = load_golden(EXAMPLES / "golden_retrieval.jsonl")

    assert len(doc_ids) == 6 and len(cases) == 12
    assert all(c.relevant <= doc_ids for c in cases)
    assert len({c.id for c in cases}) == len(cases)


def test_agent_cases_only_expect_tools_that_exist():
    cases = load_agent_cases(EXAMPLES / "golden_agent.jsonl")

    assert len(cases) == 8
    assert set().union(*(c.expected_tools for c in cases)) <= {"search_docs", "query_metrics"}


import pytest

CORPUS = Path(__file__).parent.parent / "corpus"


@pytest.mark.skipif(
    not (CORPUS / "k8s-website").exists(), reason="run scripts/fetch_*_corpus.sh first"
)
def test_every_draft_golden_label_points_at_a_document_that_the_loaders_produce():
    from sre_agent.retrieval import load_hugo_documents

    k8s = CORPUS / "k8s-website" / "content"
    sources = {
        "golden_k8s_retrieval.draft.jsonl": {
            d.id
            for d in load_hugo_documents(
                k8s / "en" / "docs",
                ["tasks/debug", "concepts/workloads/pods", "concepts/configuration"],
                "x",
            )
        },
        "golden_k8s_zh_retrieval.draft.jsonl": {
            d.id for d in load_hugo_documents(k8s / "zh-cn" / "docs", ["tasks/debug"], "x")
        },
    }
    prom = CORPUS / "prometheus-docs" / "docs"
    if prom.exists():
        subs = [
            "concepts",
            "guides",
            "instrumenting",
            "introduction",
            "operating",
            "practices",
            "tutorials",
            "visualization",
        ]
        sources["golden_prometheus_retrieval.draft.jsonl"] = {
            d.id for d in load_hugo_documents(prom, subs, "x")
        }

    for name, ids in sources.items():
        cases = load_golden(EXAMPLES / name)
        unknown = [(c.id, r) for c in cases for r in c.relevant if r not in ids]
        assert not unknown, f"{name}: labels with no matching document: {unknown}"
    assert load_golden(EXAMPLES / "unanswerable_sre.draft.jsonl")[0].relevant == set()

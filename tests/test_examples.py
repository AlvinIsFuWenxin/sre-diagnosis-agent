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

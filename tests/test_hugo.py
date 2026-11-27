from sre_agent.retrieval import clean_hugo, load_hugo_documents

PAGE = """---
reviewers:
- someone
title: Debug Pods
content_type: task
---

<!-- overview -->

Check the {{< glossary_tooltip text="Pod" term_id="pod" >}} first.

{{< note >}}
Remember to read the previous logs.
{{< /note >}}

{{% heading "prerequisites" %}}

{{% code_sample file="pods/example.yaml" %}}

<!-- body -->

## Steps

Run `kubectl describe pod`.
"""


def test_front_matter_becomes_a_title_and_leaves_the_body():
    title, body = clean_hugo(PAGE)

    assert title == "Debug Pods"
    assert body.startswith("# Debug Pods\n\n")
    assert "reviewers" not in body and "content_type" not in body


def test_shortcodes_and_comments_are_removed_but_their_text_is_kept():
    _, body = clean_hugo(PAGE)

    assert "Check the Pod first." in body  # glossary tooltip shows its text
    assert "Remember to read the previous logs." in body  # note block keeps its content
    for noise in ("{{", "}}", "<!--", "code_sample", "prerequisites"):
        assert noise not in body
    assert "## Steps" in body and "kubectl describe pod" in body
    assert "\n\n\n" not in body


def test_a_page_without_front_matter_has_no_title():
    title, body = clean_hugo("Just text.\n")

    assert title is None and body == "Just text.\n"


def make_tree(root):
    docs = root / "content" / "en" / "docs"
    (docs / "tasks" / "debug").mkdir(parents=True)
    (docs / "concepts" / "other").mkdir(parents=True)
    (docs / "tasks" / "debug" / "debug-pods.md").write_text(PAGE)
    (docs / "tasks" / "debug" / "_index.md").write_text(
        "---\ntitle: Monitoring, Logging, and Debugging\n---\nIntro.\n"
    )
    (docs / "concepts" / "other" / "skipped.md").write_text(
        "---\ntitle: Skipped\n---\nNot wanted.\n"
    )
    (docs / "_index.md").write_text("---\ntitle: Docs\n---\nRoot index.\n")
    return docs


def test_load_hugo_documents_reads_only_the_requested_subtrees(tmp_path):
    docs = make_tree(tmp_path)

    loaded = load_hugo_documents(docs, ["tasks/debug"], url_base="https://kubernetes.io/docs/")

    assert {d.id for d in loaded} == {"tasks/debug/debug-pods", "tasks/debug/_index"}


def test_documents_carry_title_source_and_a_citable_url(tmp_path):
    docs = make_tree(tmp_path)

    by_id = {
        d.id: d
        for d in load_hugo_documents(docs, ["tasks/debug"], url_base="https://kubernetes.io/docs/")
    }

    page = by_id["tasks/debug/debug-pods"]
    assert page.metadata == {
        "source": "tasks/debug/debug-pods.md",
        "title": "Debug Pods",
        "url": "https://kubernetes.io/docs/tasks/debug/debug-pods/",
    }
    assert page.text.startswith("# Debug Pods")
    assert by_id["tasks/debug/_index"].metadata["url"] == "https://kubernetes.io/docs/tasks/debug/"

import pytest

from sre_agent.topics import Topic, TopicNotFound, list_topics, load_topic


def write(root, name, body):
    (root / f"{name}.toml").write_text(body)


MINIMAL = """
name = "demo"
title = "Demo topic"
table = "chunks_demo"
"""


def test_the_shipped_sre_topic_has_the_settings_the_agent_used_before():
    topic = load_topic("sre")

    assert isinstance(topic, Topic)
    assert (topic.table, topic.min_vector_score) == ("chunks_sre_docs", 0.67)
    assert topic.tools == (
        "search_docs",
        "query_metrics",
        "kube_get_pods",
        "kube_describe_pod",
        "kube_pod_logs",
    )
    assert "won't guess" in topic.no_evidence_message
    assert topic.prompt == ""  # none on purpose, see topics/sre.toml


def test_optional_fields_have_sensible_defaults(tmp_path):
    write(tmp_path, "demo", MINIMAL)

    topic = load_topic("demo", root=tmp_path)

    assert topic.tools == ("search_docs",) and topic.min_vector_score is None
    assert topic.prompt == "" and "won't guess" in topic.no_evidence_message


def test_an_unknown_topic_raises(tmp_path):
    with pytest.raises(TopicNotFound, match="nope"):
        load_topic("nope", root=tmp_path)


def test_a_topic_without_a_table_is_rejected_with_a_clear_message(tmp_path):
    write(tmp_path, "bad", 'name = "bad"\ntitle = "No table"\n')

    with pytest.raises(ValueError, match="table"):
        load_topic("bad", root=tmp_path)


def test_the_file_name_and_the_declared_name_must_agree(tmp_path):
    write(tmp_path, "one", MINIMAL)  # declares name = "demo"

    with pytest.raises(ValueError, match="name"):
        load_topic("one", root=tmp_path)


def test_topics_are_listed_by_name_and_title(tmp_path):
    write(tmp_path, "demo", MINIMAL)
    write(tmp_path, "other", MINIMAL.replace("demo", "other").replace("Other topic", "x"))

    assert list_topics(root=tmp_path) == {"demo": "Demo topic", "other": "Demo topic"}


@pytest.mark.parametrize("bad", ["../etc/passwd", "a b", "UPPER", "x" * 40])
def test_topic_names_cannot_escape_the_topics_folder(bad, tmp_path):
    with pytest.raises(TopicNotFound):
        load_topic(bad, root=tmp_path)


def test_a_topic_can_name_concepts_and_an_intro_in_both_languages(tmp_path):
    (tmp_path / "t.toml").write_text(
        'name = "t"\ntitle = "T"\ntable = "x"\nconcepts = ["a", "b"]\nabout = "EN"\nabout_zh = "ZH"\n'
    )

    topic = load_topic("t", tmp_path)

    assert topic.concepts == ("a", "b") and (topic.about, topic.about_zh) == ("EN", "ZH")


def test_the_shipped_agent_topic_teaches_the_agent_from_its_own_files():
    topic = load_topic("agent")

    assert topic.table == "chunks_agent_self" and "search_docs" in topic.tools
    assert len(topic.concepts) >= 6 and topic.about and topic.about_zh
    assert topic.tools == ("search_docs",)  # no cluster tools when it teaches about itself


def test_a_topic_chooses_between_refusing_and_labelling_ungrounded_answers(tmp_path):
    (tmp_path / "a.toml").write_text('name = "a"\ntitle = "A"\ntable = "x"\n')
    (tmp_path / "b.toml").write_text('name = "b"\ntitle = "B"\ntable = "x"\nungrounded = "label"\n')

    assert (
        load_topic("a", tmp_path).ungrounded == "refuse"
    )  # the old strict behaviour is the default
    assert load_topic("b", tmp_path).ungrounded == "label"


def test_a_bad_ungrounded_value_is_rejected(tmp_path):
    (tmp_path / "c.toml").write_text('name = "c"\ntitle = "C"\ntable = "x"\nungrounded = "maybe"\n')

    with pytest.raises(ValueError, match="ungrounded"):
        load_topic("c", tmp_path)


def test_the_shipped_topics_label_instead_of_refusing():
    assert load_topic("sre").ungrounded == "label" and load_topic("agent").ungrounded == "label"


def test_the_relevance_gate_can_differ_per_embedding_model(tmp_path):
    (tmp_path / "g.toml").write_text(
        'name = "g"\ntitle = "G"\ntable = "x"\nmin_vector_score = 0.67\n[gates]\nbge-m3 = 0.58\n'
    )

    topic = load_topic("g", tmp_path)

    assert topic.gate_for("bge-m3") == 0.58
    assert topic.gate_for("nomic-embed-text") == 0.67  # falls back to the plain value
    assert load_topic("sre").gate_for("bge-m3") != load_topic("sre").gate_for("nomic-embed-text")

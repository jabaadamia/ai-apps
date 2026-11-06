"""get_policy: a policy answer can cite a real document, and nothing outside the corpus is reachable."""
from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from src import tools
from src.contracts import GetPolicy, PolicyTopic
from src.tools import POLICY_DOCS, ToolFailure


def run(topic: str):
    return tools.TOOLS["get_policy"].run(GetPolicy(topic=topic))


# ---------------------------------------------------------------- the six documents


def test_every_topic_is_a_document_under_the_corpus():
    assert set(POLICY_DOCS) == set(get_args(PolicyTopic))
    for topic, document in POLICY_DOCS.items():
        assert document.parts[:2] == ("data", "corpus"), topic
        assert (tools.ROOT / document).is_file(), topic


@pytest.mark.parametrize("topic", sorted(POLICY_DOCS))
def test_the_source_is_a_real_file_and_the_text_is_its_contents(topic):
    result = run(topic)
    path = Path(result.source)
    assert (tools.ROOT / path).is_file()
    assert result.text == (tools.ROOT / path).read_text(encoding="utf-8").strip()


def test_the_rubric_comes_back_with_the_path_a_citation_can_use():
    result = run("rubric")
    assert result.topic == "rubric"
    assert result.source == "data/corpus/rubric/rubric.md"
    assert result.text.startswith("# Rubric") and "correctness" in result.text


# ---------------------------------------------------------------- nothing else is a topic


@pytest.mark.parametrize(
    "bad",
    [
        "../../data/questions.json",          # traversal
        "data/corpus/rubric/rubric.md",       # the path itself
        "../../.env",                         # the file we must never read
        "rubric.md",                          # a file name
        "RUBRIC",                             # topics are lowercase
        "pricing",                            # a topic we do not have
        "",                                   # empty
    ],
)
def test_a_path_a_file_name_or_an_unknown_topic_is_refused(bad):
    with pytest.raises(ValidationError):
        GetPolicy(topic=bad)


def test_a_missing_document_refuses_without_naming_a_path(monkeypatch, tmp_path):
    monkeypatch.setattr(tools, "ROOT", tmp_path)
    with pytest.raises(ToolFailure) as caught:
        run("rubric")
    message = str(caught.value)
    assert "rubric" in message
    assert "/" not in message and "Traceback" not in message

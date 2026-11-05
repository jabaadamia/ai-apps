"""The contract gate: what a tool accepts, checked before any tool code runs.

The tests walk every Contract subclass, so a tool added later is covered without editing
this file.
"""
import json

import pytest
from pydantic import ValidationError

from src.contracts import IDENTITY_FIELDS, Contract, QuestionId, StartSession


def contracts() -> list[type[Contract]]:
    """Every Contract subclass, however deep. Polymorphism without a registry."""
    found, stack = [], list(Contract.__subclasses__())
    while stack:
        model = stack.pop()
        found.append(model)
        stack.extend(model.__subclasses__())
    return found


def schema_of(model: type[Contract]) -> dict:
    return model.model_json_schema()


def walk(spec: dict, path: str):
    """Yield (path, property schema) for every terminal property, through anyOf and arrays."""
    for branch in spec.get("anyOf", spec.get("oneOf", [])):
        yield from walk(branch, path)
    if spec.get("type") == "array":
        yield from walk(spec.get("items", {}), f"{path}[]")
    elif spec.get("type") == "object" and "properties" in spec:
        for name, sub in spec["properties"].items():
            yield from walk(sub, f"{path}.{name}")
    elif "type" in spec:
        yield path, spec


def properties(model: type[Contract]):
    for name, spec in schema_of(model).get("properties", {}).items():
        yield from walk(spec, name)


# ---------------------------------------------------------------- the two locks that matter


@pytest.mark.parametrize("model", contracts(), ids=lambda m: m.__name__)
def test_unknown_arguments_are_refused(model):
    """extra="forbid": a field we did not ask for is an error, not something silently dropped."""
    assert schema_of(model)["additionalProperties"] is False
    name = next(iter(schema_of(model).get("properties", {})), "unknown_field")
    with pytest.raises(ValidationError) as caught:
        model.model_validate({name: None, "user_id": "s999"})
    assert any(e["type"] == "extra_forbidden" for e in caught.value.errors())


@pytest.mark.parametrize("model", contracts(), ids=lambda m: m.__name__)
def test_no_contract_can_name_who_is_calling(model):
    """Identity comes from the server. A field for it is a privilege hole, not a convenience."""
    declared = set(schema_of(model).get("properties", {}))
    assert not declared & IDENTITY_FIELDS, f"{model.__name__} lets the model choose who it is"


# ---------------------------------------------------------------- input constraints


@pytest.mark.parametrize("model", contracts(), ids=lambda m: m.__name__)
def test_every_string_is_an_id_a_pattern_or_a_fixed_set(model):
    for path, spec in properties(model):
        if spec.get("type") != "string":
            continue
        assert {"pattern", "enum", "const"} & set(spec), f"{model.__name__}.{path} is an open string"


@pytest.mark.parametrize("model", contracts(), ids=lambda m: m.__name__)
def test_every_number_has_bounds(model):
    for path, spec in properties(model):
        if spec.get("type") not in {"integer", "number"}:
            continue
        assert {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "enum"} & set(spec), (
            f"{model.__name__}.{path} is an unbounded number"
        )


@pytest.mark.parametrize("model", contracts(), ids=lambda m: m.__name__)
def test_the_model_reads_a_docstring_as_the_description(model):
    """The docstring becomes the tool description the model sees. Empty means it guesses."""
    assert (model.__doc__ or "").strip(), f"{model.__name__} has no description"


# ---------------------------------------------------------------- StartSession, concretely


def test_omitting_ids_means_the_whole_bank():
    assert StartSession().question_ids is None


@pytest.mark.parametrize(
    "bad",
    [
        "Two Sum",                    # a title, not an id
        "../../data/questions.json",  # a path, the classic traversal attempt
        "two_sum",                    # wrong separator
        "two--sum",                   # empty segment between hyphens
        " two-sum",                   # leading space: not stripped
        "two-sum\n",                  # trailing newline
        "TWO-SUM",                    # ids are lowercase
        "two-sum/../parking-lot",     # traversal that still looks like an id
        "",                           # empty
    ],
)
def test_anything_that_is_not_a_question_id_is_refused(bad):
    with pytest.raises(ValidationError) as caught:
        StartSession(question_ids=[bad])
    assert caught.value.errors()[0]["loc"] == ("question_ids", 0)


def test_an_empty_list_is_refused_rather_than_meaning_all():
    """None means the whole bank. [] meaning the same thing would be a silent surprise."""
    with pytest.raises(ValidationError):
        StartSession(question_ids=[])


def test_the_list_has_a_ceiling():
    with pytest.raises(ValidationError):
        StartSession(question_ids=["two-sum"] * 11)


def test_a_valid_selection_passes():
    assert StartSession(question_ids=["two-sum", "parking-lot"]).question_ids == [
        "two-sum",
        "parking-lot",
    ]


def test_the_alias_is_usable_outside_a_contract():
    """src/mcp_server.py annotates its function with QuestionId directly."""
    from pydantic import TypeAdapter

    adapter = TypeAdapter(QuestionId)
    assert adapter.validate_python("valid-parentheses") == "valid-parentheses"
    with pytest.raises(ValidationError):
        adapter.validate_python("Valid Parentheses")


def test_the_schema_is_json_serialisable_so_both_doors_can_send_it():
    assert json.loads(json.dumps(schema_of(StartSession)))["type"] == "object"

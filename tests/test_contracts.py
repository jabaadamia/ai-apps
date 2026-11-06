"""The contract gate: what a tool accepts, checked before any tool code runs.

The tests walk every Contract subclass, so a tool added later is covered without editing
this file. tests/support.py defines one more subclass, so the walk is never empty.
"""
import json

import pytest
from pydantic import TypeAdapter, ValidationError

from src.contracts import IDENTITY_FIELDS, Contract, QuestionId
from support import ProbeArgs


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


# ---------------------------------------------------------------- QuestionId, concretely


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
    with pytest.raises(ValidationError):
        TypeAdapter(QuestionId).validate_python(bad)


@pytest.mark.parametrize("good", ["two-sum", "parking-lot", "valid-parentheses", "a1"])
def test_a_real_question_id_passes(good):
    assert TypeAdapter(QuestionId).validate_python(good) == good


def test_the_schema_is_json_serialisable_so_both_doors_can_send_it():
    assert json.loads(json.dumps(schema_of(ProbeArgs)))["type"] == "object"

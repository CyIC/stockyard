# -*- coding: utf-8 -*-
"""The valuation inputs file's JSON Schema (docs/design/valuation.md §6) ships with the package."""
import copy
import json
import re
from importlib import resources
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(name="schema", scope="module")
def _schema():
    path = resources.files("stockyard") / "schemas" / "valuation-inputs-1.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(name="example")
def _example():
    design = (ROOT / "docs" / "design" / "valuation.md").read_text(encoding="utf-8")
    return json.loads(re.search(r"```json\n(.*?)```", design, re.S).group(1))


def _errors(schema, document):
    return list(jsonschema.Draft202012Validator(schema).iter_errors(document))


def test_the_schema_itself_is_valid(schema):
    jsonschema.Draft202012Validator.check_schema(schema)
    assert schema["properties"]["schema"]["const"] == "stockyard.valuation-inputs/1"


def test_the_documented_example_matches_the_schema(schema, example):
    assert _errors(schema, example) == []
    assert set(example) == set(schema["properties"])
    assert set(schema["properties"]) - set(schema["required"]) == {"margin_history"}


def test_margin_history_is_optional_and_holds_at_most_four_years(schema, example):
    year = example["margin_history"]["years"][0]
    example["margin_history"]["years"] = [year] * 5
    assert _errors(schema, example)
    del example["margin_history"]
    assert _errors(schema, example) == []


def test_a_private_company_needs_no_cik_or_offer_price(schema, example):
    assert _errors(schema, {**example, "cik": None, "offer_price": None, "source_document": "2025 annual report"}) == []


@pytest.mark.parametrize("field", ["total_debt", "source_document", "offer_price", "units"])
def test_a_missing_field_is_named(schema, example, field):
    del example[field]
    (error,) = _errors(schema, example)
    assert field in error.message


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("total_debt", "value"), "20"),
        (("total_debt", "value"), None),
        (("total_debt", "value"), -1),
        (("total_debt", "page"), 0),
        (("shares_after_offering", "value"), 0),
        (("options", "average_strike"), -3),
        (("offer_price", "low"), 0),
        (("units",), "lakhs"),
        (("balance_sheet_date",), "Sept 30"),
        (("cik",), "123"),
        (("company",), ""),
        (("schema",), "stockyard.valuation-inputs/2"),
        (("total_dept",), 1),
        (("total_debt", "note"), "unknown fields are typos"),
    ],
)
def test_bad_values_and_unknown_fields_are_rejected(schema, example, path, value):
    document = copy.deepcopy(example)
    target = document
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    assert _errors(schema, document)


@pytest.mark.parametrize("field", ["operating_income_latest_year", "stockholders_equity"])
def test_losses_and_negative_equity_are_allowed(schema, example, field):
    example[field]["value"] = -5.5
    assert _errors(schema, example) == []

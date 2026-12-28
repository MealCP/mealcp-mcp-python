"""Contract parity: vendored fixtures must validate against generated models."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from mealcp_mcp.models import ErrorEnvelope, PriceHistoryResponse, SearchResponse

CONTRACT = Path(__file__).parent.parent / "contract"
OPENAPI_SHA256 = "cc40761b7a140f131201c7cb725e70de9e643f09ee1284774e42285a38a363a9"


def _load(name: str) -> dict:
    return json.loads((CONTRACT / "fixtures" / f"{name}.json").read_text())


def test_search_response_fixture_validates() -> None:
    model = SearchResponse.model_validate(_load("search_response"))
    assert model.limit == 24
    assert model.next_cursor == "synthetic-cursor_abcdefghijklmnopqrstuvwxyz"
    assert len(model.hits) == 2
    assert set(SearchResponse.model_fields) == {
        "query",
        "limit",
        "hits",
        "facets",
        "next_cursor",
    }


def test_search_response_next_cursor_is_optional() -> None:
    payload = _load("search_response")
    del payload["next_cursor"]
    assert SearchResponse.model_validate(payload).next_cursor is None


def test_search_response_requires_limit_for_legacy_page_shape() -> None:
    legacy = {
        "query": "potatoes",
        "found": 0,
        "page": 1,
        "page_size": 24,
        "hits": [],
        "facets": [],
    }
    with pytest.raises(ValidationError):
        SearchResponse.model_validate(legacy)


def test_price_history_fixture_validates() -> None:
    model = PriceHistoryResponse.model_validate(_load("price_history_response"))
    assert model.min_price <= model.avg_price <= model.max_price


def test_error_envelope_fixture_validates() -> None:
    model = ErrorEnvelope.model_validate(_load("error_envelope"))
    assert model.error.code == "service_unavailable"


def test_vendored_spec_matches_generated_models() -> None:
    raw = (CONTRACT / "openapi.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == OPENAPI_SHA256
    spec = json.loads(raw)
    schemas = spec["components"]["schemas"]
    assert "SearchResponse" in schemas
    assert "PriceHistoryResponse" in schemas
    assert "ErrorEnvelope" in schemas

    search = schemas["SearchResponse"]
    assert set(search["properties"]) == set(SearchResponse.model_fields)
    assert set(search["required"]) == {"query", "limit", "hits", "facets"}
    required_model_fields = {
        name for name, field in SearchResponse.model_fields.items() if field.is_required()
    }
    assert required_model_fields == set(search["required"])
    assert {"found", "page", "page_size"}.isdisjoint(search["properties"])

    parameters = {
        parameter["name"]: parameter
        for parameter in spec["paths"]["/v1/search"]["get"]["parameters"]
    }
    assert {"page", "page_size"}.isdisjoint(parameters)
    assert parameters["limit"]["schema"]["default"] == 24
    assert parameters["limit"]["schema"]["minimum"] == 1
    assert parameters["limit"]["schema"]["maximum"] == 100
    assert parameters["window"]["schema"]["default"] == 100
    assert parameters["window"]["schema"]["minimum"] == 1
    assert parameters["window"]["schema"]["maximum"] == 500
    assert parameters["cursor"]["schema"]["pattern"] == r"^[A-Za-z0-9_-]{43}$"

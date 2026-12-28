"""MCP server tool tests with the HTTP call stubbed (no live API)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mealcp_mcp.models import PriceHistoryResponse, SearchResponse

FIXTURES = Path(__file__).parent.parent / "contract" / "fixtures"
CURSOR = "synthetic-cursor_abcdefghijklmnopqrstuvwxyz"


def _fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text())


def _canned_payload() -> dict[str, Any]:
    return _fixture("search_response")


def _stub_get(
    monkeypatch: pytest.MonkeyPatch,
    *,
    status: int = 200,
    payload: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Replace ``httpx.get`` with a canned responder and return captured calls."""
    calls: list[dict[str, Any]] = []

    def _fake_get(url: str, **kwargs: Any) -> httpx.Response:
        calls.append({"url": url, **kwargs})
        resp = httpx.Response(status, json=payload or {})
        resp.request = httpx.Request("GET", url)
        return resp

    monkeypatch.setattr("mealcp_mcp.server.httpx.get", _fake_get)
    return calls


def test_tool_returns_search_response(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_get(monkeypatch, payload=_canned_payload())
    from mealcp_mcp.server import search_products

    result = search_products(q="potatoes", country="HU")
    assert isinstance(result, SearchResponse)
    assert result.limit == 24
    assert result.next_cursor == CURSOR
    assert result.query == "potatoes"
    assert [h.id for h in result.hits] == [
        "rp_0f1e2d3c4b5a69788796a5b4c3d2e1f0",
        "rp_1a2b3c4d5e6f708192a3b4c5d6e7f809",
    ]
    assert result.hits[0].latest_unit_price == 599.0
    assert result.facets[0].field == "retailer_slug"


def test_tool_returns_terminal_search_response(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = _canned_payload()
    payload["next_cursor"] = None
    _stub_get(monkeypatch, payload=payload)
    from mealcp_mcp.server import search_products

    result = search_products(q="potatoes")
    assert result.next_cursor is None


def test_tool_passes_custom_cursor_walk_params(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _stub_get(monkeypatch, payload=_canned_payload())
    from mealcp_mcp.server import search_products

    search_products(
        q="krumpli",
        country="HU",
        tag="vegan",
        category="fresh-produce",
        limit=7,
        window=40,
        cursor=CURSOR,
    )
    assert calls[0]["url"].endswith("/v1/search")
    assert calls[0]["params"] == {
        "q": "krumpli",
        "limit": 7,
        "window": 40,
        "country": "HU",
        "tag": "vegan",
        "category": "fresh-produce",
        "cursor": CURSOR,
    }


def test_tool_accepts_leaf_category_slash_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leaf slugs are parent-namespaced ("cheese/blue") and must pass through.

    Direct calls bypass MCP input validation, so legality is asserted against
    the generated tool schema (what MCP clients validate with) and the
    constrained param type itself.
    """
    import re

    captured: dict[str, Any] = {}

    def _spy_get(url: str, **kwargs: Any) -> httpx.Response:
        captured["params"] = kwargs.get("params")
        resp = httpx.Response(200, json=_canned_payload())
        resp.request = httpx.Request("GET", url)
        return resp

    monkeypatch.setattr("mealcp_mcp.server.httpx.get", _spy_get)
    from mealcp_mcp.server import mcp, search_products

    search_products(q="cheese", category="cheese/blue")
    assert captured["params"]["category"] == "cheese/blue"

    schema = mcp._tool_manager._tools["search_products"].parameters
    pattern = next(
        sub["pattern"] for sub in schema["properties"]["category"]["anyOf"] if "pattern" in sub
    )
    assert re.fullmatch(pattern, "cheese/blue")
    assert not re.fullmatch(pattern, "cheese//blue")


def test_tool_defaults_to_limit_24_window_100_and_omits_cursor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _stub_get(monkeypatch, payload=_canned_payload())
    from mealcp_mcp.server import search_products

    # q is required at the Python level too (direct calls bypass MCP
    # validation, so the signature itself must not default it).
    with pytest.raises(TypeError, match="missing 1 required positional argument"):
        search_products()

    search_products(q="potatoes")
    assert calls[0]["params"] == {"q": "potatoes", "limit": 24, "window": 100}


def test_continuation_repeats_scope_and_window_while_limit_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _stub_get(monkeypatch, payload=_canned_payload())
    from mealcp_mcp.server import search_products

    scope = {
        "q": "krumpli",
        "country": "HU",
        "retailer": "tesco-hu",
        "chain": "tesco",
        "brand": "Tesco",
        "tag": "vegan",
        "category": "fresh-produce",
        "city": "Budapest",
        "currency": "HUF",
        "min_price": 100.0,
        "max_price": 1000.0,
        "sort": "price_asc",
    }
    search_products(**scope, limit=24, window=80)
    search_products(**scope, limit=6, window=80, cursor=CURSOR)

    first = calls[0]["params"]
    continuation = calls[1]["params"]
    assert first["limit"] == 24
    assert first["window"] == 80
    assert "cursor" not in first
    assert continuation == {**first, "limit": 6, "cursor": CURSOR}


def test_tool_schema_requires_q_with_min_length() -> None:
    """The advertised schema must match the API contract: q is required.

    The API 422s missing/short queries (min_length=2) — the tool schema must
    not advertise a defaultable empty-string browse mode the API rejects.
    """
    from mealcp_mcp.server import mcp

    schema = mcp._tool_manager._tools["search_products"].parameters
    assert "q" in schema["required"]
    assert schema["properties"]["q"]["minLength"] == 2


def test_tool_schema_advertises_cursor_walk_constraints() -> None:
    import re

    from mealcp_mcp.server import mcp

    tool = mcp._tool_manager._tools["search_products"]
    schema = tool.parameters
    properties = schema["properties"]
    assert set(schema["required"]) == {"q"}
    assert properties["limit"]["default"] == 24
    assert properties["limit"]["minimum"] == 1
    assert properties["limit"]["maximum"] == 100
    assert properties["window"]["default"] == 100
    assert properties["window"]["minimum"] == 1
    assert properties["window"]["maximum"] == 500
    assert {"page", "page_size"}.isdisjoint(properties)

    cursor_string = next(
        item for item in properties["cursor"]["anyOf"] if item.get("type") == "string"
    )
    pattern = cursor_string["pattern"]
    assert pattern == r"^[A-Za-z0-9_-]{43}$"
    assert len(CURSOR) == 43
    assert re.fullmatch(pattern, CURSOR)
    assert not re.fullmatch(pattern, CURSOR[:-1])
    assert not re.fullmatch(pattern, CURSOR + "A")
    assert not re.fullmatch(pattern, "!" + CURSOR[1:])

    output_schema = tool.output_schema
    assert set(output_schema["properties"]) == {
        "query",
        "limit",
        "hits",
        "facets",
        "next_cursor",
    }
    assert set(output_schema["required"]) == {"query", "limit", "hits", "facets"}
    assert {"found", "page", "page_size"}.isdisjoint(output_schema["properties"])


def test_tool_preserves_semantic_400_error_envelope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    message = "legacy pagination is removed; use limit/window/cursor"
    _stub_get(
        monkeypatch,
        status=400,
        payload={"error": {"code": "bad_request", "message": message}},
    )
    from mealcp_mcp.server import search_products

    with pytest.raises(ToolError) as exc_info:
        search_products(q="potatoes")
    assert str(exc_info.value) == f"bad_request: {message}"


def test_tool_raises_tool_error_when_api_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    error = _fixture("error_envelope")
    _stub_get(monkeypatch, status=error["status"], payload=error)
    from mealcp_mcp.server import search_products

    with pytest.raises(ToolError, match=r"^service_unavailable: index unavailable$"):
        search_products(q="potatoes")


def test_tool_raises_tool_error_without_envelope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub_get(monkeypatch, status=500, payload={"detail": "boom"})
    from mealcp_mcp.server import search_products

    with pytest.raises(ToolError, match=r"^error: API returned 500"):
        search_products(q="potatoes")


def test_server_registers_both_tools() -> None:
    from mealcp_mcp.server import mcp

    tools = mcp._tool_manager._tools
    assert set(tools) == {"get_price_history", "search_products"}


def _canned_price_history() -> dict[str, Any]:
    return _fixture("price_history_response")


def test_price_history_returns_response(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_get(monkeypatch, payload=_canned_price_history())
    from mealcp_mcp.server import get_price_history

    result = get_price_history("rp_0f1e2d3c4b5a69788796a5b4c3d2e1f0", "2026-01-01", "2026-08-13")
    assert isinstance(result, PriceHistoryResponse)
    assert result.id == "rp_0f1e2d3c4b5a69788796a5b4c3d2e1f0"
    assert result.observation_count == 12
    assert result.change == -50.0
    assert result.last_price == 549.0


def test_price_history_passes_path_and_params(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def _spy_get(url: str, **kwargs: Any) -> httpx.Response:
        captured["url"] = url
        captured["params"] = kwargs.get("params")
        resp = httpx.Response(200, json=_canned_price_history())
        resp.request = httpx.Request("GET", url)
        return resp

    monkeypatch.setattr("mealcp_mcp.server.httpx.get", _spy_get)
    from mealcp_mcp.server import get_price_history

    get_price_history("rp_0f1e2d3c4b5a69788796a5b4c3d2e1f0", "2026-01-01")
    assert captured["url"].endswith("/v1/prices/rp_0f1e2d3c4b5a69788796a5b4c3d2e1f0")
    assert captured["params"] == {"from": "2026-01-01"}


def test_price_history_defaults_to_date(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_get(monkeypatch, payload=_canned_price_history())
    from mealcp_mcp.server import get_price_history

    result = get_price_history("rp_0f1e2d3c4b5a69788796a5b4c3d2e1f0", "2026-01-01")
    assert isinstance(result, PriceHistoryResponse)


def test_price_history_raises_tool_error_when_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub_get(
        monkeypatch,
        status=404,
        payload={"error": {"code": "not_found", "message": "Product not found"}},
    )
    from mealcp_mcp.server import get_price_history

    with pytest.raises(ToolError, match=r"^not_found: Product not found$"):
        get_price_history("rp_ffffffffffffffffffffffffffffffff", "2026-01-01")

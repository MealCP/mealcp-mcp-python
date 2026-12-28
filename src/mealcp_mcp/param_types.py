"""Constrained query-param types matching the mealcp API's public contract.

These appear as inline query-param schemas in ``contract/openapi.json`` (not
components), so they are hand-maintained here and validated against the spec
on contract updates.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, StringConstraints

# Mirrors the API's required search `q` (its 422: "Free-text query, at least
# 2 characters") — empty or 1-character queries are rejected server-side;
# GET /v1/products is the catalog-enumeration path.
QueryText = Annotated[str, StringConstraints(min_length=2)]
SearchLimit = Annotated[int, Field(ge=1, le=100)]
SearchWindow = Annotated[int, Field(ge=1, le=500)]
CursorToken = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]
CountryCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$", min_length=2, max_length=2)]
SlugValue = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]+$", max_length=128)]
FreeToken = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9 _-]+$", max_length=128)]
# Leaf category slugs are parent-namespaced ("cheese/blue"), so the category
# token allows slash-separated segments.
CategoryToken = Annotated[
    str, StringConstraints(pattern=r"^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*$", max_length=128)
]

SortOrder = Literal[
    "relevance",
    "newest",
    "oldest",
    "price_asc",
    "price_desc",
    "unit_price_asc",
    "unit_price_desc",
]

__all__ = [
    "CategoryToken",
    "CountryCode",
    "CursorToken",
    "FreeToken",
    "QueryText",
    "SearchLimit",
    "SearchWindow",
    "SlugValue",
    "SortOrder",
]

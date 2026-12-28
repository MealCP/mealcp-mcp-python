# MealCP MCP

Official [Model Context Protocol](https://modelcontextprotocol.io) server for
[MealCP](https://mealcp.com) — the grocery & food data layer for AI agents.

Exposes two tools over the MealCP public API:

- **`search_products`** — search the grocery product catalog by keyword with
  faceted filtering (country, retailer, chain, brand, tag, category, city,
  price range, sort, bounded cursor walks). Requires a free-text query of at
  least 2 characters.
- **`get_price_history`** — aggregated price-history stats (min/max/avg/first/
  last, net change) for one product over a date range.

## Requirements

- Python 3.10+
- An API key from MealCP (search-walk credit pricing is described below)

## Usage

Run directly with [uv](https://docs.astral.sh/uv/):

```bash
uvx mealcp-mcp
```

Or install:

```bash
pip install mealcp-mcp
mealcp-mcp
```

The server speaks MCP over stdio; any MCP host (Claude Desktop, opencode,
Cursor, …) can spawn it.

### Claude Desktop

```json
{
  "mcpServers": {
    "mealcp": {
      "command": "uvx",
      "args": ["mealcp-mcp"],
      "env": {
        "MEALCP_API_URL": "https://api.mealcp.com",
        "MEALCP_API_KEY": "mcp_live_your_key_here"
      }
    }
  }
}
```

### opencode

```json
{
  "mcp": {
    "mealcp": {
      "type": "local",
      "command": ["uvx", "mealcp-mcp"],
      "enabled": true,
      "environment": {
        "MEALCP_API_URL": "https://api.mealcp.com",
        "MEALCP_API_KEY": "mcp_live_your_key_here"
      }
    }
  }
}
```

## Configuration

| Variable         | Default                | Description                          |
| ---------------- | ---------------------- | ------------------------------------ |
| `MEALCP_API_URL` | `http://localhost:8000`| Base URL of the MealCP API           |
| `MEALCP_API_KEY` | _(none)_               | `X-API-Key` sent with every request  |

## Search walks, continuations, and pricing

`search_products` uses the backend's hard-cutover cursor contract. The client
always sends `limit` (default 24, range 1-100) and `window` (default 100, range
1-500; free-plan cap 100), sends `cursor` only when it is non-null, and never
sends legacy `page` or `page_size`. Responses contain `query`, `limit`, `hits`,
`facets`, and optional `next_cursor`; legacy `found`, `page`, and `page_size`
response fields are removed.

Start a new walk without a cursor, then follow `next_cursor`. On every
continuation, callers must repeat the original `q`, every filter, `sort`, and
`window`; only `limit` may change mid-walk. Explicitly repeating `window` is
required because omitting it resets the value to 100 and breaks walks created
with another size.

`next_cursor=null` means no prepaid rows remain after the returned page. It does
not necessarily mean global match exhaustion: when the original match count
equals `window`, reaching the prepaid cap is indistinguishable from exhaustion
on the wire.

A new walk costs `search_cost(window)`: a flat 10 credits through 24 rows,
otherwise `ceil(window / 2)`. The default window of 100 costs 50 credits and the
maximum of 500 costs 250. Fully valid continuations and retries cost zero until
TTL; they still traverse auth, rate-limit, plan, window, and pause gates and do
not return 402 at zero balance. Unused prepaid rows are not refunded, and
wall-clock TTL continues during a charging pause.

Legacy params/tokens, invalid/expired/scope-mismatched cursors, `limit > window`,
and other semantic 400s cost `search_cost(limit)`. On the target PostgreSQL
authority, malformed new-cursor wire patterns are free 422s, plan downgrade is
a free 403, and a charging pause is a free 503. The transitional Redis authority
could burn field-validation 422 and handler/backend 5xx outcomes instead.

## Errors

Tool errors surface the API's stable error tokens, formatted
`<code>: <message>` (e.g. `not_found: Product not found`). Branch on the code,
never the message.

## Contract

Response models are generated from the vendored API OpenAPI spec
(`contract/openapi.json`). The spec was copied from backend source revision
`6022b86539cde5cdc3e4b50dd2b62ced038fc522`; its SHA-256 is
`cc40761b7a140f131201c7cb725e70de9e643f09ee1284774e42285a38a363a9`.
Refresh with:

```bash
uvx --from datamodel-code-generator datamodel-codegen \
  --input contract/openapi.json \
  --output src/mealcp_mcp/models.py \
  --output-model-type pydantic_v2.BaseModel \
  --target-python-version 3.10 --disable-timestamp
```

## Development

```bash
uv sync
uv run pytest
uv run ruff check .
```

## License

MIT

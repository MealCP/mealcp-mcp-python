# Changelog

## 0.2.0 - 2026-12-28

### Breaking changes

- `search_products` replaces legacy `page` and `page_size` parameters with
  `limit` (default 24), `window` (default 100), and an optional `cursor`.
- Search responses replace `found`, `page`, and `page_size` with `limit` and
  an optional `next_cursor`.
- Every continuation must repeat the original query, filters, sort, and
  `window`; only `limit` may change during a walk.

### Behavior and pricing

- A new search walk prepays according to its `window`. Fully valid
  continuations and retries cost zero credits until the walk expires.
- `next_cursor=null` means no prepaid rows remain after the returned page; it
  does not necessarily prove global match exhaustion.

### Contract refresh

- The vendored OpenAPI spec was refreshed from backend revision
  `6022b86539cde5cdc3e4b50dd2b62ced038fc522` and the models were regenerated.
- Generated price-observation responses also replace legacy pagination with
  `limit` and `next_cursor`. Product-list, basket, and store models are new in
  the refreshed spec, along with fields including required `MeResponse.plan`
  and optional store scoping fields.
- The `get_price_history` tool arguments and behavior are unchanged;
  `PriceHistoryResponse` gains optional `store_id` and `store_name` fields.

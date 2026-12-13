# p1-multi-turn-and-metric-direct-query

Optional P1: FR-15 multi-turn dialogue and structured metric direct query.

## Usage (after implementation)

- Multi-turn: pass the same session_id on POST /ask. Scope always comes from the current role / seller_id. Switching seller/role should use a new session.
- Direct query: POST /metrics/query with metric_id + time/dims/filters. Skips NL intent LLM; reuses metric catalog, SQL validation, read-only execution, merchant seller filter.
- Eval followups 086-090: python scripts/eval_query.py --followup-only --followup-mode two_turn (consumes model key; run only with reviewer approval).

## License / wording

- Olist data: CC BY-NC-SA 4.0. Not Taobao/Tmall/live stores.
- Accuracy numbers: measured only; do not invent.

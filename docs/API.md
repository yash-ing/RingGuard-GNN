# API reference

Run local FastAPI at http://127.0.0.1:8000. `/docs` and `/openapi.json` provide generated schemas. All endpoints are intentionally local single-user research endpoints without authentication; do not expose on the public internet. JSON errors use FastAPI `detail`; validation 422, missing record 404, not-ready 503, disallowed browser origin 403, unexpected 500. `X-Request-ID` on responses. Paginated lists return `{items,total,page,limit}`. Results are risk signals, not criminal findings.

| Method | Path | Request and response |
|---|---|---|
| GET | `/health` | Version and status; no artifacts required |
| GET | `/ready` | Ready/model or 503 if unprepared |
| GET | `/model/info` | Dataset hash, cutoffs, metrics, selected candidate, threshold |
| GET | `/v1/overview` | Real held-out summary, daily volume, histogram, top alerts, ring evaluation |
| GET | `/v1/transactions` | `q` ID substring, `risk=all/high/low`, `sort=risk/recent`, `page>=1`, `limit=1..100`; scored test events |
| GET | `/v1/transactions/{tid}` | Transaction metadata, score if test, reasons, historical graph, prior activity, ring links |
| GET | `/v1/accounts` | `q` ID substring, `page>=1`, `limit=1..100`; account summaries |
| GET | `/v1/accounts/{aid}/risk` | Retrospective account summary, maximum risk, hop counts, entities, graph, history |
| GET | `/v1/rings` | Ranked groups, members, motifs, metrics |
| GET | `/v1/rings/{rid}` | Specific group evidence, graph and transactions |
| POST | `/v1/predict/transaction` | New transaction body below, returns score, threshold, reasons, model version, historical count; not persisted |
| GET | `/v1/reviews` | Saved review items |
| PUT | `/v1/reviews/{tid}` | `{ "status": "reviewing", "note": "Check historical transfers" }`; upsert review |
| GET | `/metrics` | Prometheus request count by status and latency histogram |

Example prediction request for the default date range (use a timestamp at or after `validation_end`):

```json
{
  "transaction_id": "NEW_001",
  "timestamp": "2025-05-10T12:00:00Z",
  "sender_id": "ACC_0012",
  "receiver_id": "ACC_0021",
  "amount": 750,
  "currency": "USD",
  "transaction_type": "transfer",
  "channel": "mobile",
  "device_id": "DEV_0012",
  "ip_id": "IP_0004",
  "merchant_id": "MER_NONE",
  "location_id": "LOC_00"
}
```

The response has `transaction_id`, `risk_score` in [0,1], `risk_level`, `threshold`, `model_version`, `reasons`, `explanation_type`, `historical_events`, and `persisted=false`. Actual score depends on generated model and history. Validate using Swagger's Try it out. Existing IDs are rejected for online inference; use the GET endpoint instead. UTC offsets mandatory, distinct sender/receiver, positive finite amount ≤ 1e9, bounded ID patterns, extra fields rejected. Review status enum is open/reviewing/resolved/dismissed; notes up to 2,000 chars. No API accepts ground-truth labels for inference.

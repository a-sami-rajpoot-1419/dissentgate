# API

The service behind the live demo judges payments of **simulated example cards**. It does not accept real cards or your own data.

| Route | Token | What it does |
|---|---|---|
| `GET /health` | No | Says that the service is up, which model it runs and which commit it was released from |
| `GET /v1/model` | Yes | Model fingerprint, prices and lines |
| `GET /v1/stories` | Yes | The example cards, their steps and the changes allowed |
| `POST /v1/judge` | Yes | Judges one payment of one example card |
| `GET /openapi.json` | No | Machine-readable description |

The [README](../README.md#try-it) shows how to start it on your computer. Send the token as `Authorization: Bearer <token>`. It is a secret between the website and the service, at least 32 characters long, and comes from `DISSENTGATE_API_TOKEN`.

## Judge a payment

```bash
curl -s localhost:8000/v1/judge -H "authorization: Bearer $DISSENTGATE_API_TOKEN" -H 'content-type: application/json' -d '{"story":"stolen","step":6}'
```

```json
{
  "decision": "block",
  "chance": 0.9838,
  "milliseconds": 65.0,
  "without_memory": { "decision": "approve", "chance": 0.02634, "milliseconds": 7.3 },
  "clues": {
    "usual_amount": 31.044,
    "minutes_since_last": 31.0,
    "payments_24h": 4.0,
    "tiny_24h": 0.0,
    "km_from_home": 92.052,
    "times_at_shop": 0.0,
    "worst_suspicion_24h": 0.1154
  },
  "truth": { "fraud": true, "kind": "stolen card" }
}
```

The first answer after a start is slower. Later ones usually take 10 to 20 ms on a laptop.

### What you send

| Field | Required | Allowed |
|---|---|---|
| `story` | Yes | An `id` from `/v1/stories` |
| `step` | Yes | Whole number from 0 to the story's last step |
| `changes.amount` | No | 0.01 to 20,000 |
| `changes.way` | No | `chip`, `swipe` or `online` |
| `changes.shop_type` | No | An `id` from `shop_types` |
| `changes.place` | No | An `id` from `places` |
| `changes.minutes_after_last` | No | Whole number from 1 to 43,200, which is 30 days |

Unknown fields are refused.

### What you get

| Field | Meaning |
|---|---|
| `decision` | `approve`, `ask` or `block` |
| `chance` | Chance of fraud, from 0 to 1 |
| `milliseconds` | Time for this judgement, without the network |
| `without_memory` | The same payment judged as if the card had no past |
| `clues` | What the model can see about the card's past. These are facts, **not reasons** for the decision. `null` means there is nothing to see |
| `truth` | What the simulation says. `null` once you change the payment, because nobody knows then |

## Errors

Every error has the same shape. The same number is in the `X-Request-ID` header.

```json
{ "code": "invalid_input", "message": "changes.amount: Input should be greater than or equal to 0.01.", "request_id": "700d3493fa29" }
```

| Status | `code` | Meaning |
|---|---|---|
| 401 | `unauthorized` | Token missing or wrong |
| 404 | `not_found` | No such address |
| 405 | `not_allowed` | Wrong method, such as GET instead of POST |
| 413 | `too_large` | More than 64 KB |
| 422 | `invalid_input` | A field is wrong. The message names it |
| 500 | `internal_error` | Our fault. The message holds a reference |
| 503 | `busy` | Too much work at once. Wait for the seconds in `Retry-After` |

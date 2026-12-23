# DissentGate

When several fraud models agree, act. When they disagree, ask a person.

DissentGate is a research project about one question: **when fraud changes and the truth arrives late, can agreement between models be trusted to replace a human review?**

> **Status: single models measured, no consensus method yet.** Three models are trained on the [first dataset](docs/data/baf.md), and the [results so far](docs/results/stage-2.md) come from development months only. The test months have not been read. Numbers from `synthetic-run` come from made-up data and only show that the pipeline runs.

## Try it

You need Linux or macOS and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --locked
```

Train three small models on made-up payments, evaluate them and save them:

```bash
uv run dissentgate synthetic-run
```

The last two lines it prints are settings. Put them in `.env`, then start the scoring service:

```bash
uv run --env-file .env uvicorn --factory dissentgate.api:create_app
```

Send it a case with eight values (use `null` for a missing one):

```bash
curl -s localhost:8000/v1/score -H 'content-type: application/json' -d '{"features":[0.2,-1,0.5,null,1.1,0,0,0.3]}'
```

Get the research data (86 MB, [non-commercial licence](docs/data/baf.md)) and rebuild its report:

```bash
uv run dissentgate baf-prepare --accept-licence
```

```bash
uv run dissentgate baf-report
```

Rebuild the results page from the experiment record:

```bash
uv run dissentgate baf-models-report
```

The website is in `web/`: run `npm ci`, then `npm run dev`.

## How it works today

```mermaid
flowchart LR
  A[Made-up payments] --> B[Split by time]
  B --> C[Boosted trees]
  B --> D[Logistic regression]
  B --> E[Neural network]
  C & D & E --> F[Adjusted scores]
  F --> G{Models agree?}
  G -->|yes| H[Approve or block]
  G -->|no| I[Ask a person]
```

The current rule is an equal average plus a disagreement check. It is a baseline; the project's own method comes in stage 3.

| Part | Where |
|---|---|
| Append-only experiment record, with a limit on test looks | `src/dissentgate/recorder.py` |
| Research data: download, checks, split | `src/dissentgate/baf.py` |
| Stage 2 experiments and results page | `src/dissentgate/stage2.py`, `stage2_report.py` |
| Splits that respect time, for made-up data | `src/dissentgate/splits.py` |
| Models and safe model files | `src/dissentgate/models.py` |
| Decision rule and costs | `src/dissentgate/policy.py` |
| Measures | `src/dissentgate/metrics.py` |
| Scoring service | `src/dissentgate/api.py` |

## Not there yet

Rate limits, sign-in, the database, the review queue and the final website design come in stage 6. **Do not put the service on the public internet before then.**

## Read more

- [Scope and stages](docs/SCOPE.md)
- [Experiment rules](experiments/README.md)
- [Engineering and security rules](docs/ENGINEERING.md)
- [Decisions](docs/DECISIONS.md)
- [Rules for contributors and AI agents](AGENTS.md)

The project began as an SMS spam experiment. That code is in the git history, and its design notes are in [docs/archive](docs/archive).

## Licence

Code: [Apache-2.0](LICENSE). Datasets keep their own licences.

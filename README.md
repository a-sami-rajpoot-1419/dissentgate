# DissentGate

When several fraud models agree, act. When they disagree, ask a person.

DissentGate is a research project about one question: **when fraud changes and the truth arrives late, can agreement between models be trusted to replace a human review?**

> **Everything we tried, round by round and in plain words: [docs/METHODS.md](docs/METHODS.md).**
>
> **Status: combining models has not beaten boosted trees, and the search for a better combination has ended.** On the [first dataset](docs/data/baf.md), boosted trees alone cost least, and choosing reviews by disagreement did worse than choosing them by expected cost. See the results for [single models](docs/results/stage-2.md) and [consensus](docs/results/stage-3.md). On [real card payments](docs/results/stage-3-cards.md), stacking and our method looked 15.6% and 19.4% cheaper at first, until we found that our own correction step had weakened the trees. Against the trees' own scores, neither stacking nor our method was cheaper on both periods. A [last round](docs/results/stage-3-last-round.md) with a fair correction for every method ended the same way: our method won one period and lost the other. A [health check](docs/results/health-check.md) then found that most of the cost that could be avoided lies with the models, not with the way they are combined. **What helped was memory:** trees that also know a card's recent past cost [10.1% and 11.9% less](docs/results/card-memory.md) than our best trees on the two development periods. This improves one model. It is not a gain from combining models, and it is not yet confirmed on unused data. We then gave [three models separate evidence](docs/results/witnesses.md) (the payment, the card's past, other cards) and combined them in five ways. None cost less than those trees on both periods. In a last round, one of these models spoke only on cards with confirmed fraud. The small saving was within the range of luck and did not come from the second model, so combining models has ended on this data too. A [study of missed first frauds](docs/results/first-frauds.md) found that most of them did look somewhat suspicious, but the 5% of payments that people may check were used up. Checking 10% would cost 15.4% and 14.1% less, if reviewers are always right. If they are right in 90 of 100 cases, which is our assumption, it is [8.3% and 6.2%](docs/results/reviews-and-attention.md). Training the trees to attend more to first frauds made them worse overall. A [quick check of nine new ideas](docs/results/signal-check.md) on simulated card histories found none that clearly adds to trees with card memory. A [published network joined with our trees](docs/results/second-opinion.md) looked more promising, but 266 frauds were too few to tell. So we trained [a network of our own](docs/results/final-try.md) and judged it on 2,464 frauds: joined with it, our trees caught 85.4% instead of 89.0%. By rules written beforehand, combining models has ended here too, and the project goes on with the trees. The [final model](docs/results/final-model.md) is trained: in a rehearsal it caught 89.1% of simulated fraud at five false alarms per catch, and it judges one payment in about 12 ms on a laptop. **The [final exam](docs/results/final-exam.md):** on the benchmark's sealed years, opened once with rules written beforehand, the frozen model caught 86.9% of 4,952 simulated frauds without any fraud answers from those years (95% range 85.3% to 88.4%), and 90.8% when answers arrive 30 days late. The benchmark's best published network reports 85.0% and its trees 76.1%. The share caught fell over the 21 months without retraining, and the payments are simulated. Everything before the final exam comes from development periods only. Numbers from `synthetic-run` come from made-up data. On Kaggle's hidden IEEE-CIS payments, a [late entry](docs/results/kaggle-entry.md) of these trees with card memory scored 0.895, and without it 0.911: the lower half and the middle of the leaderboard. There, card memory did not help. A [test of the cause](docs/results/memory-cause.md) on data already used points to why: on these payments, memory helps when it knows which cards had confirmed fraud in the period before, and Kaggle does not give those answers.

## Try it

You need Linux or macOS and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --locked
```

Train three small models on made-up payments, evaluate them and save them:

```bash
uv run dissentgate synthetic-run
```

Run the final model as a service. The build downloads the [released files](https://github.com/a-sami-rajpoot-1419/dissentgate/releases/tag/model-v1) and stops if a fingerprint differs:

```bash
docker build -t dissentgate .
```

```bash
export DISSENTGATE_API_TOKEN=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
```

```bash
docker run --rm -d -p 127.0.0.1:8000:8000 -e DISSENTGATE_API_TOKEN dissentgate
```

Ask it about the third fraud on a stolen example card:

```bash
curl -s localhost:8000/v1/judge -H "authorization: Bearer $DISSENTGATE_API_TOKEN" -H 'content-type: application/json' -d '{"story":"stolen","step":6}'
```

Start the website beside it, in the same terminal, then open http://localhost:3000/demo:

```bash
cd web && npm ci && npm run build && DISSENTGATE_API_URL=http://127.0.0.1:8000 npm start
```

Get the research data (86 MB, [non-commercial licence](docs/data/baf.md)) and rebuild its report:

```bash
uv run dissentgate baf-prepare --accept-licence
```

```bash
uv run dissentgate baf-report
```

For the card payment data, accept the [Kaggle rules](https://www.kaggle.com/competitions/ieee-fraud-detection/rules), download all files as `data/raw/ieee/ieee-fraud-detection.zip`, then run:

```bash
uv run dissentgate cards-prepare
```

Rebuild the results pages from the experiment record:

```bash
uv run dissentgate baf-models-report
```

```bash
uv run dissentgate baf-consensus-report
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

The current rule is an equal average plus a disagreement check. It is a baseline. No better method has earned its place yet.

| Part | Where |
|---|---|
| Append-only experiment record, with a limit on test looks | `src/dissentgate/recorder.py` |
| Research data: checks, split, encoding | `src/dissentgate/baf.py`, `cards.py`, `datasets.py` |
| Stage 2 experiments and results page | `src/dissentgate/stage2.py`, `stage2_report.py` |
| Consensus methods, stage 3 experiments and results page | `src/dissentgate/consensus.py`, `stage3.py`, `members.py`, `last_round.py` |
| Health check: overfitting, need for data, models against consensus | `src/dissentgate/health.py`, `bottleneck.py`, `health_results.py` |
| Card memory: do the trees recognise cards, and does a card's past help | `src/dissentgate/card_memory.py`, `card_memory_results.py` |
| Witnesses: models with separate evidence, combined in five ways | `src/dissentgate/witnesses.py`, `witness_gate.py`, `witnesses_results.py` |
| Study: why first frauds are missed | `src/dissentgate/first_frauds.py`, `first_frauds_results.py` |
| Reviewers who make mistakes, and attention to first frauds | `src/dissentgate/attention.py`, `attention_results.py` |
| Splits that respect time, for made-up data | `src/dissentgate/splits.py` |
| Models and safe model files | `src/dissentgate/models.py` |
| Decision rule and costs | `src/dissentgate/policy.py` |
| Measures | `src/dissentgate/metrics.py` |
| Final model as it runs live, example cards, service | `src/dissentgate/card_model.py`, `stories.py`, `api.py` |

## Not there yet

The website, the full research documents and the public deployment are being built. The plan is in [DECISIONS.md](docs/DECISIONS.md).

## Read more

- [Scope and stages](docs/SCOPE.md)
- [Experiment rules](experiments/README.md)
- [Engineering and security rules](docs/ENGINEERING.md)
- [Report a security problem](SECURITY.md)
- [Decisions](docs/DECISIONS.md)
- [Rules for contributors and AI agents](AGENTS.md)

The project began as an SMS spam experiment. That code is in the git history, and its design notes are in [docs/archive](docs/archive).

## Licence

Code: [Apache-2.0](LICENSE). Datasets keep their own licences.

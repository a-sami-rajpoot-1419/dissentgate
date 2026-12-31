# DissentGate

**Should fraud models vote, or should one model remember the card?** A research project with a live demo, where every experiment is recorded, failures included.

**[Open the live site](https://dissentgate.vercel.app)** · [Try the demo](https://dissentgate.vercel.app/demo)

[Report](docs/REPORT.md) · [Benchmarks](docs/BENCHMARKS.md) · [Methods](docs/METHODS.md) · [Model card](docs/MODEL_CARD.md) · [Repeat the work](docs/REPRODUCE.md)

## What we found

- **Voting did not beat one good model by a margin we could confirm.** We tried an average, stacking, a published method and our own.
- **Remembering the card did, on simulated payments.** In a one-time exam on three million payments:

| | Fraud caught | 95% range |
|---|---|---|
| **This model** | **86.9%** | 85.3% to 88.4% |
| Best published network | 85.0% | not published |
| Published boosted trees | 76.1% | not published |

- **On real payments it was harder.** Two late entries on [Kaggle](docs/results/kaggle-entry.md) scored 0.9111 without card memory (top 50%) and 0.8951 with it (top 72%). Our goal was the top 20%.
- **The reason:** there, memory helped only when it knew which cards had [recent confirmed fraud](docs/results/memory-cause.md).

Fraud caught means at five false alarms per catch, with no fraud answers from the exam years.

> **For research only.** The model learned from simulated payments and no bank has tested it. It must not decide about real people or real money.

## Try it

You need Linux or macOS, Docker and Node 24.

Build the service. The build downloads the [released model](https://github.com/a-sami-rajpoot-1419/dissentgate/releases/tag/model-v1) and stops if a fingerprint differs:

```bash
docker build -t dissentgate .
```

Make a secret for the website and the service to share:

```bash
export DISSENTGATE_API_TOKEN=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
```

Start the service:

```bash
docker run --rm -d -p 127.0.0.1:8000:8000 -e DISSENTGATE_API_TOKEN dissentgate
```

Start the website in the same terminal, then open http://localhost:3000/demo:

```bash
cd web && npm ci && npm run build && DISSENTGATE_API_URL=http://127.0.0.1:8000 npm start
```

To use the service without the website, see the [API](docs/API.md). To check the numbers or train the model yourself, see [Reproduce](docs/REPRODUCE.md).

## How it works

```mermaid
flowchart LR
  P[Payment] --> F[First look]
  F --> S[Suspicion]
  S --> T[Second look]
  P --> T
  H["The card's past"] --> T
  T --> G{Expected cost}
  G --> A[Approve]
  G --> Q[Ask a person]
  G --> B[Block]
```

Boosted trees look at each payment twice. The second look also knows what the card did before and how suspicious its earlier payments were. The service then approves or blocks, whichever is expected to cost less, and asks a person only when that saves enough. One payment takes about 14 ms on a laptop, without network time.

## Documents

| If you want to | Read |
|---|---|
| Understand the research and its limits | [Report](docs/REPORT.md) |
| Compare numbers with other people's | [Benchmarks](docs/BENCHMARKS.md) |
| See everything we tried, round by round | [Methods](docs/METHODS.md) |
| Know what the model is for, and not for | [Model card](docs/MODEL_CARD.md) |
| Check or repeat the work | [Reproduce](docs/REPRODUCE.md) |
| Read the code or call the service | [Architecture](docs/ARCHITECTURE.md), [API](docs/API.md) |
| Host it | [Deployment](docs/DEPLOYMENT.md) |
| Help, or report a security problem | [Contributing](CONTRIBUTING.md), [Security](SECURITY.md) |
| Know why something was decided | [Decisions](docs/DECISIONS.md), [Scope](docs/SCOPE.md), [Engineering rules](docs/ENGINEERING.md) |

## Status

The research, the model, the service and the website are finished. The site has been [live](https://dissentgate.vercel.app) since 30 December 2026.

The project began as an SMS spam experiment. That code is in the git history, and its design notes are in [docs/archive](docs/archive).

## Author

Built by [Abdul Sami Bin Anwar](https://abdulsamibinanwar.vercel.app). To cite this work, use [CITATION.cff](CITATION.cff).

## Licence

Code and released model: [Apache-2.0](LICENSE). [Report](docs/REPORT.md): [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Datasets keep their own terms.

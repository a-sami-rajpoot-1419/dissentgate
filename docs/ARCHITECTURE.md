# How the system works

DissentGate has two halves. The **research** half trains and judges models on a laptop. The **live** half shows the finished model. They share one thing on purpose: the code that judges a payment.

## The whole picture

```mermaid
flowchart TB
  accTitle: The whole system
  accDescr: Research on a laptop turns datasets into experiments, a record, result pages and a model file. In the live demo, the browser talks to the website, and the website talks to the model service with a secret token.
  subgraph research["Research, on a laptop"]
    D[Datasets] --> X[Experiments]
    X --> R[(Experiment record)]
    X --> M[Model file]
    R --> N[Result pages and numbers]
  end
  subgraph live["Live demo"]
    V[Visitor's browser] --> W[Website]
    W -->|secret token| S[Model service]
  end
  M -->|"release, checked by fingerprint"| S
  N -->|built into the pages| W
```

- **The browser never talks to the model service.** The website passes the question on and keeps the token.
- **There is no database, no account and no cookie.** Nothing a visitor does is stored by our code.
- **No real card can be sent.** A request names an example card and a few allowed changes. There is no field for a card number.

## What happens to one payment

```mermaid
sequenceDiagram
  accTitle: What happens to one payment
  accDescr: The browser sends an example card, a step and changes to the website. The website adds the token and asks the model service, which checks every field, judges with and without card memory, and answers. The website returns the answer without the token.
  participant B as Browser
  participant W as Website
  participant S as Model service
  B->>W: example card, step, changes
  W->>S: the same, with the token
  S->>S: check every field
  S->>S: judge with and without card memory
  S-->>W: decision, chance, clues
  W-->>B: the same, without the token
```

The model itself is described in the [report](REPORT.md#43-the-final-model) and the [model card](MODEL_CARD.md).

## Parts of the code

| Part | Where |
|---|---|
| Live model, example cards, service | `src/dissentgate/card_model.py`, `stories.py`, `api.py` |
| Prices and decisions | `src/dissentgate/policy.py` |
| Card facts and memory | `src/dissentgate/history.py` |
| Training and exam of the final model | `src/dissentgate/final_model.py`, `final_exam.py` |
| Experiment record and exam guard | `src/dissentgate/recorder.py` |
| Loading and checking data | `src/dissentgate/baf.py`, `cards.py`, `history_files.py` |
| Models and safe model files | `src/dissentgate/models.py`, `trees.py` |
| Voting experiments | `src/dissentgate/consensus.py`, `stage3.py`, `last_round.py`, `witnesses.py` |
| Numbers for the site and documents | `src/dissentgate/site_data.py`, `research_story.py`, `benchmarks.py` |
| Website | `web/` |
| How the service is packed for its host | `service/` |

## Choices worth explaining

| Choice | Why |
|---|---|
| The service needs only numpy to judge, not the training library | Smaller, and fewer things that can break or be attacked |
| Model files hold plain numbers | Opening some model formats can run hidden code. These cannot |
| The file must match a fingerprint | A swapped or damaged model is refused at the start |
| One module judges in tests and live | The model that was tested is the model that runs |
| The site's document pages are built from the files in `docs/` | The text exists once, so the site and GitHub cannot say different things |
| Published numbers are generated | A test fails if a page and the record differ |
| Four judgements at a time per server | The rest wait up to two seconds, then get a clear "busy" answer |

## When something fails

| Failure | What happens |
|---|---|
| The service is off or slow | The demo says so and offers to try again. The other pages keep working |
| The chance cannot be worked out | The payment goes to a person. It is never approved silently |
| The model file is wrong or missing | The service does not start |
| Unexpected error | The visitor gets a reference number. Details stay in the log |

## Known limits

- The limit on work at one time is per server, not across servers.
- The limit per visitor, 60 requests a minute, is counted by Vercel's firewall for each region, not worldwide.
- The model is fixed. It is not retrained, and it [ages](results/final-exam.md#does-it-get-worse-with-time).

See also the [API](API.md) and [Deployment](DEPLOYMENT.md).

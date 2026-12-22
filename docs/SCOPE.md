# Project scope

**Status:** approved by the owner on 23 December 2026.
Changes are recorded in [DECISIONS.md](DECISIONS.md).

## 1. What we are building

An open tool that takes the fraud scores of several models and chooses one action: **approve, block, or ask a person**.
It comes with a benchmark that shows when this works and when it does not.

**The question we want to answer:** when fraud changes and the truth arrives late, can agreement between models be trusted to replace a human review?

**Deliverables**

1. Three trained models and a consensus algorithm, packaged as a Python library.
2. A benchmark anyone can rerun, with every result recorded.
3. A backend and a website: live demo, review queue, benchmark results.
4. A research report others can cite.

## 2. What success means

Being right more often is a goal, but it is not the only success. There are three levels, and each is worth having alone.

| Level | We have succeeded when | Proof |
|---|---|---|
| **1. Trustworthy work** | A stranger can install the project, rerun the benchmark and get our numbers. The app is safe and tested. | Clean-machine run, passing checks |
| **2. Useful finding** | We can state something specific about combining models that was not obvious, positive or negative, with evidence. | Report with baselines, ranges and failure cases |
| **3. Main goal** | The consensus algorithm, frozen beforehand, beats the strongest baseline on a dataset it was never developed on. | One recorded final test, section 6 |

A failed experiment is recorded, explained and followed by a fix. It is not a reason to stop, and it is not hidden.

**Level 3 passes only if all of these hold on the final dataset:**

- Total cost is at least 5% lower than the strongest baseline, with the same number of human reviews.
- The 95% range of that improvement stays above zero.
- It fixes more of the best model's mistakes than it adds.
- The error rate of automatic decisions stayed within the promised limit over the whole test. Any period where it broke is reported.

"Strongest baseline" means whichever of steps 1 to 4 in section 4 does best on that final dataset, not the one easiest to beat.

The 5% is a proposed threshold. It is fixed at approval and is not adjusted after seeing results.

## 3. Data

| Role | Dataset | Why | Terms |
|---|---|---|---|
| **Development** | IEEE-CIS card payments: 590,540 labelled payments, 3.5% fraud | Large, real, in time order | **Not read yet.** The owner must read and accept the Kaggle rules |
| **Second check** | BAF bank account fraud: 1 million rows per version, 8 months | Different fraud type, built-in change over time | CC BY-NC-SA 4.0 (non-commercial) |
| **Final test, sealed** | Elliptic Bitcoin transactions, 49 time steps | A different world from card payments | CC BY-NC-ND 4.0 (non-commercial, no sharing of altered data) |
| **Automated tests** | Small synthetic data we generate | No licence or privacy issue | Ours |
| **Reserves** | ULB cards (open database licence), PaySim (CC BY-SA 4.0) | Backup only: ULB covers two days, PaySim is simulated and too easy | Known |

Elliptic replaces the Elliptic++ version suggested in the research page, because Elliptic++ publishes no licence.

**Rules**

- Raw data is never committed or republished. A script downloads it and checks its fingerprint (hash).
- Because several datasets are non-commercial, trained model files are not published until their terms are checked. Code and results are.
- We may add or replace datasets. Results on the old one stay in the record, with the reason for the change. A dataset is never dropped because its result was bad.
- Labels in these datasets have no arrival date, and blocked payments have no special mark. Late and missing answers are therefore **simulated**, and always labelled so.

### What "a totally new dataset" means

Card payments and Bitcoin transactions have different columns, so a model trained on one cannot score the other.
The three base models are retrained on the new dataset's past. **The consensus algorithm, its code, settings and selection procedure stay frozen.** The claim is that the *method* transfers, not that a trained model does.

Elliptic is public and its behaviour has been described in papers, so it is unseen by our development work, not unknown to the world. The report will say so.

## 4. Models

| Model | Its job in the group |
|---|---|
| LightGBM (boosted trees) | Usually the strongest on tables |
| Logistic regression | Simple, stable and explainable |
| Small neural network | A different way of seeing patterns |

These are starting choices. A model is replaced if it adds nothing to the group, shown by removing it and measuring again.

### Consensus: from simple to ours

Each step must beat the one before it to earn its complexity.

1. Best single model
2. Equal average of adjusted scores
3. Stacking (a small model that combines the others)
4. DAUNT, the closest published method, rerun on our splits
5. **Ours**, built from these parts and tested by removing one at a time:
   - **Strengths by situation:** weights depend on the kind of case, not one weight per model.
   - **Learning over time:** weights update when true answers arrive, even late.
   - **Disagreement:** split opinions raise the priority for human review.
   - **Shared-mistake check:** a random share of *agreed* cases also goes to review, because models can agree and be wrong.
   - **Error limit:** the automatic cut-off is chosen on separate data to keep errors under a target. The target is set after stage 2, once tuning data shows what is achievable, and is fixed before any test.

## 5. How we measure

**Main measure:** total cost per 1,000 cases at a fixed number of human reviews.

Proposed cost units, fixed before the first test: missed fraud 100, good payment blocked 10, one review 2. Proposed review capacity: 5% of cases. These are assumptions, so results are also shown for 1% and 10% capacity and for a range of costs.

| Question | Measures |
|---|---|
| Is each model good? | PR-AUC, fraud caught at 1% and 5% false alarms, cost |
| Are its scores honest? | Brier score, calibration error and curve |
| Is it overfitting? | Gap between training and later periods, spread across seeds, decline over time |
| Do the models differ? | Shared-mistake rate, error correlation, cases only one model gets right |
| Does consensus help? | Mistakes fixed against mistakes added, cost against each baseline, effect of removing each model or part |
| Does it know when to ask? | Errors found per review, error rate of automatic decisions, share automated |
| Does it hold up? | Results per time period, new against returning cards, one model failing, reviewers who are 90% right |
| Is it practical? | Training time, memory, response time (middle and slowest 5%) |

Plain accuracy is not a headline measure: with 3.5% fraud, approving everything scores 96.5%.

## 6. Avoiding false success

- **Time order.** Train on the past, tune on the next period, set cut-offs on the next, test on the last. A gap between them matches the simulated label delay.
- **No leaks.** Every step that learns from data is fitted on training data only. A test checks this.
- **Development test period:** at most three looks in the whole project, each recorded.
- **Sealed dataset:** not downloaded or explored until the algorithm is frozen in a tagged version. Its loader is written beforehand from the published column descriptions. It is opened once for that claim. If we fail and want to try again, we report the failure and need another unseen dataset.
- **Same effort for baselines.** Baselines get the same tuning budget as our method.
- **Uncertainty.** At least five seeds, and ranges computed over blocks of time.

The seal is enforced by code and by the record. It depends on us following it, and the report will say that.

### When something fails

1. Record it.
2. Find out why: data, model, scores, consensus or measurement.
3. Write one expected cause and change one thing.
4. Compare on tuning data across several periods.
5. Keep it only if it helps consistently.

After three failed rounds on the same problem, we stop repeating and bring the owner options: different features, model, dataset or consensus design.

## 7. Training within our hardware

Measured on the development laptop: Intel i5-10310U, 8 threads, 30 GB memory, **no NVIDIA GPU**.

- One training run: at most 15 minutes, 12 GB memory and 6 threads. A tuning session: at most 2 hours.
- Prepared data is saved once as Parquet and reused. Training stops early when it no longer improves.
- Quick experiments may use a sample. Published numbers never do.
- Time and peak memory are recorded for every run. Renting a GPU needs the owner's approval.

## 8. Application

```mermaid
flowchart LR
  D[Dataset scripts] --> T[Training and evaluation]
  T --> R[(Experiment record)]
  T --> M[Checked model files]
  M --> A[Backend API]
  A --> P[(Postgres)]
  W[Website] --> A
  R --> W
```

**Backend:** FastAPI, sharing the exact scoring code used in evaluation.
**Database:** Postgres, with versioned migrations. This is new since the research page, because the review queue and decision history need storage.
**Website:** Next.js.

| Page | Purpose |
|---|---|
| Overview | What it is and the main finding |
| Try it | Pick or adjust an example, see each model's score, the decision and why |
| Review queue | A signed-in reviewer handles cases the models disagree on |
| Benchmarks | Results, ranges, failures, and which run produced each number |
| Models | What each model is for, trained on, and bad at |
| Report | The citable paper, with download |
| Terms, Privacy, Cookies, Data credits | Legal pages, linked from every page. Rules in [ENGINEERING.md](ENGINEERING.md#legal-pages) |

**Stored data:** `model_version`, `case`, `model_score`, `decision`, `review`, `outcome` (arrives later), `audit_event`, `user_role`. A decision is never edited; corrections are new rows. The public site shows **synthetic cases only**, because the real datasets cannot all be republished. If dataset terms do not allow serving a model trained on them, the live demo uses a model trained on synthetic data and says so. Benchmark pages still show the real results.

Engineering and security rules are in [ENGINEERING.md](ENGINEERING.md).

**The existing SMS code** is replaced, not extended. Useful parts are reused only after they pass the new checks. The rest is removed when the first new version works, and stays in git history.

## 9. Stages and points of achievement

| Stage | Point of achievement | Owner approves |
|---|---|---|
| **0. Foundation** | Clean install, automatic checks, experiment recorder, synthetic end-to-end run | Scope |
| **1. Data** | Data loaded, checked and split by time, with a data report | Dataset terms |
| **2. Models** | Three recorded models with individual results and an error analysis | |
| **3. Consensus** | Every step in section 4 compared; our method designed and improved | Method before freezing |
| **4. Stress tests** | Late answers, changing fraud, limited and imperfect reviewers, second dataset | |
| **5. Final test** | Frozen version, sealed dataset opened once, result recorded | **Opening the seal** |
| **6. Application** | Backend and website working with tested models | Design and hosting |
| **7. Release** | Security check, report, citation and public site | **Publishing** |

A thin version of the application is built in stage 0, so integration problems appear early.

**A stage is done when** its results are recorded, tests pass on a clean install, the documents match the code, and open problems are listed.

## 10. Not in this version

Real payments or customer data; use as a real fraud system; language models; smart contracts; mobile apps; automatic retraining in production; support for several organisations.

## 11. Main risks

| Risk | Response |
|---|---|
| Boosted trees beat every combination | Compare on review quality as well as score. A clear negative result still meets level 2 |
| Fraud changes and breaks the error limit | Measure when it breaks, and send more cases to people |
| Too many experiments make luck look like progress | Record every run, limit test looks, use the sealed dataset |
| Someone publishes the same idea | Compare with it openly; the benchmark keeps its value |
| Score adjustment does not carry over to new data, as [one study of language models](https://github.com/AMGrobelnik/ai-invention-09edc5-dissent-gated-consensus-calibration-port) found | Measure it per time period and per dataset; refit it only on past data |
| Dataset terms block a use | Check before use; reserves are listed |
| Scope grows | New ideas go to `DECISIONS.md` and wait for the next version |

## 12. Owner input

| # | Question | Default if approved as is | Needed by |
|---|---|---|---|
| 1 | Accept the IEEE-CIS rules on Kaggle | Without it, BAF becomes the development dataset and ULB the second check | Stage 1 |
| 2 | Cost units and the 5% capacity and improvement values | As proposed above | Stage 1 |
| 3 | Name | **Decided:** DissentGate. See [DECISIONS.md](DECISIONS.md) | Done |
| 4 | Licences | Apache-2.0 for code, CC BY 4.0 for the report | Stage 0 |
| 5 | Hosting and database | Vercel for the site, a new Supabase project for Postgres and sign-in, backend host chosen later | Stage 6 |
| 6 | Author name for citation | Asked before release | Stage 7 |
| 7 | Legal pages: operator name, country, contact address | Pages stay marked as drafts and the site is not launched | Stage 6 |

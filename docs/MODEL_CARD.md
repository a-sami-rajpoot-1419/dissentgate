# Model card: DissentGate card model, version 1

**A research model for simulated card payments. It must not decide about real people or real money.**

| | |
|---|---|
| Files | [Release `model-v1`](https://github.com/a-sami-rajpoot-1419/dissentgate/releases/tag/model-v1): `trees.npz`, `about.json` |
| Fingerprint | `0b542fc3aea5e931cf4606a45ea91cdae3cd6b93acfedec2fdee6c2a383d546a` (SHA-256 of the two files' SHA-256 values, joined) |
| Kind | Boosted trees: three first trees rate each payment, five second trees also see the card's past and those ratings |
| Input | One payment, the card's earlier payments, and three counts about the shop's last day |
| Output | The chance of fraud, turned into approve, ask a person, or block |
| Author | Abdul Sami Bin Anwar |
| Licence | Apache-2.0. Attribution for the data is in the release's `NOTICE` |

## Training

- **Data:** [CardHistory-Fraud](https://huggingface.co/datasets/toloka/CardHistory-Fraud) by Toloka, built on IBM's TabFormer. Payments, people and fraud are simulated.
- **Period:** January 2014 to May 2018, with 33,519 frauds and a tenth of the honest payments: 801,443 rows.
- **Not used:** no IEEE-CIS or BAF data went into this model.

## Results

One exam on 3,004,926 payments from July 2018 to March 2020, opened once, with rules written first. Fraud caught at five false alarms per catch:

| | Caught | 95% range |
|---|---|---|
| This model, no fraud answers from the test years | **86.9%** | 85.3% to 88.4% |
| This model, answers 30 days late | **90.8%** | 89.4% to 92.0% |
| Best published network | 85.0% | not published |
| Published boosted trees | 76.1% | not published |

Details and weak spots are in the [final exam](results/final-exam.md). One payment takes about 14 ms on a laptop, without network time.

## How a decision is made

Prices are our assumption: missed fraud 100, wrong block 10, asking a person 2.

- **Block** when the chance of fraud is 9.1% or more, because blocking is then the cheaper mistake.
- **Ask a person** first when a review is expected to save more than 1.1 points. That is a chance between about 3.1% and 69%.
- **Approve** otherwise.

The line for asking was set on 2017, so that 0.5% of payments go to a person. **It was not part of the final exam.** On 2017 it changes the cost per 1,000 payments like this:

| | Cost | Fraud caught |
|---|---|---|
| Nobody asked | 46.0 | 79.4% |
| Reviewers always right | 29.4 | 87.2% |
| Reviewers right 90 times in 100 | 37.6 | 84.6% |
| Reviewers right 70 times in 100 | 53.9 | 79.5% |

Asking people who are often wrong costs more than asking nobody. These numbers come from the rehearsal model and from the year the line was set on.

## Limits

- **Simulated data.** The fraud follows known recipes. Nothing here shows that the model works at a real bank.
- **It ages.** The share caught fell from 93.7% to 84.0% over 21 months without retraining.
- **Weak on some fraud.** It catches 67% at breached shops, and 33% of fraudulent subscriptions when no answers arrive.
- **New customers are not well tested.** The same 2,000 simulated people appear in training and in the exam.
- **Real payments were harder.** Related trees with card memory did not beat trees without it on Kaggle's real payments. See the [Kaggle entry](results/kaggle-entry.md).

## Do not use it for

- approving, blocking or investigating real payments, people or accounts
- credit, insurance, employment or identity decisions
- any claim about how a real bank's fraud looks

## Example cards

`cards.npz` and `stories.json` hold six simulated cards for the live demo. The payments shown are from June 2018, after the training period. They were **picked by hand after seeing the model's answers**, including one fraud it misses, so they show behaviour and not accuracy.

## Repeat it

```bash
uv run dissentgate history-prepare
uv run dissentgate history-final-model train
uv run dissentgate history-review-line
uv run dissentgate history-demo-cards
```

The dataset is a large download, and training takes about 10.5 GB of memory. The record of every run is in [`experiments/registry.jsonl`](../experiments/registry.jsonl).

# Late entry on Kaggle: IEEE-CIS Fraud Detection

**Our agreed entry, with card memory, landed in the lower half of the leaderboard. The same trees without card memory did better and landed in the middle. Neither comes near the top 20%.**

Submitted on 29 December 2026, after the competition closed, so neither entry has an official place. The rules were [written first](../DECISIONS.md), and each file was submitted once.

## Scores

ROC AUC, the competition's measure. Kaggle scored hidden payments that we have no answers for.

| Entry | Rehearsal | Public score | Private score | Would-be place among 6,351 teams |
|---|---|---|---|---|
| Trees with card memory (agreed entry) | 0.8859 | 0.9262 | **0.8951** | about 4,549 (top 72%) |
| Same trees, all facts, no card memory | 0.8997 | 0.9426 | **0.9111** | about 3,153 (top 50%) |

The final ranking uses the private score, from about 80% of the hidden payments. For comparison, on the private leaderboard:

| | Private score |
|---|---|
| First place | 0.9459 |
| Top 10% | 0.9282 |
| Top 20% | 0.9264 |
| Middle team | 0.9110 |

## What it shows

- **Card memory, as entered here, does not help on this data.** It lost in the rehearsal and again on Kaggle, by about the same amount. In our [earlier tests](card-memory.md) it cut costs by 10% to 12%, but there it also knew which cards had confirmed fraud in the period before, and there was no gap before the test.
- **The cause is not known.** The entry differs from the trees without memory in three ways at once: memory was added, facts that name a card were removed, and the two facts about confirmed fraud were missing.
- **The rehearsal warned us correctly.** It picked the same winner before any Kaggle score existed.

## How it was made

- Both files come from the same run, `dissentgate kaggle-entry enter`: all 590,540 labelled payments, five seeds, settings from our earlier tuning and nothing tuned for this entry.
- The second file was added after the rehearsal and before any Kaggle score. That is why the first stays the agreed entry.
- Rehearsal: trained on periods 0 to 3, period 4 left out, judged once on periods 5 and 6. The 95% range of the gain from memory was -0.024 to -0.001.
- SHA-256 of the files: `3f48efec7c032c8f62cbf8de3f5b405e68d99474167aeba50d1a6fff11f222cc` with memory, `3e99eeda225922bffb7237a39a2a4ca60af3d68d30d64164fd7c8dfcf60b826b` without.

## Limits

- Scores and places were read from Kaggle's pages on 29 December 2026. A script in this repository cannot repeat that step.
- Teams in 2019 could submit many times and see a public score each time. We submitted each file once, but years later, when more was known about this data. Finding cards by the day of first use, for example, came from that competition.
- ROC AUC measures ranking only. It says nothing about cost or about which payments to block.
- All labelled periods are now used, so this dataset can no longer give us an untouched test of our own.

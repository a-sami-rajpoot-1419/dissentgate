# Why did card memory win in our tests and lose on Kaggle?

**It had no fresh fraud answers. Card memory helped on real payments when it knew which cards had confirmed fraud in the period before. Its other half, what a card did recently, did not help reliably without those answers.**

This explains a loss we already knew about, on data we had already used. It is not a new win. The [rules](../DECISIONS.md) were written before the run, and our written guess was that fresh answers matter most.

## What was tested

Three things differed between our [winning tests](card-memory.md) and the [Kaggle entry](kaggle-entry.md):

- **Fresh fraud answers:** how many frauds were confirmed on the same card in the period before.
- **Facts that name a card:** facts that work almost like a card's name. The Kaggle entry left them out.
- **No gap:** the test follows the training directly, without a skipped month.

Starting from the Kaggle setup, each was put back alone. Every number is the lead in ROC AUC over the same trees without memory, on the same payments, with the 95% range in brackets. Below zero means that memory made things worse.

## The three suspects

How much each one gives back to the Kaggle setup:

| Put back alone | Period 3 | Period 4 | A cause by the rule? | Enough alone to win? |
|---|---|---|---|---|
| Fresh fraud answers | +0.040 (+0.029 to +0.053) | +0.036 (+0.025 to +0.048) | **Yes, the largest** | **Yes** |
| Facts that name a card | +0.017 (+0.008 to +0.026) | +0.011 (+0.003 to +0.018) | Yes | No |
| No gap | -0.004 (-0.011 to +0.004) | +0.004 (-0.002 to +0.010) | Not shown | No |

## All eight mixes

| Setup with memory | Period 3 | Period 4 |
|---|---|---|
| **With a gap** | | |
| Kaggle setup: no answers, no naming facts | -0.014 (-0.023 to -0.006) | -0.016 (-0.022 to -0.009) |
| Naming facts | +0.003 (-0.001 to +0.008) | -0.005 (-0.009 to -0.001) |
| Fresh answers | +0.027 (+0.016 to +0.038) | +0.021 (+0.012 to +0.031) |
| Fresh answers and naming facts | +0.029 (+0.020 to +0.040) | +0.023 (+0.014 to +0.033) |
| **Without a gap** | | |
| No answers, no naming facts | -0.017 (-0.026 to -0.010) | -0.012 (-0.017 to -0.007) |
| Naming facts | +0.001 (-0.002 to +0.005) | +0.004 (+0.002 to +0.006) |
| Earlier winning setup: fresh answers | +0.005 (-0.002 to +0.009) | +0.007 (+0.002 to +0.013) |
| Fresh answers and naming facts | +0.008 (+0.003 to +0.013) | +0.009 (+0.004 to +0.014) |

## What can be claimed

- **Memory with fresh answers led in all eight comparisons**, two setups with and without a gap on two periods. In seven of them the range is above zero.
- **Without fresh answers, memory is not worth adding on this data.** With all facts kept, the lead goes from -0.005 to +0.004.
- **Removing the facts that name a card was a mistake for the Kaggle entry.** That step made the trees worse, and memory without answers did not make up for it.
- **The large lead with a gap is partly the value of newer information.** There, memory knows the skipped month's confirmed frauds, and the trees without memory do not. This is fair for a bank whose model is a month old, but trees retrained on that month would close part of the lead. Without a gap both sides have learned from the same answers, and the lead is only 0.005 to 0.009.

## Limits

- The loss repeated clearly. The win of the earlier setup repeated in both periods, but in period 3 its range includes zero. The rule did not say whether a win needs its whole range above zero; the program, written before the run, only asks for a lead.
- Without a gap the trees also learn from one period more, so "no gap" means both newer and more data.
- Only two periods of one dataset, both used before, and period 4 also trained the Kaggle entry. The ranges do not cover differences between months.
- It is assumed that every fraud of a period is confirmed when the next one starts. Real answers can come later or never.
- ROC AUC measures ranking only. The cost was not measured in this test.
- The [final exam](final-exam.md) on simulated histories gave a different picture: there, memory did well without answers from the test years. What holds on one dataset need not hold on another.

## How it was made

`dissentgate cards-memory-cause`: nine training runs and one verdict, `20261229T100346-f89e6b60` in `experiments/registry.jsonl`. Trees with their recorded settings, seeds 0, 1 and 2 joined by average log-odds, nothing tuned. The ranges come from drawing whole card groups 300 times. The test period was not opened.

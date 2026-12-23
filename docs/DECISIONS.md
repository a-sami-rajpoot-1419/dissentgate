# Decisions

Newest first. Entries are not rewritten; a changed decision gets a new entry.

| Date | Decision | Reason | Decided by |
|---|---|---|---|
| 2026-12-23 | Stage 3 round 3 counts as failed, although the written rule was met on paper by stacking and our method. Period 4 stays unused and unscored. The owner chooses what comes next | The boosted trees they were compared with were badly scaled by our own correction step. Against the trees' own scores, neither method was cheaper on both periods. This check was added after seeing the results, and it only makes our claim harder. BAF is not affected: perfect scaling would save the trees 0.1% there, against 24.5% here. See [the results](results/stage-3-cards.md) | Agent, under the scope |
| 2026-12-23 | Correction before the longer run: the best tree setting peaked at 475 rounds, inside the limit. The longer run, now up to 1,200 rounds, goes to the best setting that was still improving at 600, and the better of the two is used | 0.5767 against 0.5765, so the runner-up may win with more rounds. 1,200 rounds keep the run under the 15-minute limit | Agent, under the scope |
| 2026-12-23 | On IEEE-CIS the best trees get one more tuning step of up to 1,500 rounds, judged on period 3 as before. Decided during tuning, before any forecast or comparison was made | The tree tries were still improving at 600 rounds. An undertrained baseline would make combining look better than it is. This helps the baseline, not our method | Agent, under the scope |
| 2026-12-23 | Changed before any model was scored on IEEE-CIS: at most 600 rounds, `V` columns dropped when more than 85% alike, and yes/no columns only for values in at least 5% of rows. Period 4 is not even scored unless round 3 succeeds | Timing showed the first plan needed over five hours, against the two-hour limit in the scope | Agent, under the scope |
| 2026-12-23 | Stage 3 round 3 changes one thing: the dataset. IEEE-CIS joins as a second development dataset, with the same steps, costs, 5% review share, number of tries and seeds. **Expectation:** stacking or our method costs less than the boosted trees alone, averaged over 5 seeds, on both periods 2 and 3. **If so,** the chosen settings are judged once on period 4. **If not,** period 4 stays unused, the round counts as failed, and the owner gets options. Written before any model saw this data | DAUNT's authors report that combining helps on this data, though with a random split. BAF results stay as they are | Owner chose the dataset; agent wrote the rule |
| 2026-12-23 | IEEE-CIS is cut into seven periods of 26 days: 0–2 train, 3 tune, 4 confirm, 5 unused, 6 test. Kaggle's own test files have no answers and are not used | The file covers exactly 182 days, and this copies the BAF split. A time split also avoids having payments of one card on both sides of a random cut | Agent, under the scope |
| 2026-12-23 | On IEEE-CIS the trees may use up to 127 leaves and 800 rounds, against 63 and 500 on BAF. Near copies among the `V` columns are dropped, and common values, counts and gaps get their own columns | The data is much wider, and a weak tree model would make combining look good for the wrong reason. Every model still gets 12 tries | Agent, under the scope |
| 2026-12-23 | Stage 3 paused after two failed rounds, before using month 4. No method is frozen | Neither better weighting nor other kinds of model beat boosted trees alone on BAF. The measured limit suggests the data leaves too little room. See [stage 3 results](results/stage-3.md) | Agent; next step is the owner's |
| 2026-12-23 | Reviews are chosen by expected cost, not by disagreement, unless later data shows otherwise | Disagreement was worse in all 25 like-for-like comparisons on BAF | Agent, under the scope |
| 2026-12-23 | Stage 3 uses rolling months: for each month from 1 to 4 the models train on earlier months only. Methods are chosen on months 2 and 3 and confirmed on month 4 once. Split name `baf-rolling-months-1-to-4` | Gives several periods to compare, as the scope asks, and keeps one clean check. Month 3 also chose the base model settings, which affects every method alike | Agent, under the scope |
| 2026-12-23 | DAUNT is rebuilt from the paper with our three models instead of its five, and without class weighting. Both its review rules are tested | Compares ways of combining, not base models. Its code was not downloaded; two details that did not display in the paper do not affect which cases are reviewed | Agent, under the scope |
| 2026-12-23 | "Situations" are found from where the shared weights were wrong, not from the average error | A test showed that average error misses a model that reads a group backwards | Agent, under the scope |
| 2026-12-23 | The three drifting `velocity` columns stay in the models | Dropping them lowered month 3 PR-AUC slightly for two of three models, so the rule written before the runs says keep | Agent, by the recorded rule |
| 2026-12-23 | Wrong blocks per age group are reported for every later method, including consensus | Honest people over 50 are blocked far more often than those under 30, even though the models do not see age. See the [stage 2 results](results/stage-2.md) | Agent, under the scope |
| 2026-12-23 | Age, income and employment status are left out of the models. They are used only to check fairness, and in one labelled comparison version | A model could refuse honest people because of their age | Owner |
| 2026-12-23 | Stage 2 trains on months 0–2, chooses on month 3 and judges on month 4. Each model gets 12 recorded tries, chosen by PR-AUC | Month 4 stays free of stage 2 choices, so its results are honest, and no test look is used | Agent, under the scope |
| 2026-12-23 | Columns with missing values get an extra yes/no column | The data report shows that missing values carry a signal | Agent, under the scope |
| 2026-12-23 | BAF is the development dataset; its CC BY-NC-SA 4.0 terms are accepted. IEEE-CIS moves to second check | IEEE-CIS needs rules only the owner can accept | Owner |
| 2026-12-23 | BAF split: months 0–2 train, 3 tune, 4 calibrate, 5 unused, 6–7 test. The gap is only before the test, not between every period | BAF gives months only, so a gap costs a whole month. All fitting happens at one moment, just before the test, so that is where late answers matter. Gaps everywhere would leave one test month and no way to see change over time | Agent; the owner can overrule it before stage 2 |
| 2026-12-23 | pyarrow added to read CSV and store Parquet | Parquet is in the scope; no known open vulnerability when checked | Agent, under the scope |
| 2026-12-23 | Finished, verified work in this repo is branched, merged and pushed without asking first. Force-pushes, deleting branches, skipping hooks, deploying and publishing still need approval | Owner's instruction | Owner |
| 2026-12-23 | Scope approved, with a new name and legal pages added | Owner's instruction | Owner |
| 2026-12-23 | Project renamed to **DissentGate** | The earlier name matched a live US trademark for threat-detection software (reg. 3533187) and existing fraud products | Owner |
| 2026-12-23 | LightGBM replaced by scikit-learn's histogram boosted trees | LightGBM has an unfixed flaw in reading model files (CVE-2026-92786). The replacement uses the same kind of algorithm, had no known open vulnerability when checked, and adds no dependency. XGBoost had none listed either, but a similar weakness has been [reported publicly](https://medium.com/@aviral23/i-found-5-security-vulnerabilities-in-xgboost-heres-what-happened-189327f97fbf) | Owner asked for a secure replacement; agent chose it |
| 2026-12-23 | All models are stored as plain number arrays and scored by our own code | Safe to load, and one scoring code path for tests and the app | Agent, under the scope |
| 2026-12-23 | Domain is payment decisions: approve, block or ask a person | Fits the owner's work in payments; public data exists | Owner |
| 2026-12-23 | Success includes useful negative findings; the main goal is a consensus method that works on an unseen dataset | Keeps the work honest and valuable either way | Owner |
| 2026-12-23 | A failure leads to diagnosis and a fix, not to abandoning the project | Owner's instruction | Owner |
| 2026-12-23 | Version 1 includes a frontend, a backend and stored data | Owner's instruction; replaces the "no database" idea in the research page | Owner |
| 2026-12-23 | The owner creates a new Supabase project named `dissentgate`. Railway is the backend host, with Render as the fallback | Railway's free plan gives $5 of use a month without a card. Hugging Face now needs a paid plan to create Docker Spaces | Owner |
| 2026-12-23 | Git history rewritten to replace the former name; old and new commit IDs are listed in `experiments/commit-map.txt` | The former name is another company's trademark. The list keeps recorded runs traceable | Owner |
| 2026-12-23 | IEEE-CIS rules for this project: keep the data on the development machine; never print, log or commit rows, and give AI tools only summaries; do not publish models trained on it; when its code is published, also share it on the competition's Kaggle page | Sections 7 and 8 of the rules: non-commercial or academic use, no passing data to people who have not accepted, public competition code is shared on Kaggle under an open licence | Agent's reading of the rules, not legal advice |

## Name check, 23 December 2026

"DissentGate" had no exact match in the USPTO trademark search, TMview, PyPI, npm, GitHub or Hugging Face, and the .com, .ai, .io and .dev domains had no registration record.
Live US marks seen for "Dissent" cover beer, clothing, firearms, music and similar goods.

Known similar name: a research repository called "Dissent-Gated Consensus" (language models answering questions, June 2026). Our report must cite it and explain the difference.

This was a search, not legal clearance. A lawyer should check before any commercial use.

## Still needed from the owner

- Questions 5, 6 and 7 in section 12 of the [scope](SCOPE.md).

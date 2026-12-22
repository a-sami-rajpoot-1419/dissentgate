# DissentGate

A research prototype for one question: **when several models vote on a decision, does giving more weight to the ones with a better track record actually help?**

> **Status: being rebuilt.** Earlier versions of this README claimed 96.2% accuracy and production readiness. Neither was backed by a reproducible measurement, so both claims were removed. No performance figure will appear here until a script in this repo produces it.

The plan is in [docs/SCOPE.md](docs/SCOPE.md): a tool that uses agreement between fraud models to approve, block or ask a person. **None of it is built yet.** What follows describes the old code it will replace.

## What is here today

- `backend/consensus/`: weighted voting. Each model's weight rises or falls depending on whether its past votes were right.
- `backend/models/`: scikit-learn classifiers (Naive Bayes, logistic regression, random forest, SVM).
- `backend/data/`: loader for the public [UCI SMS Spam Collection](https://archive.ics.uci.edu/dataset/228/sms+spam+collection), used as the first test problem.
- `backend/api/`, `frontend/`: an API and a dashboard from the first version.

## Known problems

- `pip install -r requirements.txt` fails on conflicting `pydantic` pins, and the test suite does not pass on a clean install.
- The text features are fitted before the train/test split, so test data leaks into training.
- The API does not serve the same pipeline that training produces.
- The frontend does not build: its API client was never committed.
- Weights only change when correct answers are fed back, and models that all agree never change them.

## Secrets

Copy `.env.example` to `.env` and fill in real values there. `.env` is gitignored. See [AGENTS.md](AGENTS.md) for the rules.

The original design notes are in [docs/archive](docs/archive); their figures are targets, not results.

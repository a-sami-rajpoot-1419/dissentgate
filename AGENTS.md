# DissentGate: rules for anyone (or any agent) changing this repo

## Secrets: never in a file, never in a commit
This repo once leaked a database password and an admin key. These rules exist so it cannot happen again.

- Never write a real password, key, token or connection string into any file: code, tests, docs, SQL, notebooks, logs or comments. Not even "temporarily".
- Real values live only in `.env` (or `frontend/.env.local`), which is gitignored. `.env.example` lists variable names with empty or placeholder values.
- Code reads secrets from the environment and fails with a clear error if one is missing. No default secrets.
- Never print or log a secret. Debug output shows whether it is set, not its value.
- Do not commit logs, model files, datasets or `.env` files. Do not use `git add -f` to get past `.gitignore`.
- Secret scanning runs in CI (`.github/workflows/secret-scan.yml`). Fix a finding; do not skip the check.
- If a secret is ever committed: revoke it first, then clean history. Deleting the file is not enough.

## Results: measured or not claimed
- Every published number comes from a script in this repo and names the data, split and seed behind it.
- No hardcoded metrics in the README, docs or site. Unmeasured means "not measured".
- Report variance and baselines, including when the simple baseline wins.

## Housekeeping
- No status reports, phase summaries or debug scripts in the repo root. Tests go in the package's `tests/` folder.

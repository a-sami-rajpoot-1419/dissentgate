#!/usr/bin/env bash
# Prints "commit=<sha>" if the commit is on main and passed every check there. Otherwise fails.
set -euo pipefail
asked="$1"
[[ "$asked" =~ ^[0-9a-f]{40}$ ]] || { echo "Give a full commit: 40 letters and digits." >&2; exit 1; }
git merge-base --is-ancestor "$asked" origin/main || { echo "$asked is not on main." >&2; exit 1; }
for name in python web product; do
  passed=$(gh api "repos/$GITHUB_REPOSITORY/commits/$asked/check-runs?check_name=$name&filter=latest" \
    --jq '[.check_runs[].conclusion] | length > 0 and all(. == "success")')
  [[ "$passed" == true ]] || { echo "The check \"$name\" has not passed on $asked." >&2; exit 1; }
done
echo "commit=$asked"

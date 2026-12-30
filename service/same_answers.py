"""Asks two running services every example payment, and many changed ones. Any difference fails.

python service/same_answers.py <address> <other address>
"""

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

CHANGES: list[dict[str, Any]] = [
    {},
    {"amount": 1.0},
    {"amount": 1999.99},
    {"way": "online"},
    {"way": "swipe"},
    {"minutes_after_last": 1},
    {"amount": 640.5, "way": "chip", "minutes_after_last": 4000},
    {"amount": -1},  # refused, in the same words
]


def ask(address: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    headers = {
        "authorization": f"Bearer {os.environ['DISSENTGATE_API_TOKEN']}",
        "content-type": "application/json",
    }
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(address + path, data, headers)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=60) as reply:  # noqa: S310
            answer: dict[str, Any] = json.load(reply)
    except urllib.error.HTTPError as refusal:
        answer = {"status": refusal.code, **json.load(refusal)}
    # These differ from one request to the next, even on the same service.
    for part in (answer, answer.get("without_memory", {})):
        part.pop("milliseconds", None)
        part.pop("request_id", None)
    return answer


def main(one: str, other: str) -> None:
    listing = ask(one, "/v1/stories")
    if listing != ask(other, "/v1/stories") or ask(one, "/v1/model") != ask(other, "/v1/model"):
        raise SystemExit("The two services describe different models or cards.")
    asked = 0
    for story in listing["stories"]:
        for step in range(len(story["steps"])):
            for changes in CHANGES:
                body = {"story": story["id"], "step": step, "changes": changes}
                first, second = ask(one, "/v1/judge", body), ask(other, "/v1/judge", body)
                if first != second:
                    raise SystemExit(f"{body}\n{first}\n{second}")
                asked += 1
    if not asked:
        raise SystemExit("There was nothing to compare.")
    print(f"ok  {asked} questions, the same answers")


if __name__ == "__main__":
    main(*sys.argv[1:])

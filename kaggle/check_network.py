"""Quick checks of train_network.py on a normal computer. Needs numpy and torch.

python kaggle/check_network.py [folder with the exported parts]
"""

import json
import re
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import torch
from train_network import DAY, SETTINGS, Data, Network, main, read, score, train

SMALL = SETTINGS | {"width": 32, "layers": 2, "heads": 2, "field": 8, "window": 32, "batch": 32}


def need(fine: object, fault: str) -> None:
    if not fine:
        raise SystemExit(f"FAILED: {fault}")


def made_up(cards: int = 300, each: int = 120) -> tuple[dict, dict]:
    """A theft here is a tiny payment, then a large one: only the order gives it away."""
    rng, n = np.random.default_rng(0), cards * each
    step = rng.integers(100, 2 * DAY, n).astype(np.int32)
    cents, answer = rng.integers(500, 9000, n).astype(np.int32), np.zeros(n, dtype=np.int8)
    cents[rng.random(n) < 0.2] = 100
    cents[rng.random(n) < 0.2] = 20_000
    answer[1:] = (cents[1:] == 20_000) & (cents[:-1] == 100)
    step[::each] = 5 * DAY
    answer[::each] = 0
    code = {k: rng.integers(1, 9, n) for k in ("shop", "place", "region", "trade", "how")}
    length = np.full(cards, each, dtype=np.int32)
    about = {"learn_from": 0, "answers_until": 90 * DAY, "judge_from": 100 * DAY}
    return about, {"length": length, "step": step, "cents": cents, "answer": answer, **code}


def check_order_and_scoring() -> None:
    about, columns = made_up(20)
    data = Data(about, columns, "cpu")
    net = Network(data.sizes, SMALL).eval()
    row, real = data.windows(data.start[:1], 32)
    tokens, numbers = data.fields[row].long(), data.numbers[row]
    before = net(tokens, numbers, real)[0]
    tokens[:, 20:], numbers[:, 20:] = 1, 9.0
    after = net(tokens, numbers, real)[0]
    need(torch.allclose(before[:, :20], after[:, :20], atol=1e-5), "a later payment leaks back")
    need(not torch.allclose(before[:, 20:], after[:, 20:], atol=1e-3), "a change has no effect")

    fast = score(net, data, 32, 8)
    for i in range(0, len(data.judge), 97):  # the same scores, one payment at a time
        at = int(data.judge[i])
        first, offset = int(data.start[at]), at - int(data.start[at])
        begin = first + max(0, -(-(offset - 31) // 8)) * 8
        row, real = data.windows(torch.tensor([begin]), 32)
        slow = net(data.fields[row].long(), data.numbers[row], real)[0][0, at - begin]
        need(abs(float(slow.detach()) - fast[i]) < 1e-3, "scores land on the wrong payment")
    print("order and scoring: fine")


def check_learning() -> None:
    about, columns = made_up()
    data = Data(about, columns, "cpu")
    hidden = columns["answer"][data.judge.numpy()]
    s = SMALL | {"steps": 1500, "rate": 3e-3, "report": 500}
    found = score(train(data, s, 0, 1, []), data, 32, 8)
    top = np.argsort(-found)[: int(hidden.sum())]
    share = hidden[top].mean()
    need(share > 0.8, f"the network misses an easy pattern: {share:.0%}")
    print(f"learning: finds {share:.0%} of the planted pattern")


def check_real_file(folder: Path) -> None:
    page = json.loads((folder / "final-try.ipynb").read_text())
    code = [c["source"] for c in page["cells"] if c["cell_type"] == "code"]
    fingerprint = re.search('FINGERPRINT = "([0-9a-f]{64})"', code[1])[1]
    about, columns = read(folder, fingerprint)
    data = Data(about, columns, "cpu")
    learn, answer = data.learn.numpy(), columns["answer"]
    late = np.r_[data.judge.numpy()]
    need((answer[late] == -1).all() and not learn[late].any(), "answers of 2017 are in the file")
    need((answer[learn] >= 0).all(), "training answers are missing")
    print(f"real file: {data.n:,} payments, no answers in the {len(late):,} judged ones")
    small = SMALL | {"steps": 40, "report": 20, "seeds": [0], "window": 128}
    data.judge = data.judge[:50_000]
    began, log = time.time(), []
    found = score(train(data, small, 0, 1, log), data, 128)
    need(
        np.isfinite(found).all() and log[-1]["loss"] < log[0]["loss"],
        "the tiny network does not learn",
    )
    print(f"real file: a tiny network trains and scores, {time.time() - began:.0f} s")
    with tempfile.TemporaryDirectory() as out:
        try:
            main(folder, Path(out), "0" * 64, SETTINGS)
        except SystemExit as stop:
            print("changed file: refused.", stop)
        else:
            need(False, "a changed file was accepted")


if __name__ == "__main__":
    torch.set_num_threads(4)
    check_order_and_scoring()
    check_learning()
    if len(sys.argv) > 1:
        check_real_file(Path(sys.argv[1]))

"""Trains the last partner for our trees: a network that reads a card's payments in order.

Runs on Kaggle with a graphics card and no internet. It needs no key and no account, and it reads
only the attached data file. That file has no fraud answers after November 2016, so the network
cannot see the answers it will be judged on. The judging happens later, on our own laptop.

The design and settings follow the published "Teacher 5M" of Toloka's CardHistory-Fraud benchmark
(Apache-2.0). Differences: our own code, training stops in November 2016, no choosing of the best
moment (the last step counts), and no same-card comparison, which does not change the fraud score.
"""

import hashlib
import json
import lzma
import math
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

DAY = 1440
SETTINGS = {
    "width": 256,
    "layers": 6,
    "heads": 8,
    "field": 32,
    "window": 128,
    "batch": 64,
    "steps": 12_000,
    "rate": 3e-4,
    "decay": 0.05,
    "warmup": 100,
    "with_fraud": 0.3,  # share of windows picked because they hold a fraud
    "forget": 0.1,  # shop and place are hidden this often, so the network does not lean on them
    "dropout": 0.1,
    "seeds": [0, 1, 2],
    "most_hours": 9.0,  # stop early if all seeds would take longer than this
}


def read(folder: Path, fingerprint: str) -> tuple[dict, dict[str, np.ndarray]]:
    """Join the parts, check that nothing changed on the way, and unpack the columns."""
    blob = b"".join(p.read_bytes() for p in sorted(folder.rglob("final-try-*.bin")))
    if hashlib.sha256(blob).hexdigest() != fingerprint:
        raise SystemExit("The data file is incomplete or changed. Upload all parts again.")
    size = int.from_bytes(blob[:8], "little")
    about, at, columns = json.loads(blob[8 : 8 + size]), 8 + size, {}
    for c in about["columns"]:
        raw = np.frombuffer(lzma.decompress(blob[at : at + c["bytes"]]), dtype=np.uint8)
        kind = np.dtype(c["type"])
        columns[c["name"]] = raw.reshape(kind.itemsize, -1).T.copy().view(kind).ravel()
        at += c["bytes"]
    return about, columns


class Data:
    """All payments on the device, sorted by card and time."""

    def __init__(self, about: dict, col: dict[str, np.ndarray], device: str) -> None:
        lengths = col["length"].astype(np.int64)
        ends = np.cumsum(lengths)
        starts = np.repeat(ends - lengths, lengths)
        first = np.arange(len(starts)) == starts
        steps = col["step"].astype(np.int64)  # a card's first entry is a date, the others are gaps
        total = np.cumsum(steps)
        minute = total - np.repeat((total - steps)[ends - lengths], lengths)
        gap = np.where(first, 0, steps)
        amount = col["cents"] / 100
        trainable = minute < about["answers_until"]
        size = np.sign(amount) * np.log1p(np.abs(amount))
        cuts = np.unique(np.quantile(size[trainable], np.linspace(0, 1, 65)[1:-1]))
        bins = np.searchsorted(cuts, size) + 1
        hour = (minute % DAY) / 60
        fields = [
            col["shop"],
            col["place"],
            col["region"],
            col["trade"] + 1,
            col["how"] + 1,
            bins,
            np.where(first, 24, np.minimum(np.log2(gap + 1).astype(np.int64), 22) + 1),
            hour.astype(np.int64) + 1,
            (minute // DAY) % 7 + 1,
        ]
        self.sizes = [int(f.max()) + 1 for f in fields]
        self.device, self.n = device, len(minute)
        put = lambda a, t: torch.from_numpy(np.ascontiguousarray(a)).to(device, t)  # noqa: E731
        self.fields = put(np.stack(fields, 1).astype(np.int32), torch.int32)
        angle = hour / 24 * 2 * np.pi
        numbers = np.stack([size / 4, np.log1p(gap) / 8, np.sin(angle), np.cos(angle)], 1)
        self.numbers = put(numbers.astype(np.float32), torch.float32)
        self.start = put(starts, torch.int64)
        self.end = put(np.repeat(ends, lengths), torch.int64)
        learn = trainable & (minute >= about["learn_from"])
        self.learn = put(learn, torch.bool)
        self.fraud = put(np.maximum(col["answer"], 0), torch.float32)
        last = np.r_[starts[1:] != starts[:-1], True]
        self.follows = put(learn & ~last & np.r_[learn[1:], False], torch.bool)
        self.rows = put(np.flatnonzero(learn), torch.int64)
        self.frauds = put(np.flatnonzero(learn & (col["answer"] == 1)), torch.int64)
        self.judge = put(np.flatnonzero(minute >= about["judge_from"]), torch.int64)

    def windows(self, start: torch.Tensor, length: int) -> tuple[torch.Tensor, torch.Tensor]:
        row = start[:, None] + torch.arange(length, device=self.device)
        real = row < self.end[start][:, None]
        return torch.where(real, row, 0), real


class Network(nn.Module):
    def __init__(self, sizes: list[int], s: dict) -> None:
        super().__init__()
        width, field = s["width"], s["field"]
        self.tables = nn.ModuleList(nn.Embedding(n, field, padding_idx=0) for n in sizes)
        self.place = nn.Parameter(torch.zeros(len(sizes), field))

        def layer(wide: int, heads: int, inner: int) -> nn.TransformerEncoderLayer:
            return nn.TransformerEncoderLayer(
                wide, heads, inner, s["dropout"], batch_first=True, norm_first=True
            )

        def two(inside: int) -> nn.Sequential:
            return nn.Sequential(nn.Linear(inside, width), nn.GELU(), nn.Linear(width, width))

        self.mix = layer(field, 2, 2 * field)
        self.join, self.number = two(len(sizes) * field), two(4)
        self.position = nn.Embedding(s["window"], width)
        self.layers = nn.ModuleList(layer(width, s["heads"], 4 * width) for _ in range(s["layers"]))
        self.norm, self.fraud = nn.LayerNorm(width), nn.Linear(width, 1)
        self.summary = nn.Linear(width, 64)
        self.next_trade, self.next_size = nn.Linear(64, sizes[3]), nn.Linear(64, sizes[5])

    def forward(self, tokens, numbers, real):
        b, n, f = tokens.shape
        x = torch.stack([t(tokens[..., i]) for i, t in enumerate(self.tables)], 2) + self.place
        x = self.mix(x.view(b * n, f, -1)).reshape(b, n, -1)
        x = self.join(x) + self.number(numbers)
        x = x + self.position(torch.arange(n, device=x.device))
        x = x * real[..., None]
        later = nn.Transformer.generate_square_subsequent_mask(n, device=x.device)
        for layer in self.layers:  # each payment sees only itself and earlier ones
            x = layer(x, src_mask=later, is_causal=True)
        x = self.norm(x)
        told = self.summary(x)
        return self.fraud(x).squeeze(-1), self.next_trade(told), self.next_size(told)


def train(data: Data, s: dict, seed: int, left: int, log: list[dict]) -> Network:
    torch.manual_seed(seed)
    gpu, device, n = data.device == "cuda", data.device, s["window"]
    net = Network(data.sizes, s).to(device)
    make = torch.optim.AdamW(net.parameters(), s["rate"], weight_decay=s["decay"])
    rate = torch.optim.lr_scheduler.LambdaLR(
        make,
        lambda k: min(1, (k + 1) / s["warmup"]) * (1 + math.cos(math.pi * k / s["steps"])) / 2,
    )
    scaler = torch.amp.GradScaler(enabled=gpu)
    began, seen = time.time(), []
    for step in range(s["steps"]):
        chosen = torch.rand(s["batch"], device=device) < s["with_fraud"]
        any_row = data.rows[torch.randint(len(data.rows), (s["batch"],), device=device)]
        fraud = data.frauds[torch.randint(len(data.frauds), (s["batch"],), device=device)]
        reach = fraud + torch.randint(n // 2, (s["batch"],), device=device)
        fraud = torch.where(reach < data.end[fraud], reach, fraud)
        last = torch.where(chosen, fraud, any_row)
        start = torch.maximum(last - n + 1, data.start[last])
        row, real = data.windows(start, n)
        ready = torch.arange(n, device=device) >= n // 2  # enough of the past is in view
        judged = real & data.learn[row] & (ready | (start == data.start[last])[:, None])
        tokens = data.fields[row].long() * real[..., None]
        hidden = (torch.rand(row.shape, device=device) < s["forget"]) & real
        tokens[..., :2] = torch.where(hidden[..., None], 1, tokens[..., :2])
        with torch.autocast(device, torch.float16, enabled=gpu):
            score, trade, size = net(tokens, data.numbers[row], real)
        follows = judged & data.follows[row]
        after = data.fields[row[follows] + 1].long()
        loss = F.binary_cross_entropy_with_logits(score[judged].float(), data.fraud[row][judged])
        extra = F.cross_entropy(trade[follows].float(), after[:, 3])
        extra = extra + F.cross_entropy(size[follows].float(), after[:, 5])
        make.zero_grad(set_to_none=True)
        scaler.scale(loss + 0.3 * extra).backward()
        scaler.unscale_(make)
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        scaler.step(make)
        scaler.update()
        rate.step()
        seen.append(loss.detach())
        if (step + 1) % s.get("report", 500) == 0 or step + 1 == s["steps"]:
            now, spent = float(torch.stack(seen).mean()), time.time() - began
            log.append({"seed": seed, "step": step + 1, "loss": now, "seconds": spent})
            hours = spent / (step + 1) * s["steps"] * left / 3600
            print(f"seed {seed} step {step + 1}: loss {now:.4f}, {spent / 60:.0f} min", flush=True)
            if not math.isfinite(now):
                raise SystemExit("The training broke down: the loss is not a number.")
            if hours > s["most_hours"]:
                raise SystemExit(f"Too slow: this and the later seeds need {hours:.1f} hours.")
            seen = []
    return net


@torch.inference_mode()
def score(net: Network, data: Data, n: int, stride: int = 32) -> np.ndarray:
    """One score per judged payment, always with at least 96 earlier payments if they exist."""
    net.eval()
    offset = data.judge - data.start[data.judge]
    back = torch.div((offset - n + 1).clamp(min=0) + stride - 1, stride, rounding_mode="floor")
    start = data.start[data.judge] + back * stride
    begin, which = torch.unique(start, return_inverse=True)
    place, found = data.judge - start, torch.empty(len(data.judge), device=data.device)
    order = torch.argsort(which)
    edge = torch.searchsorted(which[order], torch.arange(len(begin) + 1, device=data.device))
    for i in range(0, len(begin), 256):
        row, real = data.windows(begin[i : i + 256], n)
        with torch.autocast(data.device, torch.float16, enabled=data.device == "cuda"):
            out = net(data.fields[row].long() * real[..., None], data.numbers[row], real)[0]
        here = order[edge[i] : edge[min(i + 256, len(begin))]]
        found[here] = out[which[here] - i, place[here]].float()
    return found.cpu().numpy()


def main(folder: Path, out: Path, fingerprint: str, settings: dict) -> None:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    about, columns = read(folder, fingerprint)
    data = Data(about, columns, device)
    print(f"{data.n:,} payments, {len(data.frauds):,} known frauds, {len(data.judge):,} to score")
    log: list[dict] = []
    for i, seed in enumerate(settings["seeds"]):
        net = train(data, settings, seed, len(settings["seeds"]) - i, log)
        np.save(out / f"network-seed{seed}.npy", score(net, data, settings["window"]))
        notes = {
            "data": fingerprint,
            "settings": settings,
            "log": log,
            "device": torch.cuda.get_device_name() if device == "cuda" else "cpu",
            "torch": torch.__version__,
        }
        (out / "notes.json").write_text(json.dumps(notes, indent=1))
        print(f"seed {seed} is done and saved", flush=True)

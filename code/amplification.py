"""The rules of AMPLIFICATION_RULES.md on the whole file of IoT-DH V3 (Kaggle, private, CPU, no internet). Only counts leave; no row is printed or saved.

    python amplification.py <folder with the CSV, or the CSV> <out folder> [--chunk 2000000]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

USE = {"tx_bytes": "float64", "rx_bytes": "float64", "dur": "float64", "Protocol": "string", "dport": "float64", "sport": "float64", "Label": "float64"}


def rules(d: pd.DataFrame) -> dict:
    """{name: (rows it speaks of, flagged)}"""
    tx, rx = d["tx_bytes"].to_numpy(), d["rx_bytes"].to_numpy()
    every = np.ones(len(d), bool)
    coap = (d["Protocol"].str.strip().str.lower() == "udp").fillna(False).to_numpy(bool) & (d["dport"].to_numpy() == 5683)
    r1 = (tx > 0) & (rx > 5 * tx)
    return {"R0": (every, rx > 5 * np.maximum(tx, 1)), "R1": (every, r1), "R1b": ((tx > 0) & (rx > 0), rx > 5 * tx), "R2 factor 2": (every, (tx > 0) & (rx > 2 * tx)),
            "R2 factor 10": (every, (tx > 0) & (rx > 10 * tx)), "R3": (coap, r1), "D": (every, d["dur"].to_numpy() <= 0.018395)}


def kappa(n) -> float:
    """From the counts n[label][flag]."""
    n = np.asarray(n, float)
    t = n.sum()
    if not t:
        return float("nan")
    seen, by_chance = np.trace(n) / t, float((n.sum(0) * n.sum(1)).sum()) / t ** 2
    return float("nan") if by_chance == 1 else (seen - by_chance) / (1 - by_chance)


def main(argv=None) -> dict:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("out")
    ap.add_argument("--chunk", type=int, default=2_000_000)
    a = ap.parse_args(argv)
    f = Path(a.csv)
    if f.is_dir():
        f = next(iter(sorted(f.rglob("IoT-DH Dataset.csv"))), None) or sys.exit(f"«IoT-DH Dataset.csv» not found under {a.csv}")
    counts, traffic, rows, left = {}, {k: [0, 0] for k in ("rows", "udp", "udp, dport 5683", "udp, sport 5683", "tx_bytes = 0", "rx_bytes = 0")}, 0, 0
    for d in pd.read_csv(f, usecols=list(USE), dtype=USE, chunksize=a.chunk):
        rows += len(d)
        ok = d[["tx_bytes", "rx_bytes", "dur", "Label"]].notna().all(axis=1) & d["Label"].isin([0, 1])
        left += int((~ok).sum())
        d = d[ok]
        y = d["Label"].to_numpy(int)
        for name, (speaks, flag) in rules(d).items():
            c = counts.setdefault(name, np.zeros((2, 2), np.int64))
            np.add.at(c, (y[speaks], flag[speaks].astype(int)), 1)
        udp = (d["Protocol"].str.strip().str.lower() == "udp").fillna(False).to_numpy(bool)
        for name, m in (("rows", np.ones(len(d), bool)), ("udp", udp), ("udp, dport 5683", udp & (d["dport"].to_numpy() == 5683)), ("udp, sport 5683", udp & (d["sport"].to_numpy() == 5683)),
                        ("tx_bytes = 0", d["tx_bytes"].to_numpy() == 0), ("rx_bytes = 0", d["rx_bytes"].to_numpy() == 0)):
            for lab in (0, 1):
                traffic[name][lab] += int((m & (y == lab)).sum())
    here = Path(__file__).resolve().parent / "AMPLIFICATION_RULES.md"
    res = {"csv": f.name, "rows": rows, "rows_left_out": left, "definitions_sha256": hashlib.sha256(here.read_bytes().replace(b"\r\n", b"\n")).hexdigest() if here.exists() else "not beside the script",
           "rules": {k: {"rows": int(c.sum()), "flagged": int(c[:, 1].sum()), "share_flagged": float(c[:, 1].sum() / max(1, c.sum())), "kappa": kappa(c),
                         "label 0: not flagged, flagged": c[0].tolist(), "label 1: not flagged, flagged": c[1].tolist()} for k, c in counts.items()},
           "traffic": {k: {"rows": sum(v), "share": sum(v) / max(1, sum(traffic["rows"])), "label 0": v[0], "label 1": v[1]} for k, v in traffic.items()}}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "amplification.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    main()

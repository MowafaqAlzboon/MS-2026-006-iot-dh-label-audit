"""The arithmetic behind the table of the studies in docs/PAPER_PLAN_IOTDH.md. Reads dataset_sdn.csv (Mendeley 10.17632/jxpfjc64kr.1).

    .venv\\Scripts\\python.exe analyses\\iotdh-label-audit\\impact_checks.py
"""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SDN, V1_ROWS, V1_UNLABELED = HERE / "dataset_sdn.csv", 15817209, 15712864        # V1: notebook34c7b4ef1b, version 1


def main() -> dict:
    with open(SDN, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    whole = [r for r in rows if all((v or "").strip() for v in r.values())]
    n = Counter(r["label"] for r in rows)
    return {
        "dataset_sdn.csv sha256": hashlib.sha256(SDN.read_bytes()).hexdigest(),
        "rows": len(rows), "labels": dict(sorted(n.items())),
        "rows_with_an_empty_cell": len(rows) - len(whole),
        "empty_cells": {k: c for k in rows[0] if (c := sum(not (r[k] or "").strip() for r in rows))},
        "rows_without_an_empty_cell": len(whole), "their_labels": dict(sorted(Counter(r["label"] for r in whole).items())),
        "class_weights_rows/(3*count) for 0, 1 and no label":
            [round(V1_ROWS / (3 * c), 2) for c in (n["0"], n["1"], V1_UNLABELED)],
        "15% of the rows without an empty cell": round(0.15 * len(whole), 2),
        "sum of the confusion matrix in Arnob et al. 2025 (9459 + 6035 + 39 + 43)": 9459 + 6035 + 39 + 43,
    }


if __name__ == "__main__":
    out = HERE / "output_impact"
    out.mkdir(exist_ok=True)
    text = json.dumps(main(), indent=1)
    (out / "impact_checks.json").write_text(text, encoding="utf-8")
    print(text)

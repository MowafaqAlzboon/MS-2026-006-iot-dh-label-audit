"""Two free checks on the files already on this computer (nothing is sent anywhere, no raw row is written):

 a. the forms of `dt` in the 2,001,176-row sample of IoT-DH V3: why the Kaggle step read 67.5 % of the rows only;
 b. HDF_C of Flood et al. (EuroS&P 2024, Section 4.2, Eq. 3): the highest F1 that a random forest reaches with ONE
    feature, for the attack class against the rest. The paper does not say how the rows were split; here 80/20,
    stratified, seed 13, and a second split that keeps source addresses apart.

    python local_checks.py <ms_sample.parquet> <ms_external.parquet> <out.json>
"""
import json
import sys

import numpy as np
import polars as pl
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score
from sklearn.model_selection import GroupShuffleSplit, train_test_split

SEED, ROWS = 13, 200_000


def hdf(d: pl.DataFrame, label: str, drop: set) -> dict:
    d = d.sample(min(ROWS, len(d)), seed=SEED)
    y = d[label].cast(pl.Int8).to_numpy()
    src = d["src"].to_numpy()
    idx = np.arange(len(d))
    splits = {"stratified 80/20": train_test_split(idx, test_size=0.2, random_state=SEED, stratify=y),
              "source addresses apart": next(GroupShuffleSplit(1, test_size=0.2, random_state=SEED).split(idx, y, src))}
    out = {"rows": len(d), "attack_share": round(float(y.mean()), 4), "by_split": {}}
    for name, (tr, te) in splits.items():
        got = {}
        for c in d.columns:
            if c in drop or c == label:
                continue
            v = d[c]
            x = (v.cast(pl.Float64, strict=False) if v.dtype.is_numeric() else v.cast(pl.Categorical).to_physical().cast(
                pl.Float64)).fill_null(-1).to_numpy().reshape(-1, 1)          # text columns: ordinal codes
            rf = RandomForestClassifier(100, n_jobs=-1, random_state=SEED, min_samples_leaf=1).fit(x[tr], y[tr])
            got[c] = round(float(f1_score(y[te], rf.predict(x[te]))), 5)
        best = max(got, key=got.get)
        out["by_split"][name] = {"HDF": got[best], "feature": best, "f1_of_each_feature": dict(sorted(got.items(), key=lambda kv: -kv[1]))}
    return out


def main(v3: str, sdn: str, out: str) -> None:
    a, b = pl.read_parquet(v3), pl.read_parquet(sdn)
    form = a["dt"].str.replace_all(r"\d", "9")
    res = {"dt_forms": [{"form": f, "rows": int(n), "share": round(n / len(a), 4),
                         "attack_share": round(float(a.filter(form == f)["Label"].mean()), 4)}
                        for f, n in form.value_counts(sort=True).rows()], "sample_rows": len(a)}
    dated = a.filter(a["dt"].str.contains("/"))
    res["dated_rows_months_days"] = [[k, int(n)] for k, n in dated["dt"].str.slice(0, 5).value_counts(sort=True).head(12).rows()]
    for name, d in (("dated rows", dated), ("rows without a date", a.filter(~a["dt"].str.contains("/")))):
        wrong = int(((d["dur"] <= 0.018395).cast(pl.Int8) != d["Label"].cast(pl.Int8)).sum())
        res[f"rule dur <= 0.018395 on {name}"] = {"rows": len(d), "disagreements": wrong, "agreement": round(1 - wrong / len(d), 6)}
    res["HDF_V3_sample"] = hdf(a, "Label", {"dt", "src", "dst"})
    res["HDF_DDoS_SDN"] = hdf(b.rename({"Pairflow": "pairflow"}), "label", {"dt", "src", "dst"})
    res["note"] = "addresses and dt are left out: they name the capture, not the traffic"
    open(out, "w", encoding="utf-8").write(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])

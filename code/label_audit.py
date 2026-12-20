"""IoT-DH label-source audit (researcher 15/12/2026 20:43). CPU only; reads the whole CSV in chunks.

    python label_audit.py <IoT-DH csv> <out folder> [--chunk 2000000] [--sample 3000000] [--only-dt]

CHANGED AFTER THE RUN of 15/12/2026 (see CHANGELOG.md): two faults in the reading of `dt` and of the rows at the
threshold. The script that ran is kept as it was in output/label_audit.py; its results are not touched.

PRE-REGISTERED PREDICTION (written before any run; see PREDICTION.md and its SHA-256 in the output):
    the best single threshold on dur lies between 1.6 and 1.7 seconds, and its agreement with Label is >= 99.9 %.
Decision: if both hold, the «feature selection» framing stops and a «label-source audit» framing is proposed to the
researcher; if not, the result is shown as it is.

Steps (the researcher's numbering):
 1. the prediction file is hashed and copied into the output first;
 2. best threshold on dur (both directions), agreement, number of disagreements and their profile;
 3. the peak at 3.0-3.1 s: size, label shares, top source addresses, shape (a narrow spike = a timeout-like value);
 4. what rebuilds dur: every column proportional to dur (other units), every «rate» c of a «count» x with
    dur ≈ k·x/c (k fitted, within 1 % on most rows), then a regressor that predicts dur from the remaining columns;
    while dur can still be predicted (R² ≥ 0.9 on log dur) the rate columns are dropped and it is asked again;
 5. three separate models, each on a random split and on a split that keeps source addresses apart: all columns;
    without dur only; without dur and everything found in step 4 to rebuild it;
 6. dt: does time go back inside the file, how many days it covers, and whether a split by row order is a time split;
    «unknown» when dt cannot be read, or when it holds a time of day without a date. --only-dt does this step alone.
Column names are matched without regard to case; a missing column stops with its name.
"""
import argparse
import warnings
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=RuntimeWarning)
HERE = Path(__file__).resolve().parent
LO, HI, FINE = 0.0, 60.0, 0.001          # dur histogram range (s) and bin width; values above HI go to one bin
PEAK = (3.0, 3.1)
PRED = {"threshold_between": [1.6, 1.7], "agreement_at_least": 0.999}

ap = argparse.ArgumentParser()
ap.add_argument("csv", help="the CSV, or a folder searched for «IoT-DH Dataset.csv» (e.g. /kaggle/input)")
ap.add_argument("out")
ap.add_argument("--chunk", type=int, default=2_000_000)
ap.add_argument("--sample", type=int, default=3_000_000, help="rows kept (reservoir) for steps 4-5")
ap.add_argument("--seed", type=int, default=13)
ap.add_argument("--only-dt", action="store_true", help="step 6 alone: reads the dt column only, writes dt_audit.json")
ap.add_argument("--nrows", type=int, default=0, help="read only the first N rows (0 = the whole file)")
A = ap.parse_args()
if Path(A.csv).is_dir():                        # never a fixed path: the file is found by its name
    hits = sorted(Path(A.csv).rglob("IoT-DH Dataset.csv"))
    if not hits:
        sys.exit(f"«IoT-DH Dataset.csv» not found under {A.csv}")
    A.csv = str(hits[0])
OUT = Path(A.out)
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(A.seed)

DAY = 86400.0
MONTH_STARTS = np.cumsum([0, 31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30])          # no row says its year
UNKNOWN = "unknown"


class Clock:
    """Step 6, chunk by chunk: reads dt as a number, as a date and time, or as a time of day, and follows its order."""

    def __init__(self):
        self.kind, self.rows, self.unread, self.prev = None, 0, 0, None
        self.back, self.midnight, self.over, self.first = 0, 0, {1: 0, 60: 0, 3600: 0}, []
        self.lo, self.hi, self.largest, self.examples = np.inf, -np.inf, 0.0, []
        # rows that also hold a month and a day («09/03.23:10:16.334334»): followed on their own, as full dates
        self.dated, self.days, self.unread_forms, self.blocks, self.last_form = None, Counter(), Counter(), [], None

    @staticmethod
    def _day(text):
        """The day of the year (from 0) of the rows that hold a month and a day, NaN for the others."""
        md = text.str.extract(r"^\s*(\d{1,2})/(\d{1,2})\.\d")
        m, d = (pd.to_numeric(md[k], errors="coerce").to_numpy(float) for k in (0, 1))
        good = (m >= 1) & (m <= 12) & (d >= 1) & (d <= 31)
        return np.where(good, MONTH_STARTS[np.where(good, m, 1).astype(int) - 1] + d - 1, np.nan), md

    @staticmethod
    def _read(text, kind):
        if kind == "number":
            return pd.to_numeric(text, errors="coerce").to_numpy(float)
        if kind == "time of day":
            t = text.str.extract(r"^\s*(?:\d{1,2}/\d{1,2}\.)?(\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?)\s*$")[0]
            t = t.where(t.str.count(":") != 1, t + ":00")
            return pd.to_timedelta(t, errors="coerce").dt.total_seconds().to_numpy(float)
        t = pd.to_datetime(text, errors="coerce", format="mixed", utc=True)
        return np.where(t.isna(), np.nan, t.dt.as_unit("ns").astype("int64").to_numpy() / 1e9)

    def add(self, column):
        text = column.astype("string")
        if self.kind is None and text.notna().any():       # decided on the first rows that hold something
            self.examples = [str(x) for x in text.dropna().head(3)]
            for kind in ("number", "time of day", "date and time"):
                if np.isfinite(self._read(text, kind)).mean() >= 0.5:
                    self.kind = kind
                    break
        n, start = len(text), self.rows
        self.rows += n
        if self.kind is None:
            self.unread += n
            return
        t = self._read(text, self.kind)
        ok = np.isfinite(t)
        self.unread += int((~ok).sum())
        if (~ok).any():                                    # what could not be read, by its form (digits as 9)
            self.unread_forms.update(text[~ok].fillna("(empty)").str.replace(r"\d", "9", regex=True).value_counts().to_dict())
        if self.kind == "time of day":
            self._dates(text, t, start)
        self._follow(np.nonzero(ok)[0] + start, t[ok])

    def _dates(self, text, t, start):
        day, md = self._day(text)
        has = np.isfinite(day)
        edge = np.nonzero(np.concatenate([[self.last_form is None or has[0] != self.last_form], has[1:] != has[:-1]]))[0]
        self.blocks += [{"from_row": int(i + start), "dated": bool(has[i])} for i in edge]
        self.last_form = has[-1]
        both = has & np.isfinite(t)
        if both.any():
            self.days.update((md[0][both].str.zfill(2) + "/" + md[1][both].str.zfill(2)).value_counts().to_dict())
            if self.dated is None:
                self.dated = Clock()
                self.dated.kind = "month, day and time"
            self.dated.rows += int(both.sum())
            self.dated._follow(np.nonzero(both)[0] + start, day[both] * DAY + t[both])

    def _follow(self, where, t):
        if not len(t):
            return
        prev = np.concatenate([[self.prev if self.prev is not None else t[0]], t[:-1]])
        step = prev - t                                    # above 0: this row is earlier than the one before it
        late = step > 0
        if self.kind == "time of day":                     # 23:59 then 00:01 is the next day, not a step back
            night = late & (step > DAY / 2)
            self.midnight += int(night.sum())
            late &= ~night
        self.back += int(late.sum())
        for s in self.over:
            self.over[s] += int((late & (step > s)).sum())
        if late.any():
            self.largest = max(self.largest, float(step[late].max()))
            for i in np.nonzero(late)[0][:20 - len(self.first)]:
                self.first.append({"row": int(where[i]), "from": float(prev[i]), "to": float(t[i])})
        self.prev, self.lo, self.hi = t[-1], min(self.lo, float(t.min())), max(self.hi, float(t.max()))

    def report(self):
        read = self.rows - self.unread
        out = {"read_as": self.kind or UNKNOWN, "examples": self.examples, "rows": self.rows, "rows_not_read": self.unread}
        if not read:
            return dict(out, min=None, max=None, goes_back_inside_the_file=UNKNOWN, days_covered=UNKNOWN,
                        row_order_is_time_order=UNKNOWN, why="dt could not be read in any row")
        if self.unread_forms:
            out["forms_not_read"] = dict(self.unread_forms.most_common(10))
        if self.dated is not None:
            d = self.dated
            out["rows_with_month_and_day"] = {
                "rows": d.rows, "share": d.rows / self.rows, "goes_back": d.back, "first_back_steps": d.first[:5],
                "back_steps_longer_than": {f"{s} s": n for s, n in d.over.items()}, "largest_back_step_seconds": d.largest,
                "days": len(self.days), "rows_by_day": dict(sorted(self.days.items())),
                "in_time_order": d.back == 0, "year": "in no row"}
            out["blocks_of_one_form"] = {"count": len(self.blocks), "first": self.blocks[:20]}
        order, why = True, "time never goes back, and every row was read"
        if self.back:
            order, why = False, f"time goes back {self.back} time(s)"
        elif self.unread:
            order, why = UNKNOWN, f"dt could not be read in {self.unread} row(s)"
        elif self.kind == "time of day":
            order, why = UNKNOWN, ("dt holds a time of day without a date" if self.dated is None else
                                   "some rows hold a month and a day and the others do not") + ": the days cannot be told apart"
        return dict(out, min=self.lo, max=self.hi, goes_back_inside_the_file=self.back, first_back_steps=self.first,
                    back_steps_longer_than={f"{s} s": n for s, n in self.over.items()}, largest_back_step_seconds=self.largest,
                    passes_midnight=self.midnight if self.kind == "time of day" else None,
                    days_covered=UNKNOWN if self.kind == "time of day" else (self.hi - self.lo) / DAY,
                    row_order_is_time_order=order, why=why)


clock = Clock()
if A.only_dt:
    name = next((c for c in pd.read_csv(A.csv, nrows=0).columns if c.lower() == "dt"), None)
    if name is None:
        sys.exit("missing column: dt")
    for ch in pd.read_csv(A.csv, chunksize=A.chunk, usecols=[name], dtype="string", nrows=A.nrows or None):
        clock.add(ch[name])
    res = {"csv": A.csv, "nrows_limit": A.nrows or "whole file", "step": "6 (dt) alone",
           "dt": clock.report()}
    (OUT / "dt_audit.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))
    sys.exit(0)

# ---- 1. the prediction, hashed before anything is read
pred_text = (HERE / "PREDICTION.md").read_text(encoding="utf-8")
(OUT / "PREDICTION.md").write_text(pred_text, encoding="utf-8")
report = {"csv": A.csv, "nrows_limit": A.nrows or "whole file", "prediction": PRED, "prediction_sha256": hashlib.sha256(pred_text.encode()).hexdigest()}

head = pd.read_csv(A.csv, nrows=5)
cols = {c.lower(): c for c in head.columns}
need = ["dur", "dur_nsec", "pktcount", "bytecount", "pktrate", "tx_kbps", "rx_kbps", "tot_kbps", "dt", "src", "label"]
missing = [c for c in need if c not in cols]
if missing:
    sys.exit(f"missing columns: {missing}; columns are {list(head.columns)}")
C = {k: cols[k] for k in need}

nb = int((HI - LO) / FINE) + 2


def bins(d, start=LO):
    """The 1 ms bin of each value: bin k holds start + k ms <= d < start + (k + 1) ms (0.041 / 0.001 is 40.99… in a
    computer: the small term keeps a value written as 0.041 in its own bin)."""
    return np.floor((d - start) / FINE + 1e-6)


hist = {}                                  # label -> counts per fine bin (last bin = above HI)
labels = Counter()
peak_lab, peak_src, peak_fine = Counter(), Counter(), np.zeros(int(0.3 / FINE) + 1, np.int64)
src_lab = defaultdict(Counter)
rows_total = 0
dur_is_int = True
keep, seen = pd.DataFrame(), 0
usecols = list(head.columns)

for ch in pd.read_csv(A.csv, chunksize=A.chunk, usecols=usecols, low_memory=False, nrows=A.nrows or None):
    rows_total += len(ch)
    y = ch[C["label"]].astype(str)
    d = pd.to_numeric(ch[C["dur"]], errors="coerce").to_numpy(float)
    dur_is_int &= bool(np.nanmax(np.abs(d - np.round(d))) < 1e-9) if len(d) else True
    for lab, g in ch.groupby(y):
        labels[lab] += len(g)
        dv = pd.to_numeric(g[C["dur"]], errors="coerce").to_numpy(float)
        dv = dv[~np.isnan(dv)]
        idx = np.clip(bins(dv), 0, nb - 1).astype(np.int64)
        idx[dv > HI] = nb - 1
        hist.setdefault(lab, np.zeros(nb, np.int64))
        np.add.at(hist[lab], idx, 1)
    m = (d >= PEAK[0] - 0.1) & (d < PEAK[1] + 0.1)
    if m.any():
        pk = ch.loc[m]
        inpk = (pd.to_numeric(pk[C["dur"]], errors="coerce") >= PEAK[0]) & (pd.to_numeric(pk[C["dur"]],
                                                                                          errors="coerce") < PEAK[1])
        peak_lab.update(pk.loc[inpk, C["label"]].astype(str))
        peak_src.update(pk.loc[inpk, C["src"]].astype(str))
        fi = bins(pd.to_numeric(pk[C["dur"]], errors="coerce").to_numpy(float), PEAK[0] - 0.1).astype(int)
        np.add.at(peak_fine, np.clip(fi, 0, len(peak_fine) - 1), 1)
    for (s_, lab), n in ch.groupby([ch[C["src"]].astype(str), y]).size().items():
        src_lab[s_][lab] += int(n)
    clock.add(ch[C["dt"]])
    # bottom-k sample (an exact uniform sample of the whole file) for steps 4-5
    ch = ch.assign(_u=rng.random(len(ch)))
    keep = pd.concat([keep, ch]).nsmallest(A.sample, "_u") if len(keep) else ch.nsmallest(A.sample, "_u")
    seen += len(ch)

report["rows"], report["labels"] = rows_total, dict(labels)
report["dur_whole_seconds_only"] = dur_is_int

# ---- 2. the best threshold on dur, both directions
labs = sorted(hist)
edges = LO + FINE * np.arange(nb)
best = None
for pos in labs:                                   # «pos» when dur >= t (and the other direction, dur < t): bin k is >= t
    pos_c = np.cumsum(hist[pos][::-1])[::-1]      # rows of pos with bin >= k
    neg_tot = sum(hist[l] for l in labs if l != pos)
    neg_c = np.cumsum(neg_tot[::-1])[::-1]
    total = rows_total
    for direction in (">=", "<"):
        if direction == ">=":
            agree = pos_c + (neg_tot.sum() - neg_c)
        else:
            agree = (hist[pos].sum() - pos_c) + neg_c
        k = int(np.argmax(agree))
        cand = {"positive_label": pos, "rule": f"Label = {pos} when dur {direction} t", "t_seconds": float(edges[k]), "bin": k,
                "agreement": float(agree[k] / total), "disagreements": int(total - agree[k])}
        if best is None or cand["agreement"] > best["agreement"]:
            best = cand
report["best_threshold"] = best
pm = PRED["threshold_between"][0] <= best["t_seconds"] <= PRED["threshold_between"][1] and \
    best["agreement"] >= PRED["agreement_at_least"]
report["prediction_met"] = bool(pm)

# disagreements: a second pass would profile them; here from the histogram: where they lie in dur
dis = []
for lab in labs:
    at_or_above = np.arange(nb) >= best["bin"]          # the same side of the threshold as in the count above
    said = at_or_above if (lab == best["positive_label"]) == (">=" in best["rule"]) else ~at_or_above
    on_wrong, rng_e = hist[lab][~said], edges[~said]     # the rule gives these rows of `lab` another label
    nz = np.nonzero(on_wrong)[0]
    if len(nz):
        q = np.repeat(rng_e[nz], np.minimum(on_wrong[nz], 10000))
        dis.append({"label": lab, "rows": int(on_wrong.sum()), "dur_p05_p50_p95": [float(np.percentile(q, p))
                                                                                   for p in (5, 50, 95)]})
report["disagreements_by_label"] = dis
report["rows_without_dur"] = int(rows_total - sum(int(h.sum()) for h in hist.values()))   # they agree with no rule

# ---- 3. the peak
tot_pk = sum(peak_lab.values())
report["peak_3.0_3.1"] = {"rows": tot_pk, "label_shares": {k: v / max(1, tot_pk) for k, v in peak_lab.items()},
                          "top_sources": peak_src.most_common(20),
                          "fine_histogram_2.9_3.2_by_1ms": {f"{PEAK[0] - 0.1 + i * FINE:.3f}": int(v)
                                                            for i, v in enumerate(peak_fine) if v},
                          "share_in_densest_10ms": float(np.max(np.convolve(peak_fine, np.ones(10, int), "valid"))
                                                         / max(1, peak_fine.sum()))}

# ---- 4. what reconstructs dur (fixed before the first run, researcher 15/12 20:57): explicit algebra, then a model
S = keep.drop(columns="_u").reset_index(drop=True)
NUM = {c: pd.to_numeric(S[c], errors="coerce").to_numpy(float) for c in usecols
       if c not in (C["label"], C["src"], C["dt"]) and pd.to_numeric(S[c], errors="coerce").notna().mean() > 0.9}
dur_cols = {C["dur"], C["dur_nsec"]}
dsec = NUM[C["dur"]] + (NUM[C["dur_nsec"]] / 1e9 if dur_is_int else 0)
pos = dsec > 0
report["duration_used"] = "dur + dur_nsec/1e9" if dur_is_int else "dur"


def near(a, b, tol=0.01):
    ok = np.isfinite(a) & np.isfinite(b) & (np.abs(b) > 0)
    return float(np.mean(np.abs(a[ok] - b[ok]) / np.abs(b[ok]) < tol)) if ok.any() else 0.0


algebra = []
others = [c for c in NUM if c not in dur_cols]
for c in others:                                       # c ∝ dur (the same duration in other units)
    v = NUM[c]
    ok = pos & np.isfinite(v) & (v != 0)
    if ok.sum() > 100:
        k = np.median(v[ok] / dsec[ok])
        algebra.append({"relation": f"{c} ≈ {k:.6g} × dur", "share_within_1pct": near(k * dsec, v), "columns": [c]})
for x in others:                                       # rate c of a count x: dur ≈ k · x / c
    for c in others:
        if c == x:
            continue
        xv, cv = NUM[x], NUM[c]
        ok = pos & np.isfinite(xv) & np.isfinite(cv) & (cv != 0) & (xv != 0)
        if ok.sum() < 100:
            continue
        k = np.median(dsec[ok] * cv[ok] / xv[ok])
        if not np.isfinite(k) or k <= 0:
            continue
        share = near(k * xv / np.where(cv == 0, np.nan, cv), dsec)
        if share >= 0.5:
            algebra.append({"relation": f"dur ≈ {k:.6g} × {x} / {c}", "share_within_1pct": share, "columns": [c]})
algebra.sort(key=lambda r: -r["share_within_1pct"])
report["algebra_reconstructing_dur"] = algebra[:30]
recon = sorted({c for r in algebra if r["share_within_1pct"] >= 0.9 for c in r["columns"]})


def dur_model(cols):
    """How well the remaining numeric columns predict dur (a regressor on log1p(dur), held-out rows)."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.model_selection import train_test_split as tts
    if not cols:
        return {"columns": [], "r2": None}
    Xd = np.column_stack([NUM[c] for c in cols])
    yd = np.log1p(np.clip(dsec, 0, None))
    tr, te = tts(np.arange(len(yd)), test_size=0.2, random_state=A.seed)
    reg = HistGradientBoostingRegressor(random_state=A.seed, max_iter=300).fit(Xd[tr], yd[tr])
    p = reg.predict(Xd[te])
    r2 = 1 - np.sum((p - yd[te]) ** 2) / np.sum((yd[te] - yd[te].mean()) ** 2)
    t = best["t_seconds"]
    side_ok = float(np.mean((np.expm1(p) >= t) == (dsec[te] >= t)))
    return {"columns": cols, "r2_log_dur": float(r2), "share_within_10pct": near(np.expm1(p), dsec[te], 0.10),
            "same_side_of_the_best_threshold": side_ok}


rounds = []
drop = set(dur_cols) | set(recon)
for i in range(4):                                     # drop, then ask again whether dur can still be rebuilt
    rest = [c for c in NUM if c not in drop]
    m = dur_model(rest)
    m["dropped_before"] = sorted(drop)
    rounds.append(m)
    if m.get("r2_log_dur") is None or m["r2_log_dur"] < 0.9:
        break
    rates = [c for c in rest if any(c in r["columns"] for r in algebra if r["share_within_1pct"] >= 0.5)]
    if not rates:                                      # rebuilt without an algebraic culprit: report it as it is
        break
    drop |= set(rates)
report["dur_reconstruction"] = rounds
report["dropped_as_rebuilding_dur"] = sorted(drop)

# ---- 5. three separate results: all columns / without dur only / without dur and all that rebuilds it
from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: E402
from sklearn.metrics import f1_score  # noqa: E402
from sklearn.model_selection import GroupShuffleSplit, train_test_split  # noqa: E402

yv = S[C["label"]].astype(str).to_numpy()
groups = S[C["src"]].astype(str).to_numpy()
splits = {"random split": train_test_split(np.arange(len(S)), test_size=0.2, random_state=A.seed, stratify=yv),
          "source addresses apart": next(GroupShuffleSplit(1, test_size=0.2, random_state=A.seed)
                                         .split(np.zeros(len(S)), yv, groups))}
sets = {"all columns": [c for c in NUM],
        "without dur only": [c for c in NUM if c != C["dur"]],
        "without dur and all that rebuilds it": [c for c in NUM if c not in drop]}
m5 = {}
for name, feats in sets.items():
    Xm = np.column_stack([NUM[c] for c in feats])
    m5[name] = {"features": feats}
    for sname, (tr, te) in splits.items():
        clf = HistGradientBoostingClassifier(random_state=A.seed).fit(Xm[tr], yv[tr])
        m5[name][sname] = {"macro_f1": float(f1_score(yv[te], clf.predict(Xm[te]), average="macro")),
                           "test_rows": int(len(te)), "sources_in_both": int(len(set(groups[tr]) & set(groups[te])))}
report["models"] = m5

# ---- 6. dt
report["dt"] = clock.report()
report["sources_with_both_labels"] = sum(1 for c in src_lab.values() if len(c) > 1)
report["decision"] = ("prediction met: stop the «feature selection» framing and propose «label-source audit»"
                      if pm else "prediction not met: show the result as it is")
(OUT / "label_audit.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
print(json.dumps({k: report[k] for k in ("rows", "best_threshold", "prediction_met", "decision")}, indent=1))

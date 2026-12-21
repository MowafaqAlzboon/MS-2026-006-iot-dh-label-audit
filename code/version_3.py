# A) Are the CSV files of IoT-DH V1 and V2 the same file?
!curl -sSL -o /tmp/v1.zip https://data.mendeley.com/public-api/zip/8dns3xbckv/download/1
!curl -sSL -o /tmp/v2.zip https://data.mendeley.com/public-api/zip/8dns3xbckv/download/2
!unzip -l /tmp/v2.zip; unzip -p /tmp/v1.zip '*Dataset.csv' | sha256sum; unzip -p /tmp/v2.zip '*Dataset.csv' | sha256sum
!rm /tmp/v1.zip /tmp/v2.zip
# B) IoT-DH V3: the dataset authors' own baseline models next to a one-threshold rule, over several splits
import pandas as pd, numpy as np, polars as pl, glob, xgboost as xgb, lightgbm as lgb
from sklearn.ensemble import RandomForestClassifier
from sklearn.tree import DecisionTreeClassifier
from sklearn.model_selection import train_test_split, GroupShuffleSplit
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
V3 = glob.glob('/kaggle/input/**/IoT-DH Dataset.csv', recursive=True)[0]
cnt = ['pktcount', 'bytecount', 'dport', 'sport', 'tx_bytes', 'rx_bytes', 'port_no']
tim = ['dur', 'tx_kbps', 'rx_kbps', 'tot_kbps', 'pktrate']
typ = {c: pl.Float64 for c in cnt + tim}
lf = pl.scan_csv(V3, schema_overrides=typ).with_row_index('row_id')
lf = lf.filter((pl.col('row_id').hash(seed=42) % 100) < 2)
d = lf.select(['dt', 'src', 'Protocol', 'Label'] + cnt + tim).collect(engine='streaming').to_pandas()
X = d[cnt + tim].copy(); y = d.Label.astype(int); p = d.Protocol.str.lower()
X['udp'] = (p == 'udp').astype(int); X['tcp'] = (p == 'tcp').astype(int)
X['bytes_per_pkt'] = X.bytecount / X.pktcount.clip(lower=1)
X['rx_tx_ratio'] = X.rx_bytes / (X.tx_bytes + 1)
X = X.fillna(0); notime = [c for c in X.columns if c not in tim]
print('sample', len(X), '| attack share', round(y.mean(), 4), '| sources', d.src.nunique())
kw = dict(n_jobs=-1, random_state=42)
M = {'one threshold on dur': lambda: DecisionTreeClassifier(max_depth=1, random_state=42)}
M['Random Forest'] = lambda: RandomForestClassifier(100, max_depth=20, min_samples_leaf=2, **kw)
xp = dict(n_estimators=300, max_depth=8, learning_rate=0.1, subsample=0.8, colsample_bytree=0.8)
M['XGBoost'] = lambda: xgb.XGBClassifier(**xp, tree_method='hist', eval_metric='logloss', **kw)
lp = dict(n_estimators=300, num_leaves=63, learning_rate=0.1, subsample=0.8, subsample_freq=1)
M['LightGBM'] = lambda: lgb.LGBMClassifier(**lp, colsample_bytree=0.8, verbose=-1, **kw)
idx = np.arange(len(X))
SP = [('random', *train_test_split(idx, test_size=0.2, stratify=y, random_state=42))]
gss = GroupShuffleSplit(n_splits=5, test_size=0.2, random_state=42)
SP += [('unseen sources', a, b) for a, b in gss.split(X, y, d.src)]
cut = d.dt.sort_values().iloc[int(0.8 * len(d))]
SP += [('later hours', idx[d.dt < cut], idx[d.dt >= cut])]
print('time split: test from', cut, '| attack share per test set', [round(y.iloc[b].mean(), 3) for _, a, b in SP])
met = lambda t, q: (accuracy_score(t, q > .5), f1_score(t, q > .5), roc_auc_score(t, q))
one = lambda m, f, a, b: met(y.iloc[b], M[m]().fit(X[f].iloc[a], y.iloc[a]).predict_proba(X[f].iloc[b])[:, 1])
FS = {'all 16': list(X.columns), 'no duration or rates': notime, 'dur only': ['dur']}
J = [('one threshold on dur', 'dur only')] + [(m, 'all 16') for m in list(M)[1:]]
J += [(m, 'no duration or rates') for m in list(M)[1:]]
R = [(s, m, f, *one(m, FS[f], a, b)) for s, a, b in SP for m, f in J]
T = pd.DataFrame(R, columns=['split', 'model', 'features', 'acc', 'f1', 'auc'])
T.to_csv('/kaggle/working/v3_author_baselines.csv', index=False)
G = T.groupby(['split', 'features', 'model'], sort=False)[['acc', 'f1', 'auc']].agg(['mean', 'min', 'max'])
print(G.round(5).to_string())

# 0) DDoS SDN dataset (DOI 10.17632/jxpfjc64kr.1); its rows equal the labelled rows of IoT-DH V1, row for row
!curl -sSL -o /tmp/sdn.zip https://data.mendeley.com/public-api/zip/jxpfjc64kr/download/1; unzip -o -q /tmp/sdn.zip -d /tmp/sdn
# 1) IoT-DH V1 labelled rows: how far do trivial models get, and under which split?
import pandas as pd, numpy as np, glob, hashlib
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.dummy import DummyClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import StratifiedShuffleSplit, StratifiedGroupKFold
from sklearn.metrics import accuracy_score, f1_score, balanced_accuracy_score
SDN = glob.glob('/tmp/sdn/**/dataset_sdn.csv', recursive=True)[0]
assert hashlib.sha256(open(SDN, 'rb').read()).hexdigest() == 'e0d9fa511e57b849bf15fbd1d0ac91a83bbd4ad55706eadffe077de6246e4dd3'
d = pd.read_csv(SDN).rename(columns=str.lower); d['proto'] = d.protocol.astype('category').cat.codes; d = d.fillna(0)
DECL = ['dt', 'dur', 'dur_nsec', 'tot_dur', 'pktrate', 'proto', 'port_no', 'tx_kbps', 'rx_kbps', 'tot_kbps']
ALL = [c for c in d.columns if c not in ('label', 'src', 'dst', 'protocol')]
FS = {'10 declared': DECL, '9 declared, no dt': DECL[1:], '20 numeric': ALL}
M = {'majority class': lambda: DummyClassifier(strategy='most_frequent'), 'one threshold (depth 1)': lambda: DecisionTreeClassifier(max_depth=1, random_state=0), 'tree depth 5': lambda: DecisionTreeClassifier(max_depth=5, random_state=0), 'full decision tree': lambda: DecisionTreeClassifier(random_state=0), 'logistic regression': lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)), 'random forest': lambda: RandomForestClassifier(100, n_jobs=-1, random_state=0)}
rnd = lambda x: list(StratifiedShuffleSplit(5, test_size=0.3, random_state=0).split(x, x.label))
grp = lambda x, g: list(StratifiedGroupKFold(5, shuffle=True, random_state=0).split(x, x.label, g))
u = d.drop_duplicates(subset=[c for c in d.columns if c != 'label']).reset_index(drop=True)
SP = {'random, duplicates kept': (d, rnd(d)), 'random, duplicates removed': (u, rnd(u)), 'unseen source IP': (u, grp(u, u.src)), 'unseen src-dst pair': (u, grp(u, u.src + '>' + u.dst))}
print('rows', len(d), '| after removing duplicates', len(u), '| sources', d.src.nunique(), '| sources with a single label', int((d.groupby('src').label.nunique() == 1).sum()))
met = lambda y, p: (accuracy_score(y, p), balanced_accuracy_score(y, p), f1_score(y, p, zero_division=0))
run = lambda x, s, f, m: np.array([met(x.label.iloc[b], M[m]().fit(x[f].iloc[a], x.label.iloc[a]).predict(x[f].iloc[b])) for a, b in s])
R = [(sp, fn, m, run(x, s, f, m)) for sp, (x, s) in SP.items() for fn, f in FS.items() for m in M]
T = pd.DataFrame([(sp, fn, m, *r.mean(0).round(4), r[:, 0].std().round(4)) for sp, fn, m, r in R], columns=['split', 'features', 'model', 'acc', 'bal_acc', 'f1_attack', 'acc_sd'])
T.to_csv('/kaggle/working/v1_baselines.csv', index=False)
print(T.pivot_table(index=['features', 'model'], columns='split', values='acc', sort=False).to_string()); print()
print(T.pivot_table(index=['features', 'model'], columns='split', values='f1_attack', sort=False).to_string())
# 2) IoT-DH V3: the single rule 'attack if dur <= 0.018 s' against the published label, and overlap with DDoS SDN
V3 = glob.glob('/kaggle/input/**/IoT-DH Dataset.csv', recursive=True)[0]
K = ['src', 'dst', 'pktcount', 'bytecount']
kk = lambda x: pd.util.hash_pandas_object(x[K].astype({'src': str, 'dst': str, 'pktcount': float, 'bytecount': float}), index=False)
sk = set(kk(d)); ips = set(d.src) | set(d.dst); edges = [-1, 0, .001, .005, .01, .016, .017, .0175, .018, .0185, .019, .02, .05, .1, .5, 1, 1e9]
low = lambda c: c.rename(columns=str.lower).assign(rule=lambda z: (z.dur <= 0.018).astype(int))
g = lambda c: (pd.crosstab(c.label, c.rule).stack(), pd.crosstab(pd.cut(c.dur, edges).astype(str), c.label).stack(), c[c.label != c.rule].groupby(['protocol', 'label']).size(), int(kk(c).isin(sk).sum()), int((c.src.isin(ips) | c.dst.isin(ips)).sum()), c.groupby('src').label.agg(['size', 'sum']), c.sample(20000, random_state=0) if len(c) > 20000 else c)
P = [g(low(c)) for c in pd.read_csv(V3, usecols=lambda c: c.lower() in K + ['dur', 'protocol', 'label', 'tx_bytes', 'rx_bytes', 'pktrate', 'tx_kbps', 'rx_kbps', 'tot_kbps'], chunksize=2 * 10**6)]
add = lambda i: pd.concat([p[i] for p in P]).groupby(level=[0, 1]).sum()
C = add(0).unstack(fill_value=0); n = int(C.values.sum())
print('V3 rows', n, '| rows of the table: published label, columns: rule'); print(C.to_string())
print('agreement', round((C.loc[0, 0] + C.loc[1, 1]) / n, 6), '| F1 attack of the rule', round(2 * C.loc[1, 1] / (C.loc[1].sum() + C[1].sum()), 6))
B = add(1).unstack(fill_value=0); B = B.loc[sorted(B.index, key=lambda s: float(s.split(',')[0][1:]))]; B['attack_share'] = (B[1] / B.sum(axis=1)).round(5)
print('label by duration band'); print(B.to_string()); print('disagreements by protocol and label'); print(add(2).to_string())
print('V3 rows matching an SDN row:', sum(p[3] for p in P), '| with any SDN IP:', sum(p[4] for p in P))
S = pd.concat([p[5] for p in P]).groupby(level=0).sum()
print('sources', len(S), '| single-label', int(((S['sum'] == 0) | (S['sum'] == S['size'])).sum()))
q = pd.concat([p[6] for p in P]).fillna(0).reset_index(drop=True)
h = lambda s: int(hashlib.md5(str(s).encode()).hexdigest(), 16) % 10 < 3
te = q.src.map(h).to_numpy()
F = [c for c in q.columns if c not in ('src', 'dst', 'protocol', 'label', 'rule')]
print('sample', len(q), '| test rows from unseen sources', te.sum(), '| attack share', q.label[te].mean())
Tree = DecisionTreeClassifier
fit = lambda k, f: Tree(max_depth=k, random_state=0).fit(q.loc[~te, f], q.label[~te])
sc = lambda k, f: round(accuracy_score(q.label[te], fit(k, f).predict(q.loc[te, f])), 5)
E1 = {'all numeric': F, 'without dur': [c for c in F if c != 'dur']}
E1['bytes and packets only'] = ['pktcount', 'bytecount', 'tx_bytes', 'rx_bytes']
[print(a, '| depth', k, '| acc', sc(k, E1[a])) for a in E1 for k in (1, 3, None)];
stump = Tree(max_depth=1, random_state=0).fit(d[ALL], d.label)
print('V1 best single threshold:', ALL[stump.tree_.feature[0]], stump.tree_.threshold[0])
B.to_csv('/kaggle/working/v3_label_by_duration.csv')
C.to_csv('/kaggle/working/v3_rule_confusion.csv')

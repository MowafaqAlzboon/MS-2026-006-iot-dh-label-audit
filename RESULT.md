# IoT-DH label-source audit: result of the run of 2026-12-15, as it is

| | registered prediction | what was found (whole file, 47,887,045 rows) |
|---|---|---|
| best single threshold on `dur` | between 1.6 and 1.7 s | **0.018 s** |
| its agreement with `Label` | at least 99.9 % | 99.943 % (27,251 rows disagree) |
| **prediction** | both parts | **not met** (the threshold is elsewhere) |

- The rule found: label 0 (normal) when `dur` is 0.018 s or more, label 1 (attack) when it is shorter.
- 18,160,542 rows lie between 3.0 and 3.1 s, all of label 0.
- pktcount / pktrate gives `dur` back within 1 % in every sampled row (3,000,000 rows). Without `dur` and the columns that rebuild it, macro F1 falls from 0.9989
  to 0.9146 (random split) and from 0.9991 to 0.9137 (source addresses apart).
- 10,055 source addresses have rows of both labels.

What cannot be said from this run:
- how the labels were made. One threshold agrees with them almost everywhere; that is no proof that a threshold made them;
- anything about the order of the rows in time (`dt` was not read), nor the split of the disagreements by label. See
  CHANGELOG.md.

The numbers are copied from output/out_full/label_audit.json, which was not changed.

## Added on 2026-12-16

| What | Value | Where it comes from |
|---|---|---|
| exact threshold on `dur` (dur <= t is the attack label) | 0.018395 s | notebook900bbf7b68, version 2 |
| disagreements | 4,320 = 1,764 (dur > 0) + 2,556 (dur = 0, label 0) | computed from version 2 |
| agreement | 1 - 4320 / 47887045 = 0.99990979 | computed; version 2 prints 0.9999097877098075 |
| order of the rows, first reading (32,312,773 rows read) | not the order of time (35,109 steps back) | output_dt/, notebook iotdh-label-audit-dt, version 1; **replaced by the table below** |
| HDF of Flood et al. 2024, V3 sample of 200,000 rows | 0.99997 (`dur`); 0.99987 with source addresses apart | output_local/ |

## The column `dt`, whole file (2026-12-16)

Every number is from output_dt2/dt/dt_audit.json (notebook iotdh-label-audit-dt2, version 1), unless «computed» is written.

| What | Value |
|---|---|
| rows | 47,887,045 |
| rows not read | 0 |
| rows with a month and a day | 15,574,272 (32.52 %) |
| rows with a time of day only | 32,312,773 (computed: 47,887,045 - 15,574,272) |
| rows with a year | none |
| is the order of the rows the order of time? | **no** (`row_order_is_time_order: false`) |
| steps back, whole file, by the time of day | 39,698; 1,180 longer than 1 s; 959 longer than one hour |
| steps back inside the dated rows, by their full date | 4,672; 299 longer than 1 s; 296 longer than one hour; the longest is 1,851,023.6 s (computed: 21.4 days) |
| days in the dated rows | 26, from 28 August to 24 September; no row of 30 August or 8 September |
| the two largest days | 17 September: 4,770,617; 18 September: 6,653,395 (computed: together 73.35 % of the dated rows) |
| blocks of one form | 5. Dated rows lie in two of them, rows 32,042,126 to 47,617,190, with 793 undated rows between them |

- **Why the time jumps back: unknown.** Nothing in the file or in the dataset record that was read explains it.
- The two counts of steps back must not be added: the first follows the time of day of all rows, the second the full date of the
  dated rows. In the first, a step back of more than 12 hours is counted as passing midnight (537 times), so it can hide a jump.
- A split by the order of the rows is not a split by time. A split by time is possible only inside the dated rows, after they are
  sorted by `dt`. It was not done, and the share of each label by day was not measured on the whole file.

## The DDoS SDN file is the original (2026-12-16)

`dataset_sdn.csv` of Mendeley Data 10.17632/jxpfjc64kr.1 (12,564,655 bytes, 104,345 rows) and the file compared with the labeled rows of V1 in
notebook34c7b4ef1b, version 1, have one SHA-256: e0d9fa511e57b849bf15fbd1d0ac91a83bbd4ad55706eadffe077de6246e4dd3. It was read in three places: the
value Mendeley publishes, the file downloaded from it, and the log of the notebook. The files are the same byte for byte, so no comparison
of rows was needed.

The researcher also computed this SHA-256 himself on the downloaded file (2026-12-16). All 64 characters are the same in the four sources: his own
value, a separate computation on the same file, the value Mendeley publishes for version 1, and line 24 of the log of notebook34c7b4ef1b,
version 1.

Mendeley also publishes the SHA-256 of `IoT-DH Dataset.csv` for versions 1 and 2 of 10.17632/8dns3xbckv. Both are
79348809f5a636831087cdcb712bbf944e7fd3019a802fb13b30cb854a78d224, the value printed by notebook900bbf7b68, version 3. The fingerprint of
the CSV of version 3 used on Kaggle has not been computed.

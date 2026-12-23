# What Do IoT-DH Labels Measure? A Provenance Audit of a Honeypot DDoS Dataset

Code and aggregated results of the study **What Do IoT-DH Labels Measure? A Provenance Audit of a Honeypot DDoS Dataset** (MS-2026-006).

Author: Maen Alrashdan (ORCID: https://orcid.org/0000-0003-0451-7886), Department of Cybersecurity, Faculty of Information Technology, Jadara University, Jordan (dr.maen@jadara.edu.jo).

## Contents
- `code/` — the analysis code.
- `results/tables/` — the frozen result tables reported in the paper and its supplementary material (aggregated numbers only; no individual-level records).
- `SHA256SUMS.json` — SHA-256 fingerprint of every file in this repository.
- `RESULT.md` — the run record.

## Data
IoT-DH Versions 1 and 2 (Mendeley Data, https://doi.org/10.17632/8dns3xbckv.1 and .2), Version 3 (the owners' Kaggle copy, SHA-256 52b6c7e95d2fb61bb28d6b1dca6b50a28e62ce0e1459e5b04657c534daf35ae2) and the DDoS SDN dataset (Mendeley Data, https://doi.org/10.17632/jxpfjc64kr.1). The source data are public and are not redistributed here.

## What each script does
- `label_audit.py` — searches for the single threshold on `dur` that best reproduces the Version 3 label over all 47,887,045 rows, and fits HistGradientBoosting models (seed 13) with and without the duration and rate columns.
- `version_1.py` — the baseline models on the labeled rows of Versions 1 and 2 under four splits, and the Version 3 label by duration band.
- `version_3.py` — the comparison of a depth-1 tree on duration alone against Random Forest, XGBoost and LightGBM on the 2 percent sample of Version 3, under a random split and under five source-disjoint splits.
- `amplification.py` — tests whether the Version 3 label marks amplified responses.
- `impact_checks.py` — the counts reported for the two published studies.
- `local_checks.py` — the further checks run outside Kaggle, including the separate duration column `dur_nsec`.
- `v3_fingerprint.py` — compares the file and archive hashes of Version 3 against the published record.

The audit ran as Kaggle notebooks on the full files. The result tables in `results/tables/` are the ones reported in the article and its supplementary material.

## Supplementary tables of the paper

`results/supplementary/` holds the ten tables the paper cites as Supplementary Tables S1 to S10,
under the numbers the text uses, together with `PROVENANCE.json`, which names the run file each
one was taken from. They were deposited on 23 December 2026, after two independent reviews found
that the paper cited supplementary tables a reader could not reach. Each is a copy of a table of
the run already described above; nothing here is a new computation.

## License
Code: MIT License. Result tables: CC BY 4.0.

## Citation
Please cite the article (details will be added on publication) and this repository's DOI.

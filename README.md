# What Do IoT-DH Labels Measure? A Provenance Audit of a Honeypot DDoS Dataset

Code and aggregated results of the study **What Do IoT-DH Labels Measure? A Provenance Audit of a Honeypot DDoS Dataset** (MS-2026-006).

Author: Mowafaq Salem Alzboon, Department of Medical Sciences, College of Applied Medical Sciences, Amman Arab University, Jordan (m.alzboon@aau.edu.jo).

## Contents
- `code/` — the analysis code that produced the results.
- `results/tables/` — the frozen result tables reported in the paper (aggregated numbers only; no individual-level records).
- `SHA256SUMS.json` — SHA-256 fingerprint of every file in this repository.

## Data
IoT-DH Versions 1 and 2 (Mendeley Data, https://doi.org/10.17632/8dns3xbckv.1 and .2), Version 3 (the owners' Kaggle copy, SHA-256 52b6c7e95d2fb61bb28d6b1dca6b50a28e62ce0e1459e5b04657c534daf35ae2) and the DDoS SDN dataset (Mendeley Data, https://doi.org/10.17632/jxpfjc64kr.1). The source data are public and are not redistributed here.

## How the analysis was run
The audit ran as Kaggle notebooks on the full files (Version 3: 47,887,045 rows). `label_audit.py` finds the single threshold on `dur` that best reproduces the label and trains Random Forest, XGBoost and LightGBM with and without the duration columns; `amplification.py` tests whether the Version 3 label marks amplified responses; `impact_checks.py` and `local_checks.py` hold the further checks; `v3_fingerprint.py` computes the row fingerprints used to compare the versions with DDoS SDN. The result tables in `results/tables/` are the ones reported in the article and its supplementary material. See `RESULT.md` for the run record.

## License
Code: MIT License. Result tables: CC BY 4.0.

## Citation
Please cite the article (details will be added on publication) and this repository's DOI.

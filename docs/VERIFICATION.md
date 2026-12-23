# Benchmark verification

The December 17, 2026 replay rebuilt the original partitions from local source archives and ran inference with nine saved artifacts. No fitting occurred during replay. Confusion matrices matched exactly and ten scalar metrics per model matched within an absolute tolerance of 0.00001. The table reports positive-class F1 and error counts at the benchmark threshold of 0.50. Average precision summarizes the precision–recall curve and ECE is ten-bin expected calibration error.

| Cohort | Model | Test rows | F1 | Average precision | ECE | False positives | False negatives |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SMS | Logistic Regression | 1,032 | 0.9289 | 0.9739 | 0.0109 | 9 | 8 |
| SMS | Random Forest | 1,032 | 0.9304 | 0.9523 | 0.0111 | 4 | 12 |
| SMS | XGBoost | 1,032 | 0.8978 | 0.9410 | 0.0050 | 5 | 18 |
| SMS | DistilBERT | 1,032 | 0.9478 | 0.9846 | 0.0062 | 2 | 10 |
| URLS | Logistic Regression | 4,566 | 0.9771 | 0.9941 | 0.0096 | 19 | 63 |
| URLS | Random Forest | 4,566 | 0.9795 | 0.9952 | 0.0063 | 23 | 51 |
| URLS | XGBoost | 4,566 | 0.9884 | 0.9953 | 0.0054 | 8 | 34 |
| EMAIL | Logistic Regression | 458 | 0.9383 | 0.9832 | 0.0236 | 3 | 7 |
| EMAIL | Random Forest | 458 | 0.8790 | 0.9591 | 0.0272 | 5 | 14 |

## Leakage checks

The replay verified source and split SHA-256 fingerprints, total row coverage and pairwise group and row disjointness. SMS used exact normalized deduplication plus character n-gram template clustering. URL grouping used the registrable domain. The email benchmark used normalized deduplication and template clustering on the first 1,000 characters of subject and body. Groups also stay intact in the classical hyperparameter search. Vectorizers and scaling fit on training folds, sigmoid calibration fits on the calibration partition, and evaluation uses the held-out test partition. Grouping metadata is computed before partitioning. The character fingerprints used for grouping are independent of the predictor vocabulary.

| Cohort | Train | Calibration | Test | Test positives |
| --- | ---: | ---: | ---: | ---: |
| SMS | 3,094 | 1,033 | 1,032 | 119 |
| URLs | 14,559 | 4,875 | 4,566 | 1,816 |
| Email | 2,237 | 497 | 458 | 83 |

These checks establish disjointness under the implemented grouping rules. Shared campaigns across domains, paraphrases, temporal drift, benchmark source artifacts and upstream pretraining exposure remain potential sources of bias. Model rankings describe these holdouts. Small metric differences lack an estimated sampling interval.

## Error review

- **SMS.** DistilBERT had two false alarms versus nine for logistic regression, and missed ten spam messages versus eight for logistic regression. The three highest-confidence logistic false negatives had no visible URL. The two DistilBERT false positives scored about 0.90 and 0.86.
- **Email.** Both email models missed a long message containing a URL, assigning it about 0.013 and 0.010 respectively. Two of the logistic model's three highest-confidence false positives were long messages containing URLs. These are observations from selected errors and do not establish causation or cohort-wide patterns.
- **URLs.** The three highest-confidence XGBoost false negatives were short HTTPS strings with no query parameters, suspicious keywords or IP literals. The same coarse traits appear in selected false positives. Static signals can miss malicious content hosted at ordinary-looking paths.
- **Calibration.** Scores estimate the positive class under each benchmark. The UI uses independent review thresholds of 0.35 and 0.75 and a maximum-signal heuristic when several modules apply. The held-out ECE gives aggregate calibration evidence. Individual confidence intervals and calibration under modern traffic or combined OCR and QR inputs remain unmeasured.
- **Explanations.** Default logistic analyses provide exact linear SHAP in raw log-odds, with a point-mass empty TF-IDF reference for text and the training feature mean for URLs. Candidate predictions accept opt-in exact grouped SHAP over up to five groups. Tree models replace missing groups with zero transformed values. DistilBERT masks contiguous groups of token positions and keeps the original sequence length. The response reports the baseline, displayed contributions, their omitted remainder and the resulting margin. Masking can produce inputs outside the training distribution.
- **Other workflows.** Verified functionality covers Tesseract OCR, QR URL extraction, downstream classifiers, and evidence-based support and abstention. There is no measured image scam classifier, general fact-verification benchmark or live claim search.

## Reproduce

With the active bundles and source archives present, run `uv run --locked --group full python -m ml.verify`. To exercise real models, OCR, evidence, and SQLite metadata through FastAPI, run `TRUTHLENS_TEST_REAL=1 uv run --locked --group full pytest -q` with English OCR installed. The integration test generates its synthetic screenshot in memory.

All nine replays matched again on the updated macOS serving environment and in the full Linux ARM64 CPU image with networking disabled and read-only mounts. The Linux image used the CPU-only PyTorch and XGBoost distributions.

Nine finished MLflow runs carry the release manifest hash, bundle version tag and a copy of the matching manifest. The application selects a version via `active.json` at startup. Restart after updating the pointer to a reviewed, complete version.

The five curated claim excerpts were checked against their linked publisher pages. Automated claim tests cover support, contradiction, insufficient evidence, conflicting evidence and mixed claims. These checks exercise the retrieval and comparison workflow on known cases.

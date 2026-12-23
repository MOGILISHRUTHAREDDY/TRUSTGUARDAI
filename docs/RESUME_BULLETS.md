# Resume description

**TruthLens AI | Applied ML and full-stack project.** Built a React and FastAPI workspace for screening suspicious messages, email, URLs and screenshots, with offline OCR, QR decoding, calibrated model scores, linear SHAP explanations and a curated claim-evidence workflow.

- Reproduced nine classifier results from versioned artifacts on Apple Silicon and inside a Linux ARM64 CPU container. Verified source and split fingerprints and checked that training, calibration and test groups were disjoint across SMS, historical email and URL benchmarks.
- Fine-tuned and evaluated DistilBERT on 1,032 held-out SMS messages, achieving 0.948 F1 and 0.985 average precision. The historical email logistic baseline reached 0.938 F1 on 458 messages, and the URL XGBoost benchmark reached 0.988 F1 on 4,566 URLs.
- Served calibrated scikit-learn, XGBoost and DistilBERT models through FastAPI with MLflow-linked artifact versions and a React dashboard backed by evaluation manifests. Verified real inference, OCR and QR workflows through integration tests and desktop and mobile Chrome.
- Implemented offline static URL inspection, bounded image processing and opt-in metadata-only history. Exposed logistic-model feature attributions and held-out calibration diagnostics to support manual review.

The URL XGBoost score describes a benchmark candidate. The default URL workflow uses logistic regression. Use the metrics with their dataset and holdout qualifiers. [Benchmark replay](VERIFICATION.md)

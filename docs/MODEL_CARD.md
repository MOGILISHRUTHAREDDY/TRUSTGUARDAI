# Model card

| System | Intended use | Evaluation boundary |
| --- | --- | --- |
| TF-IDF logistic classifier | Flag wording similar to the benchmark’s spam examples | Separate English SMS and historical email spam benchmarks |
| Lexical logistic URL classifier | Help prioritize review of HTTP(S) URLs | UCI PhiUSIIL domain-grouped held-out data |
| Random Forest and XGBoost candidates | Compare alternative benchmark classifiers | Common per-dataset protocol |
| DistilBERT candidate | Compare contextual token representations | 1,032 held-out SMS rows on the same grouped split as classical models |
| Screenshot pipeline | Recognize text or QR content and analyze applicable signals | OCR and lexical analysis, with no image-classifier benchmark |
| Evidence retrieval | Inspect sourced claims on indexed topics | Curated corpus with limited coverage |

Outputs guide triage. They should not be used as sole grounds to block accounts, authorize payments, identify individuals or validate facts. Model scores are conditional on benchmark labels and prevalence. Changing channels, adversarial wording, distribution shift, language and source coverage can reduce reliability.

The active logistic classifiers favor compact artifacts and signed feature explanations. Calibration uses a held-out calibration fold and can become stale as prevalence changes. Confidence information should be read together with out-of-vocabulary and unsupported language statuses. The simple text gate checks alphabet character coverage and can miss non-English Latin-script text.

See [project status](../PROJECT_STATUS.md) for runs executed in this workspace. The model dashboard reads exact numerical results from immutable evaluation manifests. It shows an explicit unavailable state when the relevant artifacts are absent.

The default text, email and URL workflows use logistic regression. Candidate models are available through the explicit prediction route when loaded. Signed linear SHAP terms explain the logistic model's raw margin. Text uses the empty TF-IDF vector as the reference, and URL features use the training mean after scaling. The calibrated probability applies a separate sigmoid on the raw score. See the [replay and error analysis](VERIFICATION.md) for measured results.

Candidate models can explain grouped features or tokens through the explicit prediction route. The reference and grouping define what the values mean. Reports pair each calibrated probability with its matched held-out sample count, ECE and Brier score where available. These figures describe performance on the benchmark population.

# Interview preparation

Review the actual files and rerun at least one benchmark before using these answers. When interviewing, describe the evidence you personally inspected and decisions you can defend.

## Problem and data

1. **What problem does TruthLens solve?** It helps someone triage suspicious content by showing model scores, observable signals and cited evidence.
2. **What is the positive class for SMS?** The positive class is the publisher’s spam label. It includes unsolicited promotions and has imperfect overlap with fraud.
3. **What is the positive class for URLs?** The pipeline maps PhiUSIIL’s original phishing label 0 to internal positive class 1.
4. **Why use three benchmark cohorts?** SMS, historical email and URLs differ in representation, collection and label meaning. Each needs its own validation.
5. **Which model powers email analysis?** The default model was trained on historical email spam labels. When its bundle is absent, the API falls back to the SMS model and discloses that emails are outside that benchmark.
6. **Why remove conflicting duplicate labels?** One identical input with two labels makes the target ambiguous. Excluding its key provides a reproducible label cleanup rule.
7. **What qualifies as a near duplicate?** The training code groups digit-masked exact templates and character n-gram vectors with cosine similarity at or above 0.85.
8. **Why use connected components?** Template A can resemble B and B can resemble C. Keeping all connected forms in one group reduces split contamination.
9. **How are URL groups defined?** A bundled Public Suffix List snapshot resolves the registrable domain. The host is used when a public suffix match is unavailable.
10. **Why drop publisher-derived phishing features?** Runtime lexical inspection lacks page content and label-derived data. Recomputing URL-only features keeps the training and serving inputs aligned.
11. **How does sampling affect the URL run?** The 24,000-row default is a deterministic CPU benchmark subset sampled after cleanup. It needs its own identity when compared with the full-data benchmark.
12. **How are data versions tracked?** Each benchmark manifest records the source ZIP digest, seed-based protocol, retained counts and partition fingerprint.

## Models and calibration

13. **What is TF-IDF?** It represents a term by its within-document frequency scaled by its rarity across the training corpus.
14. **Why include word bigrams?** Pairs such as “claim prize” can provide more context than either term individually.
15. **Why normalize text with NFKC?** Width variants such as full-width Latin letters become comparable. Zero-width format characters are removed and whitespace is collapsed.
16. **How does logistic regression score a sample?** It adds a weighted feature sum and an intercept in log-odds, then applies the sigmoid.
17. **What does the regularization parameter C do?** Larger C reduces regularization. The training grid evaluates several values using grouped validation.
18. **How does Random Forest differ from one tree?** It averages randomized trees fitted to bootstrapped data, lowering variance on many datasets.
19. **How does XGBoost differ from Random Forest?** Boosting adds trees sequentially to improve the objective; the forest fits trees independently and averages them.
20. **What does a transformer add?** Self-attention gives a token a contextual representation that changes with the neighboring token sequence.
21. **Why freeze transformer layers?** Freezing lowers the cost of backpropagation and provides a practical CPU setting for a small benchmark.
22. **How does the project handle class imbalance?** The linear and forest pipelines use class weights. XGBoost derives its positive weight from training labels.
23. **Why reserve a calibration fold?** The calibrator needs estimates from samples outside the base model fit. The untouched test fold then evaluates the combined pipeline.
24. **What is Platt-style calibration here?** A second logistic regression maps the base model’s log-odds scores to probabilities on the calibration partition.
25. **Can calibration travel to a new environment?** It can degrade when class prevalence or the association between features and labels changes. Measure again on labeled samples from the target environment.
26. **Why serve logistic regression?** It yields small artifacts, low-cost inference and clear signed contributions. Benchmarks allow those trade-offs to be compared with alternative models.
27. **What happens when every SMS token is unseen?** The API reports out-of-vocabulary and omits a numeric text score.

## Evaluation and explainability

28. **What does precision measure?** It is the fraction of flagged examples that are positive.
29. **What does recall measure?** It is the fraction of positive examples that were flagged.
30. **What does F1 measure?** It is the harmonic mean of precision and recall at the chosen threshold.
31. **What does ROC-AUC represent?** It measures the quality of ranking positives above negatives across thresholds.
32. **Why include average precision?** It summarizes the precision-recall trade-off and is sensitive to performance on a minority positive class.
33. **How are FPR and FNR calculated?** FPR is false positives divided by real negatives. FNR is false negatives divided by real positives.
34. **What is ECE?** It compares mean predicted probability and observed positive frequency in bins, weighted by each bin’s sample share.
35. **What is the Brier score?** It is mean squared error between predicted probabilities and binary labels.
36. **How does the app prevent incompatible comparisons?** Dataset digests, protocol and split fingerprints identify the underlying evaluation. The DistilBERT merge checks those fields and the threshold.
37. **How is inference latency measured?** The trainer times individual calibrated inference calls on up to 100 held-out rows and records median and 95th percentile.
38. **Why show false-positive and false-negative rows?** Mistakes reveal failure types that aggregate metrics hide. The dashboard uses indexes and scores to avoid revealing corpus inputs.
39. **How do text attributions work?** Each present TF-IDF value is multiplied by its model coefficient. Contribution sign indicates the direction in raw log-odds.
40. **How do URL SHAP values work?** For the independent linear background, each feature contributes its coefficient times its displacement from the training mean in feature space.
41. **What is the limitation of SHAP for related URL features?** Features such as URL length and path depth correlate. The independent background simplifies how related features take credit.
42. **How does the system combine risk signals?** It takes the maximum available probability, marks cross-signal disagreement for review and leaves the result empty when no score is available.

## System and production

43. **Why process URLs without visiting them?** Lexical analysis avoids executing page content, exposing network details or letting arbitrary URL input fetch internal resources.
44. **What happens to a decoded QR URL?** Its text can be passed to the lexical parser. The app does not resolve it.
45. **How do image boxes reach the browser?** OCR regions carry oriented pixel coordinates, confidence and rule flags. The frontend scales them into the displayed image’s coordinate space.
46. **How does screenshot uncertainty affect fusion?** OCR confidence gates text inference. QR and eligible URL signals can still contribute independently.
47. **How is factual evidence ranked?** The service extracts short claim candidates, retrieves similar indexed passages and uses supported local comparison rules to decide when to abstain.
48. **Why can a similar passage still be insufficient evidence?** It may describe the same topic without supporting or contradicting the particular assertion.
49. **How is prompt injection handled?** The offline path treats all evidence as inert text and uses structured matching and citation data. There is no generative instruction interpreter on that path.
50. **What is stored if server history is enabled?** It stores identifiers, UTC time, risk metadata and model version for explicitly opted-in requests. Submitted content and screenshot bytes are never part of a history row.
51. **What is readiness versus liveness?** Liveness indicates that the service responds. Readiness checks the SMS and URL default models and lists email, candidate and OCR availability separately.
52. **What prevents model loading from accepting an arbitrary uploaded pickle?** Model files are local, checksummed, restricted to versioned directories and loaded via a reviewed skops type allowlist.
53. **What happens after an inference timeout?** The request returns an error promptly. The worker capacity remains reserved until its native operation ends.
54. **How does basic drift monitoring work?** It updates process-local feature means and normalizes changes using training standard deviations after a minimum sample count.
55. **Why is drift different from model performance regression?** A changed input mean is observable without labels. Measuring a decline in accuracy or calibration requires labeled outcomes.
56. **What would you measure before expanding to production?** Evaluate a recent target-domain set, quantify subgroup coverage, measure OCR and evidence quality, and run realistic latency and abuse tests.
57. **What did the email evaluation prove?** On 458 grouped historical email examples, logistic regression achieved 0.938 F1 and 0.983 average precision. The labels describe spam, and a separate contemporary security dataset would be needed to measure phishing detection.
58. **Why can the highest-F1 model differ from the default serving model?** The serving decision includes latency, memory and explainability. On SMS, DistilBERT had higher F1 and fewer false positives, while the default logistic regression missed fewer positive labels and served faster on the measured machine.
59. **How can someone verify a release without fitting a model?** Reconstruct the splits from the source archives, check dataset and split hashes, load the active model and calibration files, and recompute test metrics and confusion counts with `python -m ml.verify`.
60. **What does the SHAP baseline mean here?** For text it is the logistic model score with an empty TF-IDF vector. For URLs it is the score at the training mean in scaled feature space. The baseline, displayed terms and omitted remainder sum to the raw model margin.
61. **What is stored in MLflow versus the serving directory?** Tracking stores fitted runs, parameters, metrics and manifest provenance. FastAPI reads a version pointer and the reviewed files from its local artifact directory during startup.
62. **How does candidate SHAP stay practical on an 8 GB Mac?** It evaluates all coalitions of up to five groups in one batch. The results allocate the raw score difference across the chosen groups. Grouping and the masking reference affect the interpretation.
63. **How should I read the confidence figures in a report?** The probability comes from a calibrator fitted on its own partition. The Brier score and ECE summarize the matching held-out cohort. They cannot quantify certainty for an individual submission or for the combined screenshot score.

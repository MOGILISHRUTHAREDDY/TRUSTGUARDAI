# Learning guide

Start with the [system design](SYSTEM_DESIGN.md), then follow one real analysis from the API to the model and back. Keep a notebook of assumptions and observations you can demonstrate at an interview.

## Trace a text request

1. Submit the synthetic example `Final warning: send your OTP immediately.` through the React workspace.
2. Open DevTools Network. Find the POST, compare its response to the UI and locate the matching route in `backend/main.py`.
3. Read `ml/features.py` and `backend/assessment.py`. Print the normalized example and inspect rule matches.
4. Follow `Registry.predict` in `backend/models.py`. Explain where the vectorizer, classifier and calibration object were fitted.
5. Compare `Never share your OTP with anyone.` and an unrelated message. Record genuine false positives or out-of-vocabulary cases with the version that produced them.

## Trace image OCR

OpenCV works with pixel arrays. The screenshot service checks that the data matches a permitted file type, then prepares a grayscale image for OCR and processes QR content locally. OCR yields text regions and engine confidence. The browser scales pixel coordinates using the oriented image dimensions to overlay highlights. The inference gate depends on character-weighted OCR confidence.

## Trace evidence retrieval

Submit the synthetic claim `Sound can travel through a vacuum.` and open the referenced public source. Find the source metadata in `backend/evidence_data.json` and inspect how `backend/evidence.py` ranks text and applies conservative comparison. Try an unrelated claim, a negation and a claim containing instruction-like text. Write down how retrieval relevance and a verdict differ.

## Practical exercises

1. **Change the operating point.** Copy an evaluation run to a scratch output root. Let the test labels stay sealed while you choose a threshold from calibration data. Plot precision and recall against the candidate threshold, justify your decision and evaluate it on test exactly once.
2. **Change the representation.** Add character n-grams to the SMS vectorizer in a separate experiment. Preserve the training protocol and compare average precision, calibration and error types in MLflow.
3. **Audit leakage.** Print counts of overlapping groups across partitions. Compare with an intentionally row-random split in a scratch notebook and explain why the scores may change.
4. **Run the transformer.** Start with CPU and freeze most layers. Record epoch count, max tokens and device. Compare only against classical results with the same split fingerprint.
5. **Add a URL feature.** Implement one offline lexical feature. Explain both its legitimate and suspicious use, retrain the models and inspect the signed attribution.
6. **Add a fact source.** Choose a primary source, verify publication metadata and excerpt license, add a narrow decision rule, and test a contradiction, a related unknown and a hostile-looking excerpt.
7. **Analyze drift.** Feed a series of synthetic `.example` URLs, inspect the aggregate feature monitor and discuss what it can say without production labels.
8. **Try privacy controls.** Enable browser history, inspect the stored object, delete a record and clear history. Compare this with the explicitly authorized server metadata endpoint.

## Interview study order

1. **Evaluation first.** Reproduce the table with `python -m ml.verify`, then explain what the 119 SMS positives and 83 email positives imply about metric stability. Derive F1 from one confusion matrix and explain average precision at a changing class prevalence.
2. **Leakage and model selection.** Explain why domain and template grouping matter, what the email prefix heuristic misses, and how training folds, calibration data and the final holdout serve different purposes. Design a chronological validation split.
3. **Confidence and explanations.** Derive sigmoid calibration from a margin, explain ECE and Brier score, and reconstruct one URL margin from its baseline, SHAP values and remainder. Try the prediction endpoint with `explain=true` and explain how the five-group masking game changes the reference and interpretation for a candidate model.
4. **Transformer mechanics.** Trace tokenization, truncation to 64 tokens, frozen blocks, two logits, log-odds and calibration. Use the actual error trade-off to defend the default serving model.
5. **Serving and privacy.** Trace a timed-out request, explain why it can still occupy a worker, and walk through no-store responses, local artifact trust, multipart spooling and opt-in metadata retention.
6. **OCR, retrieval and limits.** Explain OCR confidence gating, QR parsing without link resolution and the difference between retrieval relevance and claim entailment. Design independent evaluation for all three.

## Four-week practice roadmap

| Week | Build or change | Explain back without notes |
| --- | --- | --- |
| 1 | Add one lexical URL feature on a scratch training branch or isolated artifact root. Retrain a logistic model, then compare saved versions and its SHAP baseline. | TF-IDF, logits, logistic regression, regularization, feature engineering, and why refitting a scaler on test leaks information. |
| 2 | Reproduce the SMS grouped split. Implement a row-level split as a scratch comparison, then measure the overlap and explain why that result is unsafe to promote. Compare forest and boosting error cases. | Random Forest bagging, XGBoost sequential boosting, group splits, precision, recall, F1, PR curves, ECE and Brier score. |
| 3 | Trace token IDs and masks for two examples. Use the isolated training environment and a scratch artifact output to fine-tune one frozen-layer DistilBERT run. Explain how its learned representation differs from TF-IDF. | Tokenization, self-attention, pretrained representations, transfer learning, freezing, calibration and threshold selection. |
| 4 | Add a synthetic low-contrast screenshot and a source-backed claim with a safe abstention case. Record baseline and new outcomes, audit logging behavior, and run lean and full services locally. | OCR confidence versus model probability, semantic embeddings and hybrid retrieval, citation validation, API concurrency, Docker, MLflow provenance and operational failure modes. |

After each exercise, write what changed, how you measured it and what evidence would change your decision. Use a scratch artifact directory so experiments leave the reviewed active versions intact.

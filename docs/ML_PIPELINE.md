# Machine learning pipeline

```mermaid
flowchart LR
    A[Source archives and digests] --> B[Normalization and overlap groups]
    B --> C[Train]
    B --> D[Calibration]
    B --> E[Holdout]
    C --> F[Fitted classifier]
    F --> G[Calibrated serving bundle]
    D --> G
    G --> H[Replay and manifest]
    E --> H
    H --> I[Dashboard and threshold study]
    F --> J[MLflow tracking]
    G --> K[FastAPI]
```

## Acquisition and preparation

Run `uv run --locked python -m ml.datasets all` to acquire the fixed SMS, URL and email publisher archives and verify their SHA-256 digests. Training records raw usable counts, removed duplicates, conflict counts, invalid URLs, positive-class counts and grouped split sizes. URL rows can be deterministically sampled before splitting. SMS and email cleanup use Unicode normalization, case folding and whitespace normalization. Near-duplicate grouping uses character 3–4 gram cosine similarity at 0.85 plus digit-masked exact templates. Email grouping considers only the first 1,000 normalized characters. The grouping vectorizer never feeds the classifier.

## Partitioning and tuning

A seeded grouped five-fold outer split reserves one fold as test. A four-fold grouped split on the remainder reserves calibration data. Training uses three-fold grouped cross-validation with average precision to choose regularization or tree depth. The TF-IDF weights and standard scaler are fitted inside the cross-validation pipeline. SMS group IDs represent related text templates. URL groups use registrable domains resolved from the dependency’s built-in public suffix snapshot.

## Mathematical intuition

- **TF-IDF.** Word and bigram features combine log-scaled term frequency with inverse document frequency. A term that appears in many training documents receives a lower IDF. The vector representation is sparse.
- **Logistic regression.** Linear coefficients define a log-odds sum `b + w·x`. The sigmoid maps log-odds to a probability. Regularization penalizes large weights, and class-balancing increases the weight of minority-class examples.
- **Random forest.** Trees fit bootstrapped samples and consider varying feature subsets. Averaging their class estimates reduces variance. The balanced-subsample weight is recalculated within each bootstrap.
- **XGBoost.** Boosting fits shallow trees sequentially to improve the current model’s objective. Histogram bins make split search efficient. Sample weights are recalculated from the labels in each training fold.
- **DistilBERT.** WordPiece tokens acquire context through self-attention. A classification head reads contextualized hidden states, and gradients update the head and selected transformer layers. Compared with TF-IDF, token order and context can change the representation.

## Calibration and evaluation

Fit a logistic calibration map on the disjoint calibration partition using clipped base probabilities transformed to log odds. Report 0.50 benchmark-threshold classification metrics, average precision, ROC-AUC, equal-width expected calibration error, Brier score and inference timings on the untouched test partition. The operational risk display uses independent review cutoffs of 0.35 and 0.75. Average precision is the precision-recall summary used here.

A model with high ROC-AUC can still have poor calibration or too many false positives at a particular threshold. Compare rows only when the dataset digest, split fingerprint and protocol match. The dashboard shows representative high-confidence mistakes using held-out row indexes to avoid publishing text or active links.

## Interpretability and fusion

TF-IDF term contributions multiply the normalized term weight by its learned coefficient. For URL features, independent linear SHAP compares a standardized feature’s contribution with its training-mean reference, yielding `w_j × (x_j − E[x_j])` in raw log-odds. Correlated features can share evidence in practice, so interpret the independence assumption carefully. Both attributions use pre-calibration model scores.

Multiple modalities use the maximum available benchmark probability as a heuristic. A strong high/low disagreement triggers review. Missing results are excluded, and absent applicable models yield a null score. OCR confidence gates text inference at 0.45. Phrase rules annotate the result without changing probabilities. Factual-claim evidence is evaluated independently.

Opt-in candidate explanations enumerate the coalitions of at most five groups and compute group Shapley values on the raw score. Tree candidates use a zero transformed reference, and DistilBERT uses masked tokens. Calibration figures in a report describe the model's held-out cohort. Fusion has no separate labeled cohort or calibration map.

## Reproduction commands

```bash
uv run --locked --group training python -m ml.training sms --models lr rf xgb --mlflow sqlite:///mlflow.db
uv run --locked --group training python -m ml.training urls --models lr rf xgb --url-limit 24000 --mlflow sqlite:///mlflow.db
uv run --locked --group training python -m ml.training email --models lr rf --mlflow sqlite:///mlflow.db
```

Model archives and evaluation JSON sit under `artifacts/<dataset>/<version>/`. Each run logs classifier settings, grouped protocol and held-out metrics to MLflow when configured. Versioned manifests hold the artifact hashes and benchmark provenance. Promote a model only after checking metrics, source release and runtime dependency compatibility.

The historical DistilBERT training recipe uses a separate environment with `requirements-transformer.txt` and the pinned upstream checkpoint. It retains the original framework versions, including for the optional CUDA experiment. The recipe is outside the serving lock and is unnecessary for restoring or replaying the released weights.

```bash
uv venv --seed --python 3.12.16 .local/transformer-training
.local/transformer-training/bin/python -m pip install -r requirements-transformer.txt
.local/transformer-training/bin/python -m ml.transformer --epochs 1 --freeze-blocks 5 --max-length 64
```

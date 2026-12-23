# Portfolio material

## Three resume bullets

- Built TruthLens AI, a React and FastAPI screening workspace that uses nine saved models for SMS spam, historical email spam and static URL phishing analysis, with OCR, QR decoding, calibration and SHAP explanations.
- Replayed grouped held-out benchmarks without retraining. DistilBERT achieved 0.948 F1 on 1,032 SMS messages, logistic regression achieved 0.938 on 458 historical emails, and URL XGBoost achieved 0.988 on 4,566 URLs.
- Evaluated a separate positive-only smishing cohort. At a threshold of 0.50, DistilBERT flagged 1,003 of 1,011 scored messages. Compared the models across operating points and documented abstentions, deployment limits and reproducible ARM64 runtime profiles.

## Detailed project description

TruthLens AI is an applied ML portfolio project for triaging suspicious content. FastAPI loads immutable model bundles and their calibration objects. The React workspace provides five analysis tools, a synthetic demo and a benchmark dashboard. Screenshot analysis uses local OCR and QR decoding, then runs applicable text and static URL classifiers. The factual-claim tool compares selected English statements against a narrow local evidence index and abstains when support is insufficient. The evaluation separates historical holdouts, a research phishing-only sample and deliberately small synthetic workflow checks. MLflow run links, grouped data splits and versioned artifacts make results traceable.

## GitHub description

Privacy-focused AI triage workspace with calibrated SMS, historical email and URL models, offline OCR and QR analysis, SHAP and reproducible evaluation.

## LinkedIn announcement draft

I’m sharing TruthLens AI, an applied ML project for exploring suspicious messages, links and screenshots. I built a React and FastAPI workspace around saved classifiers, local OCR and QR decoding, and a benchmark dashboard with threshold and calibration views.

One result I can defend is DistilBERT’s 0.948 F1 on 1,032 grouped held-out SMS examples. On a separate phishing-only research cohort, it flagged 1,003 of 1,011 scored messages at the same threshold. That second experiment measures detection coverage, while false alarms and precision require a representative benign cohort. The project also reports the cases it abstains on, and the demo uses synthetic examples.

Project repository: https://github.com/MOGILISHRUTHAREDDY/TRUSTGUARDAI

## 30-second introduction

TruthLens AI is a React and FastAPI workspace for reviewing suspicious messages, email, URLs and screenshots. I can walk through the saved models, grouped data split, probability calibration and SHAP outputs. DistilBERT reached 0.948 F1 on the SMS holdout. I also tested it on a separate phishing-only dataset and built a demo that runs actual inference on synthetic examples.

## Two-minute technical explanation

- **0:00–0:35** — Separate the labels. The SMS and historical email models estimate spam. URL models estimate the source dataset’s phishing label from lexical features. OCR and QR decoding produce inputs for those models. The claim tool uses a separate evidence path.
- **0:35–1:05** — Explain grouping before splitting. Use groups to reduce leakage from near-duplicate SMS templates and repeated registrable domains. Fit the model on train, calibrate on a separate partition and evaluate on holdout. Explain the role of F1, average precision and ECE.
- **1:05–1:35** — Compare the historical SMS result with the external phishing-only cohort. Explain why the latter can estimate positive detection coverage at a threshold while fresh benign traffic is needed for false positives and calibration.
- **1:35–2:00** — Explain model checksums, MLflow links, local OCR, and the privacy boundary. Describe grouped candidate SHAP and why a fused screenshot score is a heuristic.

## Three-minute demonstration

- **0:00–0:30** — Open Demo lab. Run the ordinary SMS, then show a job offer. Contrast model scores with rule indicators and demonstrate the redacted output.
- **0:30–1:20** — Run the QR screenshot. Point out OCR engine confidence, highlighted regions, the inert decoded URL and the combined-signal uncertainty.
- **1:20–1:55** — Compare the Apollo example with the uncovered city-library statement. Show the publisher and why the latter abstains.
- **1:55–2:40** — Select DistilBERT on Model performance. Set threshold 0.75 and discuss the recall and false-positive trade-off. Show the held-out interval and reliability curve.
- **2:40–3:00** — Close with the separate phishing-only result, the historical email limitation and one next validation step you can explain.

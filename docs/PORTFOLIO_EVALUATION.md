# Portfolio evaluation

## Protocol

The nine original model bundles and manifests were replayed without fitting. The extended replay resamples whole holdout groups with replacement using seed 42 and 500 replicates. It reports percentile intervals for F1 at threshold 0.50, average precision and Brier loss. The intervals describe variation on these datasets with fixed weights. They exclude retraining variation and give no guarantee about future traffic.

The dashboard shows up to 101 points from each empirical precision–recall curve. The threshold selector uses exact held-out counts at seven thresholds and never changes production decisions. An aggregate study is displayed only when the active cohort and model versions and split digest match. No raw probabilities keyed to examples, private text, or original dataset rows are part of the frontend study file.

```bash
python -m ml.verify --study > .local/study.json
python - <<'PY'
import json
from pathlib import Path

report = json.loads(Path('.local/study.json').read_text())
study = {key: {field: value[field] for field in ('version', 'split_sha256', 'study')}
         for key, value in report.items()}
Path('frontend/src/evaluation-study.json').write_text(json.dumps(study, separators=(',', ':')) + '\n')
PY
```

## External smishing study

The external set comes from the 2024 IEEE research release, *On SMS Phishing Tactics and Infrastructure*, by Nahapetyan et al. The publisher's repository labels the public release MIT. The source is positive-only, containing phishing messages flagged by VirusTotal and APWG. Its collection and labeling differ from the historical SMS spam benchmark. Read only the message column for inference and keep the raw CSV local, since the archive also includes destination numbers. [Publisher repository](https://github.com/wspr-ncsu/sms-phishing)

From 28,067 normalized unique messages, sample 1,200 using seed 42. Group these messages together with the entire historical SMS reference using the training-era grouping algorithm. No sampled group collided with the historical reference under this procedure. Retaining one sampled example per external template group removed 185 repeats. The script gate abstained on four of the remaining 1,015 messages. These checks do not rule out unsampled overlap or exposure during model pretraining.

| Saved SMS model | Flagged at 0.35 | Flagged at 0.50 | Flagged at 0.75 | Scored |
| --- | ---: | ---: | ---: | ---: |
| Logistic Regression | 883 | 785 | 612 | 1,011 |
| Random Forest | 533 | 525 | 380 | 1,011 |
| XGBoost | 234 | 229 | 14 | 1,011 |
| DistilBERT | 1,008 | 1,003 | 989 | 1,011 |

DistilBERT missed eight scored examples at 0.50. SMS logistic regression missed 226. Counting the four abstentions as unflagged, DistilBERT covered 1,003/1,015 (98.8%) of eligible sampled positives. The collection has no benign comparison arm, so it cannot estimate precision, real-world false-alarm rates or calibration. The results do not justify selecting a production threshold. Scores in this study use the same rounded module probabilities exposed by the serving API.

```bash
mkdir -p .local
curl -fsSL 'https://raw.githubusercontent.com/wspr-ncsu/sms-phishing/a4f18cedc9909cbf8234eea3c2028080a1e95cd4/phishing_messages.csv' \
  -o .local/ncsu-sms.csv
python -m ml.external_sms .local/ncsu-sms.csv
```

## Synthetic challenge

`python -m ml.challenge` runs fixed examples through FastAPI. The fixtures use reserved domains and contain no real account details. They cover 22 classification cases, four rendered screenshots and eight curated claim cases. This small authored set measures workflow behavior and gives qualitative error examples. It has no population interpretation.

- The default SMS model got six of seven scored English cases right. It abstained on two Hindi and two Telugu examples under its script gate. Four examples cannot establish language accuracy.
- The default email model got all five example labels right. The default URL model flagged all three intentionally suspicious-looking strings plus all three benign reserved-domain strings. These are synthetic false alarms and reveal a domain-shift limitation on never-resolving example domains.
- DistilBERT detected all but eight scored messages in the external positive cohort, yet missed four positives in the seven-example English SMS challenge. Different threat wording and sample sizes make these distinct checks.
- All eight curated claim cases matched their expected state. The check covers support, contradiction and abstention on a five-source index. Independent retrieval and entailment accuracy remain unmeasured.

| Screenshot | Expected phrases found | Text URLs | QR payloads | Suspicious regions | Scored modules |
| --- | ---: | ---: | ---: | ---: | ---: |
| Prize advertisement | 2/2 | 2/2 | 0/0 | 2 | 3 |
| Job offer | 2/2 | 1/1 | 0/0 | 2 | 2 |
| QR payment request | 2/2 | 0/0 | 1/1 | 1 | 2 |
| Routine update | 2/2 | 0/0 | 0/0 | 0 | 1 |

Images use clean generated text. Real camera images, multilingual OCR and visually degraded submissions remain unmeasured. OCR engine confidence is not model certainty, and combined screenshot risk uses a maximum-signal heuristic.

## Serving microbenchmark

Apple Silicon, Python 3.12, same full native runtime and synthetic payloads. Each route used 10 warmups and 70 sequential in-process FastAPI requests. The change caches fitted feature names at model load so SHAP doesn't rebuild the whole vocabulary on each request. The report preserves the original feature names and signed contributions.

| Route | Before p50 | After p50 | Before p95 | After p95 |
| --- | ---: | ---: | ---: | ---: |
| Text | 3.153 ms | 1.132 ms | 4.170 ms | 1.589 ms |
| Email | 6.709 ms | 1.072 ms | 7.287 ms | 1.288 ms |

Single-process startup was 8.98 s before and 7.85 s after, one measurement each. The design change increases retained feature metadata slightly; it does not establish a memory or cold-start improvement. These are development-machine measurements and exclude network overhead and concurrent load. The demo is lazy-loaded; the new interactive dashboard adds its aggregate evaluation bundle.

Run `PYTHONPATH=. python scripts/measure-serving.py` with the same serving dependencies and runtime environment described in the README.

## Selected holdout intervals and operating points

| Model and benchmark | 95% grouped F1 interval |
| --- | --- |
| DistilBERT, SMS | 0.9140–0.9748 |
| Logistic Regression, historical email | 0.8896–0.9714 |
| XGBoost, URLs | 0.9843–0.9920 |

For DistilBERT SMS at thresholds 0.35, 0.50 and 0.75, the precision/recall pairs were 0.974/0.941, 0.982/0.916 and 0.982/0.908. For URL XGBoost, the same pairs were 0.991/0.982, 0.996/0.981 and 0.997/0.975. The higher threshold reduced URL false positives from eight to six and increased false negatives from 34 to 45 relative to threshold 0.50.

## External campaign-associated URL study

The same pinned IEEE release provides 35,128 campaign rows. A seeded sample of 1,500 kept the first URL per campaign. One first URL was unusable, 42 shared a registrable domain with the complete PhiUSIIL input archive, and 1,306 repeated an already retained external domain. The resulting 151 came from distinct registrable domains. This archive associates URLs with phishing campaigns. It supplies neither a benign control nor standalone verification of each destination's content. The analysis parsed static URL features and made no requests to the destinations.

| Saved URL model | Flagged at 0.35 | Flagged at 0.50 | Flagged at 0.75 | Scored |
| --- | ---: | ---: | ---: | ---: |
| Logistic Regression | 86 | 79 | 75 | 151 |
| Random Forest | 125 | 124 | 123 | 151 |
| XGBoost | 123 | 123 | 122 | 151 |

```bash
mkdir -p .local
curl -fsSL 'https://raw.githubusercontent.com/wspr-ncsu/sms-phishing/a4f18cedc9909cbf8234eea3c2028080a1e95cd4/phishing_campaigns.csv' \
  -o .local/ncsu-campaigns.csv
python -m ml.external_urls .local/ncsu-campaigns.csv
```

## Container and frontend size

Docker Engine reported backend image sizes of 256,247,431 → 256,251,687 bytes for the lean profile, and 512,158,021 → 512,162,263 bytes for the full CPU profile. The serving optimization added a few kilobytes of code and did not remove either runtime profile. In the Vite production report, the main application chunk moved from 123.08 to 123.42 kB gzip, while the lazy Models chunk grew from 10.68 to 18.74 kB gzip with the versioned study; the lazy Demo chunk is 1.33 kB gzip. These are build-output sizes, not browser memory measurements.

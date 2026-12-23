# Restore the reviewed models

The repository commits [a SHA-256 lock](../artifacts.lock.json) for 31 files across the active SMS, email, URL and DistilBERT bundles. It covers the active pointers, manifests, model and calibrator files, and tokenizer and checkpoint files. The model files remain in private storage controlled by the owner. A public download endpoint has not been approved.

Obtain the reviewed directory from the owner through an approved private transfer. The input should contain `sms/`, `sms-distilbert/`, `email/` and `urls/` at its root. No credentials, tracking databases or datasets are required for serving.

```bash
uv run --locked --no-sync python scripts/restore_models.py /path/to/reviewed-bundle
uv run --locked --no-sync python scripts/restore_models.py /path/to/reviewed-bundle --restore-to artifacts
uv run --locked --no-sync python scripts/restore_models.py artifacts
```

Restoration refuses an existing destination and copies only locked files. If `artifacts/` already exists, verify it in place or restore into a new directory and point `TRUTHLENS_ARTIFACTS` there for native serving. The script reads files as bytes and does not load models or download anything. A matching checksum ties the bytes to this source revision. Use an owner-approved source for both the code revision and the bundle.

Replay uses the original pinned publisher archives under `data/raw/`. Run `uv run --locked python -m ml.datasets all` to fetch them, then `uv run --locked --group full python -m ml.verify` to confirm split fingerprints, errors and reported metrics. Neither restoration nor replay fits weights. [Benchmark details](VERIFICATION.md)

## Redistribution review

| Material | Publisher terms and release decision |
| --- | --- |
| UCI SMS Spam Collection and PhiUSIIL Phishing URL | The publisher lists CC BY 4.0. Preserve author and dataset attribution, license links and a description of changes if sharing. The release uses publisher downloads and keeps corpus files out of Git. [SMS collection](https://archive.ics.uci.edu/dataset/228/sms%2Bspam%2Bcollection) · [PhiUSIIL](https://archive.ics.uci.edu/dataset/967/phiusil-phishing-url-dataset) |
| Historical SpamAssassin email | The publisher says text copyright remains with the original senders. Keep the archives and derived email bundles private pending review. Vocabulary and other fitted state belong in that review. [Publisher corpus notes](https://spamassassin.apache.org/old/publiccorpus/readme.html) |
| DistilBERT | The upstream checkpoint lists Apache-2.0. The fine-tuned checkpoint also uses the SMS corpus. Before sharing, review the combined provenance and prepare the applicable license, notices, attribution and change description. [Pinned upstream checkpoint](https://huggingface.co/distilbert/distilbert-base-uncased/tree/12040accade4e8a0f71eabdb258fecc2e7e948be) |
| External evaluation and curated evidence | The external project identifies its repository as MIT and requests citation. Its source rows include sensitive fields. The portfolio uses aggregate results and synthetic examples. Curated excerpts retain publisher citations and remain subject to their own terms. [External research release](https://github.com/wspr-ncsu/sms-phishing) · [Dataset attribution](DATASET_CARD.md) |

The initial source snapshot includes aggregate evaluation data, synthetic demo assets, source and documentation. Before approving a public weight release, decide which individual bundles to share and review their contents and terms. A container image with embedded weights requires the same approval as distributing the weights directly.

## Source license

The [MIT License](../LICENSE) covers only the original TruthLens AI source code. Third-party dependencies remain under their respective package licenses and notices. The terms in the redistribution table apply independently to datasets, model weights and publisher excerpts. The source snapshot contains dependency declarations and lockfiles. Installed dependencies, raw datasets and trained weights are kept outside Git.

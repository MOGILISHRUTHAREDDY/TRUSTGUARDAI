# Dataset card

## UCI SMS Spam Collection

- Attribution: Tiago A. Almeida and José María Gómez Hidalgo, *SMS Spam Collection*, UCI Machine Learning Repository. DOI [10.24432/C5CC84](https://doi.org/10.24432/C5CC84).
- Publisher lists 5,574 records and a CC BY 4.0 license. Raw file parsing counts actual valid rows, which may vary from publisher metadata. [Source and license](https://archive.ics.uci.edu/dataset/228/sms%2Bspam%2Bcollection)
- Labels are ham and spam. The corpus combines older mobile message collections with geographic and channel biases. It contains neither forensic fraud outcomes nor general email validation.
- The pipeline removes identical normalized messages, drops conflicting exact keys and groups digit-masked near-duplicates before splitting. Raw examples stay local and evaluation error rows show identifiers and probabilities only.

## UCI PhiUSIIL Phishing URL

- Attribution: Arvind Prasad and Shalini Chandra, *PhiUSIIL Phishing URL (Website)*, UCI Machine Learning Repository, 2024. DOI [10.1016/j.cose.2023.103545](https://doi.org/10.1016/j.cose.2023.103545).
- UCI lists 235,795 instances and a CC BY 4.0 license. Source labels use 0 for phishing and 1 for legitimate. Training converts phishing to positive class 1. [Source and license](https://archive.ics.uci.edu/dataset/967/phiusiil%2Bphishing%2Burl%2Bdataset)
- Only URL and label columns are read. The runtime feature extractor rebuilds lexical features offline. Publisher-provided page, corpus and label-derived features are excluded to keep serving parity and reduce leakage.
- Data collection and class balance differ from live traffic. Random grouped evaluation estimates in-corpus performance on separate registrable domains. Future-campaign validation would require time-indexed collection.
- Live URLs from the archive are never visited. The repository excludes raw archives and weights.

## Evidence corpus and remaining coverage

The offline claim index uses curated, short excerpts from the cited official sources and records provenance in `backend/evidence_data.json`. It covers selected demonstration topics. FEVER is a research benchmark with annotated claims and Wikipedia evidence, useful for independent retrieval and inference evaluation. Before adapting it or its Wikipedia snapshot, review the separate license information and preserve attribution. [FEVER data and license links](https://fever.ai/dataset/fever.html)

Current phishing email, annotated screenshot scams, PhishTank and URLhaus data remain outside these benchmarks. Use synthetic examples for product demonstrations. A new dataset integration needs a license, schema, acquisition checksum, grouping plan, label definition and exposure review.

## Email spam benchmark

The benchmark uses the SpamAssassin `20030228` releases of easy ham, hard ham and spam. The downloader pins all three archive hashes. Training reads only matching message members directly from the archives, extracts the subject and inline plain text or HTML text, and excludes attachments and transport headers. It truncates model text at 10,000 characters, removes normalized duplicate and conflicting texts, and uses character-template grouping on the first 1,000 characters.

The resulting 3,192 examples include 473 spam labels, with 458 messages and 83 spam labels in the held-out partition. Historical mail and the publisher's collection process limit conclusions about current phishing or traffic prevalence. Raw messages stay local. The publisher retains original sender copyright and asks that the corpus never be sent through a live mail system. [SpamAssassin public corpus notes](https://spamassassin.apache.org/old/publiccorpus/readme.html)

## External and synthetic checks

The external SMS check uses the positively labeled research archive of Nahapetyan et al. (IEEE S&P, 2024). The publisher labels the repository MIT and requests citation. The original data stays local, inference reads only the message field, and published results contain aggregate counts. The synthetic fixtures are authored examples using reserved domains. Neither cohort replaces the original benchmark. [Publisher](https://github.com/wspr-ncsu/sms-phishing) · [Evaluation protocol](PORTFOLIO_EVALUATION.md)

The [MIT License](../LICENSE) covers the original project source code. Third-party models, corpora and excerpts remain subject to their respective terms. See the [artifact redistribution review](ARTIFACT_RESTORATION.md).

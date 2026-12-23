# TruthLens AI project status

## Initial source release

- The owner approved MIT for the original TruthLens AI source code. Third-party datasets, models, dependencies and excerpts retain their respective licenses and notices. Raw corpora and trained weights remain outside the source snapshot. [Source license](LICENSE) · [Redistribution review](docs/ARTIFACT_RESTORATION.md)
- Docker Compose configuration validation passed. Image builds and container smoke tests remain unverified because the Docker daemon was unavailable. Hosted GitHub Actions verification is also pending.
- Pillow 13.0.0 remains pinned. Its moderate-severity ImageMath advisory lists no fixed release as of December 23, 2026. The screenshot code uses Pillow for image validation and conversion and does not call ImageMath. [Pillow advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)

## Portfolio release preparation, December 23, 2026

- Verified isolated Apple Silicon installs from public registries without the repository's `.venv` or `.local` dependencies. Python 3.12.16 and uv 0.14.0 installed the lean and full CPU environments from the hashed `uv.lock`. Node 22.24.0 and npm 10.9.9 installed the frontend with `npm ci` and an empty npm cache. The Python lock covers Apple Silicon macOS and x86-64/arm64 Linux. Linux execution remains pending.
- Upgraded Transformers to 5.25.0 and test-only jsdom to 31.3.0 to clear published advisories in the previous lock candidates. The final npm audit found zero known advisories. The Python audit reported one moderate advisory in Pillow 13.0.0 with no published fix. The app does not invoke Pillow's affected ImageMath API. [Pillow advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
- Restored all 31 locked files to a new temporary directory and verified them again. The restored artifacts reproduced all nine model results without fitting. The public UCI SMS and URL downloads matched the original benchmark hashes. Public redistribution of model weights and corpora remains pending a separate approval and rights review. [Artifact restoration and terms](docs/ARTIFACT_RESTORATION.md)
- Full backend verification passed with 65 tests and 5 subtests using the restored artifacts and English OCR. The lean test run passed 64 tests and 5 subtests and skipped the opt-in full-profile test. Ruff, mypy, SQLite migration, frontend lint, TypeScript, all 19 frontend tests and the production build passed.
- The native production build passed Chrome smoke tests at 1440 px and 390 px in each clean environment. Both profiles served real predictions and English OCR from the restored bundle. Browser smoke now uses the checked-in synthetic QR example, and the backend integration test generates its image in memory.
- CI uses immutable action commits and the runtime version files. It checks the dependency locks, tests, frontend builds and the degraded readiness behavior for lean and full Compose builds without private artifacts. Actionlint and local Compose configuration validation passed. The Docker daemon was unavailable, so the new images and container smoke tests were not executed. Hosted Actions have not run.
- Verified the initial-commit file selection with a temporary Git index and expanded the Git and Docker exclusions for local environments, credentials, caches, databases, corpus files and weights. The linked public repository reported size zero during this pass.

## P0 application update, December 23, 2026

- Lean readiness requires all six classical models and English OCR. Full readiness also requires both XGBoost models and DistilBERT. `/ready` returns 503 if a requirement is missing. `/api/v1/readiness` stays available and reports the release profile, missing models, OCR status, email mode and upload limit. Liveness remains independent of model availability.
- Degraded reports identify missing classifiers and OCR failures. Email reports identify SMS fallback and the model dataset, while the browser shows fallback before submission and beside the result. The URL form delegates parsing to the API, the screenshot form reads the configured byte limit, and request errors distinguish busy workers, unavailable services, deadlines and invalid inputs.
- Verification passed locally with the existing serving dependencies and reviewed artifacts. Backend pytest reported **62 passed and 5 subtests passed**, including real models and English OCR. Ruff and mypy passed. Vitest reported **19 passed**, and ESLint, TypeScript and the Vite production build passed.
- Chrome passed at **1440 px and 390 px** against the native production build in both profiles. Full readiness reported nine loaded models, and lean readiness reported six. Both served all five workflows with English OCR and passed the benchmark, demo and navigation smoke checks. The browser URL smoke used a bare hostname.
- Compose configuration validation passed for lean and for full with the history profile and a custom upload limit. The Docker daemon was unavailable, so rebuilt container images and container smoke tests remain unverified. No model artifacts changed, no training ran and no deployment was performed.

## Verified in the portfolio pass

- All nine saved models replayed on the original grouped SMS, historical email and URL holdouts without retraining. Added version- and split-matched precision–recall curves, seven threshold operating points, and 500-replicate group bootstrap intervals for F1, average precision and Brier score.
- Evaluated 1,015 positive examples from a separate SMS phishing research release after normalized sampling, template grouping and historical overlap checks. DistilBERT flagged 1,003 of 1,011 scored examples at 0.50 and abstained on four. Reported thresholds and misses for all four SMS classifiers.
- Evaluated 22 synthetic classification inputs, four rendered screenshots and eight curated claim cases. OCR recovered eight expected phrases, three text URLs and the expected QR payload across four fixtures. The four authored Hindi and Telugu inputs triggered abstention. These are workflow checks.
- An external static URL check covered 151 domain-deduplicated campaign-associated URLs with no registrable-domain overlap with the full PhiUSIIL archive. At 0.50, logistic regression flagged 79, Random Forest 124 and XGBoost 123. No destination was visited.
- The synthetic demo uses actual inference for ten examples, skips browser history and returns reviewers to the demo from the report. The dashboard adds interactive threshold exploration, and screenshots show OCR engine confidence.
- Cached fitted feature names at model load. Median local API latency moved from 3.153 ms to 1.132 ms for the measured text request and from 6.709 ms to 1.072 ms for the measured email request. These sequential in-process measurements exclude network and production load.
- Fifty backend tests and five subtests passed with real artifacts and OCR. The nine frontend tests, Ruff, mypy, ESLint, TypeScript and the production build passed. Chrome smoke coverage passed at 1440px and 390px on the native app and full Compose. The full ARM64 stack served nine real model predictions and SHAP. The lean stack loaded six models and OCR. Python and npm advisory scans reported zero known findings in the checked environments.
- Earlier local checks verified SQLite and PostgreSQL metadata history and all nine MLflow release links. The portfolio pass preserved those artifacts and did not edit the tracking databases.

## Implemented with limited verification

- The claim workspace validates curated HTTPS citation syntax, exposes publisher domains and can blend TF-IDF and local embeddings for context ranking when a vetted embedding model is configured. Default lexical retrieval, case-based verdicts and abstention were exercised. No live semantic checkpoint, learned entailment, or independent factual benchmark was evaluated.
- Cloud Run configuration and a private, capped pilot runbook are ready for an authorized environment. Hosted CI, cold-start and memory measurements, OS image scanning, ingress verification and a cloud pilot remain pending.
- The GitHub API confirmed the linked public repository and reported size zero. Its root contents endpoint exposed no files. Publication is awaiting owner approval.

## Evaluation limits

- The historical email metric describes spam labels. Modern phishing mail, sender authentication and attachments remain unmeasured.
- The external SMS and campaign-associated URL cohorts have no benign cases. Detection coverage is measurable, while external precision, false-positive rate and calibration remain unresolved. The available mixed-label publisher download returned an access error.
- Synthetic screenshots use rendered clean text. Independent camera photos, low-quality captures, additional OCR languages and general screenshot accuracy remain pending. Screenshot fusion is a heuristic.
- Hindi and Telugu are outside verified model coverage. Group bootstrap intervals concern sampling variability on fixed holdouts. Individual uncertainty and uncertainty after distribution shift remain open.

[Portfolio evaluation](docs/PORTFOLIO_EVALUATION.md) · [Benchmark replay](docs/VERIFICATION.md) · [Portfolio material](docs/PORTFOLIO.md)

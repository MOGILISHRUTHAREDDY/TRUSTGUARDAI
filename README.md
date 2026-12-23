# TruthLens AI

TruthLens is a privacy-first workspace for reviewing suspicious messages, email, links, screenshots and factual claims. It combines supervised text and URL models, OCR, lexical URL inspection and source-backed claim review. Each result includes the available model evidence, operating limitations and practical precautions. Treat the result as a screening aid and verify high-consequence decisions independently.

[![TruthLens synthetic demo lab](docs/screenshots/demo-1440.jpg)](docs/screenshots/demo-1440.jpg)

[Mobile demo](docs/screenshots/demo-390.jpg) · [Model dashboard](docs/screenshots/model-performance.jpg) · [OCR and QR result](docs/screenshots/screenshot-analysis.jpg)

The React and TypeScript workspace sends requests to a same-origin FastAPI API. FastAPI loads versioned scikit-learn, XGBoost and DistilBERT bundles for local inference, uses OpenCV and English Tesseract for screenshots, and reads a curated evidence index for claims. Training and MLflow tracking run separately. Optional history stores metadata in SQLite or PostgreSQL. [Architecture and data flow](docs/SYSTEM_DESIGN.md)

| Benchmark | Highest measured F1 | Held-out rows |
| --- | --- | ---: |
| SMS spam | DistilBERT, 0.948 | 1,032 |
| Historical email spam | Logistic Regression, 0.938 | 458 |
| Static phishing URLs | XGBoost, 0.988 | 4,566 |

These are positive-class F1 scores at 0.50 on grouped historical holdouts. The normal analysis workflows serve Logistic Regression. Candidate models are available through the prediction API. The external cohorts are positive-only and cannot measure false positives or external calibration. Email scores describe historical spam, screenshot results depend on OCR, and claim coverage is limited to the curated evidence index. [Full model comparison](docs/VERIFICATION.md) · [External, uncertainty and workflow evaluation](docs/PORTFOLIO_EVALUATION.md)

## Start locally

Use [uv](https://docs.astral.sh/uv/getting-started/installation/) 0.14.0 and the Node version in `.node-version`. The Python version is in `.python-version`. The lock covers Apple Silicon macOS and x86-64/arm64 Linux. Install `libomp` and `tesseract` with Homebrew on Apple Silicon. On Debian or Ubuntu, install `tesseract-ocr` and `tesseract-ocr-eng`. Confirm that `tesseract --list-langs` includes `eng`.

From the repository root, install the full CPU profile and build the frontend. The source checkout can run in degraded mode before you restore the reviewed model files.

```bash
uv python install --no-bin
uv sync --locked --group full
npm --prefix frontend ci
npm --prefix frontend run build
if [ "$(uname -s)" = Darwin ]; then
  export DYLD_LIBRARY_PATH="$(.venv/bin/python -c 'from importlib.util import find_spec; from pathlib import Path; print(Path(find_spec("torch").origin).parent / "lib")')${DYLD_LIBRARY_PATH:+:$DYLD_LIBRARY_PATH}"
fi
TRUTHLENS_FULL_MODELS=1 TRUTHLENS_FRONTEND_DIST=frontend/dist OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 \
  uv run --locked --group full uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open `http://127.0.0.1:8000`. To use frontend hot reload during development, run `npm --prefix frontend run dev` in another terminal and open `http://127.0.0.1:5173`.

Open `/demo` to run synthetic samples without entering personal information. The OpenAPI UI is at `http://127.0.0.1:8000/docs`. The landing page is at `/welcome`. For the lean profile, omit `--group full` from sync and startup, skip the Torch library command, and set `TRUTHLENS_FULL_MODELS=0`. Restart FastAPI after restoring a verified bundle. Indicators, static URL characteristics and claim retrieval are available when models are missing.

| Workflow | What runs |
| --- | --- |
| Message or email | Separate calibrated SMS and email spam classifiers, phrase rules and static features for extracted URLs |
| URL | Calibrated phishing estimate, lexical characteristics and signed linear SHAP contributions |
| Screenshot | Image validation, OpenCV quality checks and QR decoding, OCR, then applicable text and URL analysis |
| Claim | Candidate sentence extraction and conservative comparison against a small editorial evidence index |
| Model performance | Actual held-out artifacts, comparable model rows and calibration, latency and error summaries |

### Restore missing model bundles

The source checkout contains a checksum lock for the four active bundles. It excludes the weights, raw datasets and tracking databases. For scored demos, obtain a private copy of the reviewed artifact directory from the project owner. Public redistribution has not been approved. [Artifact restoration and terms](docs/ARTIFACT_RESTORATION.md)

```bash
uv run --locked --no-sync python scripts/restore_models.py /path/to/reviewed-bundle --restore-to artifacts
uv run --locked --no-sync python scripts/restore_models.py artifacts
```

If `artifacts` already exists, verify it in place or restore to a different directory and set `TRUTHLENS_ARTIFACTS` when starting FastAPI. For replay, acquire the publisher archives with `uv run --locked python -m ml.datasets all` and run the verification command below. Training is a separate experiment. [Pipeline and training options](docs/ML_PIPELINE.md)

### Docker

Place the reviewed artifacts at `./artifacts` before starting the containers. `docker compose up --build` serves the workspace on `http://localhost:8080` and the backend on port 8000. The default image loads the six logistic and Random Forest models and is the smaller option for an 8 GB Mac. Use `TRUTHLENS_FULL_MODELS=1 docker compose up --build` to include XGBoost and DistilBERT runtime dependencies. Compose mounts the local artifact root read-only and provides Tesseract with English data. The optional `history` profile adds PostgreSQL. [Deployment guide](docs/DEPLOYMENT.md)

### API

| Method and route | Input or purpose |
| --- | --- |
| POST `/api/v1/analyze/text`, `/email`, `/claim` | JSON object with `text` |
| POST `/api/v1/analyze/url` | JSON object with `url` |
| POST `/api/v1/analyze/screenshot` | Multipart field `file`, PNG, JPEG or WebP |
| GET `/health`, `/ready` | Liveness and release readiness. Readiness returns 503 when a required model or English OCR is unavailable |
| GET `/api/v1/readiness` | Profile, ready or degraded status, available and missing models, OCR status, email fallback mode, and screenshot limit in bytes |
| POST `/api/v1/models/predict` | JSON `text`, plus `dataset` and `model` query parameters for a loaded model. Add `explain=true` for candidate SHAP |
| GET `/api/v1/models/evaluations` | Active benchmark manifests |
| GET `/api/v1/models/drift` | Process-local feature mean shifts after 30 URL observations |
| GET/DELETE `/api/v1/history` | Optional bearer-authenticated operator metadata listing or purge |
| DELETE `/api/v1/history/{entry_id}` | Optional authenticated deletion by UUID |

URLs are inspected as text. The API avoids DNS, page fetches and redirects for user submissions and decoded QR values. Submitted text and screenshot bytes are discarded after processing, including the request-scoped temporary file for larger multipart uploads. Server history requires explicit configuration and per-request opt-in and stores a UUID, date, modality, risk level, score and model version. Browser history is off by default. Export JSON from an analysis result.

Lean readiness requires Logistic Regression and Random Forest for SMS, email and URLs, plus English OCR. Full readiness also requires the two XGBoost models and DistilBERT. Compose starts the live workspace even when readiness is degraded, so available tools remain usable. Reports identify limited signals and any email-to-SMS fallback. The URL form uses the API's parser for HTTP(S) URLs and bare hostnames, and the screenshot form reads the configured `TRUTHLENS_MAX_IMAGE_BYTES` limit from the API.

Module probabilities use a calibrator fitted on a separate benchmark partition. Reports include held-out Brier score, expected calibration error and sample count when the manifest contains them. Candidate SHAP is opt-in to keep the normal analysis path lightweight. It explains raw model log-odds under a fixed masking reference and evaluates at most 32 coalitions.

Set `TRUTHLENS_REVIEW_THRESHOLD` and `TRUTHLENS_HIGH_THRESHOLD` in increasing order to tune the serving risk tiers. The defaults are 0.35 and 0.75. The benchmark threshold explorer only changes the displayed held-out counts. It leaves the deployed risk policy and model probabilities untouched.

### Verify

```bash
uv lock --check
uv run --locked --no-sync ruff check backend ml tests infrastructure/migrations scripts/restore_models.py
uv run --locked --no-sync mypy backend ml
uv run --locked --no-sync pytest -q
TRUTHLENS_TEST_REAL=1 uv run --locked --group full pytest -q  # with reviewed artifacts and English OCR
uv run --locked --group full python -m ml.verify              # with pinned source archives
docker compose config -q
cd frontend
npm ci
npm run lint
npm run typecheck
npm test
npm run build
```

Read the [project status](PROJECT_STATUS.md) for execution evidence and open scope, the [system design](docs/SYSTEM_DESIGN.md) for diagrams and the [learning guide](docs/LEARNING_GUIDE.md) for the implementation walkthrough. Dataset licenses and attribution are in the [dataset card](docs/DATASET_CARD.md).

## Portfolio guide

- [Machine learning pipeline](docs/ML_PIPELINE.md) and [model card](docs/MODEL_CARD.md)
- [Interview preparation](docs/INTERVIEW_PREPARATION.md)
- [Demo walkthrough](docs/DEMO_SCRIPT.md)
- [Resume, LinkedIn and interview scripts](docs/PORTFOLIO.md)
- [Benchmark results](docs/VERIFICATION.md) and [security and privacy review](docs/SECURITY_PRIVACY.md)

The [MIT License](LICENSE) applies to the original TruthLens AI source code only. Third-party dependencies, datasets, model weights, and excerpts retain their respective terms. [Attribution and redistribution notes](docs/ARTIFACT_RESTORATION.md)

# Deployment and troubleshooting

## Local database profile

Configure a local PostgreSQL password and a randomly generated history bearer token in `.env`. Run `docker compose --profile history up -d postgres`. For Alembic from the host, set `TRUTHLENS_DATABASE_URL` to `postgresql+psycopg://truthlens:<password>@127.0.0.1:5432/truthlens`, then run `alembic upgrade head`. Inside Compose use hostname `postgres` for the backend. For single-operator server history, pass both the bearer token and `X-TruthLens-History: 1` on a request. Database history is independent of the opt-in browser history setting.

If host port 5432 is in use, set `TRUTHLENS_POSTGRES_PORT` and use that port in the host connection string. The Compose backend still connects to `postgres:5432` over the internal network.

## Cloud Run

With authorized infrastructure and a reviewed artifact bundle, build the combined image locally or in the approved build service. The example expects an existing registry and a model directory under the repository root.

```bash
docker buildx build --platform linux/amd64 \
  --build-context model_artifacts=./artifacts \
  -f infrastructure/cloudrun.Dockerfile -t truthlens:reviewed --load .
docker run --rm -p 127.0.0.1:8080:8080 truthlens:reviewed
```

Check `/health`, `/ready` and a synthetic analysis before publishing an immutable image. Replace the image value in `infrastructure/cloudrun-service.yaml` with the authorized registry digest. Deploy via the organization’s release flow using that manifest. The service expects the Cloud Run `PORT` variable and serves frontend and API from one origin. Build the model bundle with the same Python and key dependency versions as the image. For a private pilot, keep access controlled through Cloud Run IAM. Put any database connection secret or bearer credential in the approved secret manager. [Cloud Run health checks](https://docs.cloud.google.com/run/docs/configuring/healthchecks)

## Troubleshooting

| Symptom | Inspect |
| --- | --- |
| Dashboard says Not evaluated | Check the artifact root, active version pointer and corresponding manifest |
| Health succeeds while readiness fails | Check the profile, missing models, and OCR status at `/api/v1/readiness`. The lean and full profiles both require the six classical models and English OCR. Full also requires the two XGBoost models and DistilBERT |
| OCR text unavailable | Check `tesseract --list-langs` or configure the documented local OCR backend |
| UCI download fails | Inspect DNS or permissions. If a publisher changes the archive, restore the byte-matched benchmark copy |
| XGBoost fails to load on Apple Silicon | Check libomp and Python architecture |
| Full-model startup exits inside OpenMP on macOS | Set the README's `DYLD_LIBRARY_PATH` so scikit-learn, XGBoost and PyTorch use the same OpenMP runtime |
| Vite cannot reach API | Confirm API port and Vite proxy target |
| Docker client cannot connect | Start an available local Docker daemon and check the active context |
| Claim remains unresolved | Check the wording, cited evidence and corpus topic coverage |
| MLflow UI unavailable | Install the full MLflow distribution to run the UI, then point it to the training tracking URI |

## Release verification

1. [Verify the reviewed bundle](ARTIFACT_RESTORATION.md), replay the benchmarks with `uv run --locked --group full python -m ml.verify`, and run the real-artifact API test before packaging. Existing release manifests are already linked to their training runs.
2. Build the Compose stack and verify liveness, readiness, loaded model inventory, OCR and the production frontend. Set `TRUTHLENS_FULL_MODELS=1` for Compose or pass `--build-arg FULL_MODELS=1` to build a combined image with transformer and XGBoost dependencies.
3. Run the browser check with Chrome installed and the service ready. The script uploads the checked-in synthetic QR image. Install Playwright with `npm install --prefix .local/browser --save-exact playwright-core@1.57.0`, then run `TRUTHLENS_PLAYWRIGHT="$PWD/.local/browser/node_modules/playwright-core" node scripts/browser-check.cjs`. Set `TRUTHLENS_BROWSER_ORIGIN=http://127.0.0.1:8080` to check Compose.
4. In an authorized environment, run hosted CI and image scanning. Use a private pilot with TLS, authenticated ingress, ingress rate limits, restricted egress, vetted secret storage and memory and CPU limits. Verify the version and OCR through readiness and exercise all workflows with synthetic inputs.
5. Promote an immutable, reviewed image digest through the approved release process. Keep a previous known-good digest and artifact version available for rollback.

The full Linux images use CPU-only PyTorch and XGBoost distributions. Both Compose profiles share the base Python dependency layer, so switching profiles can reuse the common packages. [XGBoost CPU wheel](https://pypi.org/project/xgboost-cpu/3.1.3/)

## Student portfolio shortlist

| Option | Fit for TruthLens |
| --- | --- |
| Local Compose plus a screen recording | Best default while developing. Uses existing models and English OCR, keeps data on the Mac, and incurs no hosting charge. |
| Private Cloud Run pilot | Recommended hosted option when billing is authorized. Start with the lean CPU image, minimum zero instances, maximum one, concurrency two and 2 GiB RAM. Scale-to-zero introduces cold starts. Container registry storage and network traffic can generate separate charges. [Cloud Run pricing](https://cloud.google.com/run/pricing) |
| Render Free | Suitable for a static portfolio page or recording. Its 512 MB web-service tier and idle sleep make it a poor default for the full OCR and nine-model process. The backend has no verified memory or cold-start guarantee there. [Compute plans](https://render.com/docs/compute-plans) · [Free-service limits](https://render.com/docs/free) |
| Hugging Face Spaces | Static Spaces can show a recording or documentation. CPU Basic compute has no hourly hardware fee, but creating a Docker or Gradio Space requires a paid plan under the currently published terms. [Spaces overview](https://huggingface.co/docs/hub/en/spaces-overview) |

The lean build serves six models and reads all available review-approved benchmark manifests. Include only the active manifests and approved serving artifacts in the build context. Exclude raw datasets, scripts' local outputs, and tracking databases. Keep history disabled for the pilot. The hosted startup time and memory limit remain verification targets.

### Private Cloud Run release commands

After explicit deployment approval, set the variables to an existing approved billing project, region and Artifact Registry repository. Confirm current pricing and repository retention first. These commands publish an image and update a billable service.

```bash
export PROJECT_ID='approved-project-id'
export REGION='us-central1'
export REPOSITORY='approved-artifact-repository'
export RELEASE='reviewed-release-tag'
export IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPOSITORY}/truthlens:${RELEASE}"

gcloud auth configure-docker "${REGION}-docker.pkg.dev"
docker buildx build --platform linux/amd64 --build-context model_artifacts=./artifacts \
  -f infrastructure/cloudrun.Dockerfile -t "$IMAGE" --push .
DIGEST="$(gcloud artifacts docker images describe "$IMAGE" --project "$PROJECT_ID" \
  --format 'value(image_summary.digest)')"
export DEPLOY_IMAGE="${IMAGE%:*}@${DIGEST}"
gcloud run deploy truthlens --project "$PROJECT_ID" --region "$REGION" --image "$DEPLOY_IMAGE" \
  --no-allow-unauthenticated --min-instances=0 --max-instances=1 --concurrency=2 \
  --cpu=2 --memory=2Gi --port=8080 --timeout=30 \
  --set-env-vars=TRUTHLENS_WORKERS=1,OMP_NUM_THREADS=2,OPENBLAS_NUM_THREADS=1
gcloud run services proxy truthlens --project "$PROJECT_ID" --region "$REGION" --port=18080
```

From a separate terminal, check `curl -fsS http://127.0.0.1:18080/ready`, then open `http://127.0.0.1:18080/demo` through the authenticated proxy. Grant the invoker role only to approved reviewers. Record the digest, audit the image, measure cold start and memory, and verify readiness and all intended synthetic workflows before sharing it. [Private service access](https://cloud.google.com/run/docs/authenticating/overview) · [Cloud Run CLI](https://cloud.google.com/sdk/gcloud/reference/run/deploy)

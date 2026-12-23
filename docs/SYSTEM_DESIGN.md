# System design

The React workspace and REST API use one origin through the Vite development proxy, Nginx in Compose, or the combined Cloud Run image. Training runs offline from the product request path. A versioned training directory is complete before its active pointer changes. FastAPI loads the reviewed serving bundle at startup.

```mermaid
flowchart LR
    User[Browser workspace] --> API[FastAPI]
    API --> Workers[Bounded worker pool]
    Workers --> Scam[SMS, email and URL inference]
    Workers --> Image[OpenCV and OCR]
    Workers --> Evidence[Local citation index]
    Image --> Scam
    Workers --> Risk[Risk aggregation]
    API --> History[(Optional SQL metadata)]
    Data[UCI and SpamAssassin archives] --> Training[Grouped training and calibration]
    Training --> MLflow[MLflow runs and release manifests]
    Training --> Artifacts[(Versioned artifacts)]
    Artifacts --> Scam
    Artifacts --> Metrics[Evaluation REST endpoint]
    Metrics --> User
```

```mermaid
sequenceDiagram
    actor User
    participant Web as React
    participant API as FastAPI
    participant A as Analysis worker
    User->>Web: Submit an input
    Web->>API: Validated POST
    API->>API: Enforce request size and rate budget
    API->>A: Run bounded analysis
    alt Screenshot
        A->>A: Validate format and dimensions, decode OCR and QR
    else Claim
        A->>A: Extract sentences and retrieve local citations
    end
    A-->>API: Available signals, evidence and explanations
    API-->>Web: Result with uncertainty and limitations
    Web-->>User: Review, export or retain metadata
```

## Boundaries

- Lexical URL features inspect the URL string. Embedded and QR links stay inert and size-bounded.
- Uploaded files have MIME, signature, dimension and file size checks, then a processing deadline. Multipart temporary files are closed after processing. A bounded pool keeps a timed-out native job from multiplying resource use.
- Failure responses omit raw input fields. Structured analysis events record route class, status, duration and request ID.
- Model artifacts are operator-provided deployment inputs. The loader validates version paths, hashes and an explicit skops type allowlist. The active pointer and artifact directory require trusted write access.
- Local fact-check inputs and excerpts are treated as data. The default pipeline sends neither user claims nor source text to a generative model.
- Readiness reports whether the SMS and URL defaults loaded, with per-dataset loaded model names, optional email coverage and OCR health. A running service can return explicit unavailable results during local development.
- Drift statistics summarize incoming URL feature means against training-only baselines. They are process-local, reset on restart and require at least 30 observations. Live labels are required to measure performance drift.

## Scaling and fault isolation

The in-process limiter fits a local demo or a small service. Behind the local Compose proxy, browser requests share a source address and rate bucket. A public deployment should place a shared limiter at a trusted ingress and use explicit identity for multi-user history. The API applies separate deadlines to upload reception and analysis. Keep native OCR and CPU throughput under load test, and size worker count to container CPU and memory. PostgreSQL is optional and holds metadata only. The default service needs neither a SQL server nor external search credentials.

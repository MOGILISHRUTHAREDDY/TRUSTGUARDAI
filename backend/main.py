"""TruthLens analysis API."""
import asyncio
import logging
import secrets
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, File, Header, HTTPException, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.staticfiles import StaticFiles

from backend.assessment import aggregate, indicators, language_supported
from backend.config import Settings
from backend.history import History
from backend.middleware import RequestLimits, SafeErrors, StructuredFormatter, error_response
from backend.models import Registry
from backend.schemas import Analysis, Module
from ml.features import extract_urls, normalize, parse_url

LOGGER = logging.getLogger("truthlens")
PRECAUTIONS = [
    "Verify the sender through a channel you already trust.",
    "Keep passwords, verification codes and payment details private.",
    "Use the organization’s official website or app to check the request.",
]
LEAN_MODELS = ("Logistic Regression", "Random Forest")
FULL_CANDIDATES = {"sms": ("XGBoost", "DistilBERT"), "urls": ("XGBoost",), "email": ()}


class AnalysisError(HTTPException):
    def __init__(self, status: int, code: str, message: str, headers: dict[str, str] | None = None):
        super().__init__(status, message, headers)
        self.code = code


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=12000)

    @field_validator("text")
    @classmethod
    def visible(cls, text):
        if not normalize(text):
            raise ValueError("Enter visible text.")
        return text


class Link(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    url: str = Field(min_length=1, max_length=4096)


class Monitor:
    def __init__(self):
        self.count = 0
        self.means = {}
        self.lock = threading.Lock()

    def record(self, modules):
        observations = [item["characteristics"] for item in modules if "characteristics" in item]
        with self.lock:
            for features in observations:
                self.count += 1
                for key, value in features.items():
                    old = self.means.get(key, 0)
                    self.means[key] = old + (value - old) / self.count

    def summarize(self, reference):
        with self.lock:
            drift = {key: round((value - reference[key]["mean"]) / reference[key]["std"], 3)
                     for key, value in self.means.items()
                     if key in reference and reference[key]["std"] > 0 and self.count >= 30}
            return {"sample_count": self.count, "minimum_samples": 30, "feature_mean_z_scores": drift}


def empty_module(status, modality="text"):
    return {"modality": modality, "probability": None, "version": None, "model": None,
            "status": status, "explanation": []}


def analyze_content(registry, text, extra_urls=(), dataset="sms"):
    if text and language_supported(text):
        text_module = registry.predict(dataset, text)
    else:
        text_module = empty_module("unsupported_language_or_empty")
    candidates = dict.fromkeys([*extract_urls(text), *extra_urls])
    modules = [text_module]
    for candidate in list(candidates)[:5]:
        try:
            modules.append(registry.predict("urls", candidate))
        except ValueError:
            continue
    return modules, indicators(text)


def build_result(kind, modules, flags=None, limitations=None, *, thresholds, notices=(), **extra):
    scores = [module["probability"] for module in modules if module["probability"] is not None]
    notices = list(notices)
    if (any(module["status"] == "model_unavailable" for module in modules)
            and not any(notice["code"] == "model_unavailable" for notice in notices)):
        notices.append({"code": "model_unavailable", "message": "A classifier is unavailable. "
                        "This report uses the signals that were available."})
    return {
        "id": str(uuid4()), "kind": kind, "created_at": datetime.now(timezone.utc).isoformat(),
        "risk": aggregate(scores, *thresholds), "modules": modules, "indicators": flags or [],
        "precautions": PRECAUTIONS if kind != "claim" else ["Read the cited sources in context before sharing."],
        "limitations": limitations or [], "notices": notices, **extra,
    }


def create_app(settings: Settings | None = None):
    settings = settings or Settings()
    thresholds = (settings.review_threshold, settings.high_threshold)

    def result(kind, modules, flags=None, limitations=None, **extra):
        return build_result(kind, modules, flags, limitations, thresholds=thresholds, **extra)

    @asynccontextmanager
    async def lifespan(app):
        from backend.ocr import ocr_ready

        if not LOGGER.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(StructuredFormatter())
            LOGGER.addHandler(handler)
            LOGGER.propagate = False
        LOGGER.setLevel(settings.log_level)
        app.state.registry = Registry(settings.artifacts).load()
        app.state.executor = ThreadPoolExecutor(max_workers=settings.workers, thread_name_prefix="truthlens")
        app.state.capacity = threading.BoundedSemaphore(settings.workers)
        app.state.monitor = Monitor()
        app.state.history = History(settings.database_url) if settings.database_url and settings.history_token else None
        app.state.ocr_probe = asyncio.create_task(asyncio.to_thread(ocr_ready))
        try:
            yield
        finally:
            app.state.ocr_probe.cancel()
            app.state.executor.shutdown(wait=False, cancel_futures=True)
            if app.state.history:
                app.state.history.engine.dispose()

    app = FastAPI(title="TruthLens AI", version="1.0.0", lifespan=lifespan)
    app.add_middleware(RequestLimits, image_limit=settings.max_image_bytes, request_limit=settings.request_limit,
                       timeout=settings.timeout_seconds)
    app.add_middleware(SafeErrors)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, exc):
        # FastAPI's default validation body contains the rejected user input.
        oversized = any(error["type"] == "string_too_long" for error in exc.errors())
        return error_response(422, "input_too_long" if oversized else "invalid_input",
                              "Input exceeds the field limit." if oversized else "Check the input and try again.")

    @app.exception_handler(AnalysisError)
    async def analysis_error(_request, exc: AnalysisError):
        return error_response(exc.status_code, exc.code, exc.detail, exc.headers)

    async def run(operation, *args):
        if not app.state.capacity.acquire(blocking=False):
            raise AnalysisError(503, "workers_busy", "Analysis workers are busy. Try again shortly.",
                                {"Retry-After": "2"})
        try:
            pending = app.state.executor.submit(operation, *args)
        except RuntimeError:
            app.state.capacity.release()
            raise AnalysisError(503, "service_unavailable", "Analysis service is shutting down.") from None
        pending.add_done_callback(lambda _future: app.state.capacity.release())
        try:
            return await asyncio.wait_for(asyncio.wrap_future(pending), settings.timeout_seconds)
        except TimeoutError:
            raise AnalysisError(504, "analysis_timeout", "Analysis timed out.") from None

    def authorize(authorization: str | None):
        if app.state.history is None or not settings.history_token:
            raise HTTPException(404, "Server history is disabled.")
        expected = f"Bearer {settings.history_token}".encode()
        if not secrets.compare_digest((authorization or "").encode(), expected):
            raise HTTPException(401, "History authorization required.", headers={"WWW-Authenticate": "Bearer"})

    async def finish(report, authorization=None, retain=None):
        app.state.monitor.record(report["modules"])
        if retain == "1":
            authorize(authorization)
            await run(app.state.history.write, report)
        return report

    @app.get("/health")
    @app.get("/api/v1/health")
    def health():
        return {"status": "ok"}

    def readiness_snapshot():
        registry = app.state.registry
        versions = {kind: registry.manifests[kind]["version"] if kind in registry.models else None
                    for kind in FULL_CANDIDATES}
        available = {kind: registry.available(kind) for kind in versions}
        required = {kind: [*LEAN_MODELS, *(candidates if settings.full_models else ())]
                    for kind, candidates in FULL_CANDIDATES.items()}
        missing = {kind: [model for model in names if model not in available[kind]]
                   for kind, names in required.items()}
        probe = app.state.ocr_probe
        ocr = probe.done() and not probe.cancelled() and not probe.exception() and probe.result()
        ready = ocr and not any(missing.values())
        return {"ready": bool(ready), "status": "ready" if ready else "degraded",
                "profile": "full" if settings.full_models else "lean",
                "models": versions, "available": available, "missing_models": missing,
                "ocr": bool(ocr), "ocr_status": "checking" if not probe.done() else "ready" if ocr else "unavailable",
                "email_mode": "email" if versions["email"] else "sms_fallback" if versions["sms"] else "rules_only",
                "max_image_bytes": settings.max_image_bytes}

    @app.get("/api/v1/readiness")
    async def readiness(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return readiness_snapshot()

    @app.get("/ready")
    async def readiness_probe(response: Response):
        data = await readiness(response)
        if not data["ready"]:
            response.status_code = 503
        return data

    @app.get("/api/v1/models/evaluations")
    def evaluations():
        return {"benchmarks": app.state.registry.assessments()}

    @app.get("/api/v1/models/drift")
    def drift():
        reference = app.state.registry.manifests.get("urls", {}).get("reference", {})
        return app.state.monitor.summarize(reference)

    @app.post("/api/v1/analyze/text", response_model=Analysis, response_model_exclude_unset=True)
    @app.post("/api/v1/analyze/email", response_model=Analysis, response_model_exclude_unset=True)
    async def text(message: Message, request: Request, x_truthlens_history: str | None = Header(None),
                   authorization: str | None = Header(None)):
        kind = "email" if request.url.path.endswith("/email") else "text"
        registry = app.state.registry
        dataset = "email" if kind == "email" and "email" in registry.models else "sms"
        modules, flags = await run(analyze_content, registry, message.text, (), dataset)
        limitations = (["The email model was evaluated on historical English email spam labels.",
                        "Email authentication, attachments and modern phishing campaigns are outside the benchmark."]
                       if dataset == "email" else ["The text model was evaluated on English SMS spam labels.",
                        "Email, advertisements and posts are outside the measured benchmark."])
        notices = []
        if kind == "email" and dataset == "sms" and "sms" in registry.models:
            notices.append({"code": "email_sms_fallback", "message": "The email model is unavailable. "
                            "This analysis uses the SMS spam model for eligible text."})
        elif kind == "email" and dataset not in registry.models:
            notices.append({"code": "model_unavailable", "message": "The email and SMS models are unavailable. "
                            "This analysis can still show indicators and available URL signals."})
        return await finish(result(kind, modules, flags, limitations, notices=notices,
                                   text_model_dataset=dataset if dataset in registry.models else None),
                            authorization, x_truthlens_history)

    @app.post("/api/v1/models/predict", response_model=Module, response_model_exclude_unset=True)
    async def model_prediction(dataset: Literal["sms", "email", "urls"], model: str, message: Message,
                               explain: bool = False):
        registry = app.state.registry
        if model not in registry.available(dataset):
            raise AnalysisError(404, "model_unavailable", "Model unavailable for this dataset.")
        if dataset != "urls" and not language_supported(message.text):
            return empty_module("unsupported_language_or_empty")
        try:
            return await run(registry.predict, dataset, message.text, model, explain)
        except ValueError:
            if dataset == "urls":
                raise AnalysisError(422, "invalid_url", "Enter a valid HTTP or HTTPS URL.") from None
            raise AnalysisError(422, "invalid_input", "Check the input and try again.") from None

    @app.post("/api/v1/analyze/url", response_model=Analysis, response_model_exclude_unset=True)
    async def url(link: Link, x_truthlens_history: str | None = Header(None),
                  authorization: str | None = Header(None)):
        try:
            parse_url(link.url)
        except ValueError as exc:
            raise AnalysisError(422, "invalid_url", str(exc)) from None
        module = await run(app.state.registry.predict, "urls", link.url)
        names = {"ip_address": "IP literal", "punycode": "Internationalized hostname",
                 "has_userinfo": "User information in URL", "encoded_octets": "Percent-encoded bytes",
                 "nonstandard_port": "Nonstandard port", "unknown_suffix": "Unknown public suffix"}
        flags = [{"label": name, "match": key.replace("_", " "), "source": "rule"}
                 for key, name in names.items() if module["characteristics"][key]]
        return await finish(result("url", [module], flags, [
            "The assessment uses URL characters and structure only.",
            "The URL was neither opened nor resolved.",
        ]), authorization, x_truthlens_history)

    @app.post("/api/v1/analyze/screenshot", response_model=Analysis, response_model_exclude_unset=True)
    async def screenshot(file: UploadFile = File(...), x_truthlens_history: str | None = Header(None),
                         authorization: str | None = Header(None)):
        from backend.ocr import MIME_FORMATS, OCRUnavailable, process_image

        try:
            data = await file.read(settings.max_image_bytes + 1)
            if len(data) > settings.max_image_bytes:
                raise AnalysisError(413, "input_too_large", "The screenshot exceeds the upload limit.")
            if not data:
                raise AnalysisError(422, "empty_image", "Upload a nonempty screenshot.")
            if (file.content_type or "").lower().strip() not in MIME_FORMATS:
                raise AnalysisError(415, "unsupported_image", "Use a PNG, JPEG, or WebP screenshot.")
            ocr = await run(process_image, data, file.content_type or "")
        except ValueError as exc:
            raise AnalysisError(422, "invalid_image", str(exc)) from None
        except OCRUnavailable:
            raise AnalysisError(503, "screenshot_unavailable", "Screenshot processing is unavailable.") from None
        finally:
            await file.close()
        urls = ocr.pop("urls", [])
        qr_urls = ocr.get("qr_urls", [])
        limitations = ocr.pop("limitations", [])
        engine_status = ocr.pop("engine_status")
        notices = []
        if engine_status != "available":
            notices.append({"code": "ocr_unavailable" if engine_status == "unavailable" else "ocr_failed",
                            "message": "English OCR is unavailable. QR detection still ran."
                            if engine_status == "unavailable" else "English OCR could not complete. QR detection still ran."})
        reliable = ocr["text"] and ocr["confidence"] is not None and ocr["confidence"] >= 0.45
        modules, flags = await run(analyze_content, app.state.registry, ocr["text"] if reliable else "",
                                   urls if reliable else qr_urls)
        if not reliable:
            modules[0] = empty_module("insufficient_ocr_confidence" if engine_status == "available"
                                      else notices[0]["code"])
        return await finish(result("screenshot", modules, flags, [
            "Screenshot assessment uses OCR and static URL features.", *limitations,
        ], ocr=ocr, notices=notices), authorization, x_truthlens_history)

    @app.post("/api/v1/analyze/claim", response_model=Analysis, response_model_exclude_unset=True)
    async def claim(message: Message, x_truthlens_history: str | None = Header(None),
                    authorization: str | None = Header(None)):
        from backend.evidence import verify_claim

        fact = await run(verify_claim, message.text)
        return await finish(result("claim", [], limitations=fact.pop("limitations", []), fact=fact),
                            authorization, x_truthlens_history)

    @app.get("/api/v1/history")
    async def list_history(response: Response, authorization: str | None = Header(None)):
        authorize(authorization)
        response.headers["Cache-Control"] = "no-store"
        return {"entries": await run(app.state.history.list)}

    @app.delete("/api/v1/history/{entry_id}", status_code=204)
    async def delete_history(entry_id: UUID, authorization: str | None = Header(None)):
        authorize(authorization)
        await run(app.state.history.clear, str(entry_id))

    @app.delete("/api/v1/history", status_code=204)
    async def clear_history(authorization: str | None = Header(None)):
        authorize(authorization)
        await run(app.state.history.clear, None)

    if settings.frontend_dist:
        dist = settings.frontend_dist.resolve()
        if (dist / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
        if (dist / "demo-assets").is_dir():
            app.mount("/demo-assets", StaticFiles(directory=dist / "demo-assets"), name="demo-assets")

        @app.get("/{path:path}", include_in_schema=False)
        def frontend(path: str):
            if path == "api" or path.startswith(("api/", "assets/")):
                raise HTTPException(404, "Route not found.")
            candidate = (dist / path).resolve()
            if candidate.is_relative_to(dist) and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()

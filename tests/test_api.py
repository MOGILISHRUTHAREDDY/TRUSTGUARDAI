from io import BytesIO
from pathlib import Path
from threading import Event

import numpy as np
import pytest
import skops.io as sio
from fastapi.testclient import TestClient
from PIL import Image
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sqlalchemy import create_engine

from backend.config import Settings
from backend.history import Base
from backend.main import create_app
from backend.models import Registry
from backend.ocr import OCRUnavailable
from ml.datasets import checksum
from ml.training import atomic_json, raw_scores


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(Settings(artifacts=tmp_path, request_limit=10))) as instance:
        yield instance


@pytest.fixture
def artifact_directory(tmp_path):
    version = "20261216T120000000000Z-00000000"
    model_dir = tmp_path / "sms" / version
    model_dir.mkdir(parents=True)
    texts = ["meeting agenda", "coffee today", "claim prize", "claim reward"]
    labels = np.array([0, 0, 1, 1])
    pipeline = make_pipeline(TfidfVectorizer(), LogisticRegression())
    pipeline.steps[0] = ("features", pipeline.steps[0][1])
    pipeline.steps[1] = ("classifier", pipeline.steps[1][1])
    pipeline.fit(texts, labels)
    calibrator = LogisticRegression().fit(raw_scores(pipeline, texts), labels)
    file = model_dir / "logistic-regression.skops"
    sio.dump({"pipeline": pipeline, "calibrator": calibrator}, file)
    atomic_json(model_dir / "manifest.json", {"version": version, "dataset": "sms", "models": [],
                                              "artifact_sha256": checksum(file), "serving_model": "Logistic Regression"})
    atomic_json(model_dir.parent / "active.json", {"version": version})
    return tmp_path


def test_missing_models_and_weak_language(client):
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 503
    assert client.get("/api/v1/models/evaluations").json()["benchmarks"]["sms"] is None
    response = client.post("/api/v1/analyze/text", json={"text": "Please send your OTP immediately."})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["risk"]["score"] is None
    assert response.json()["indicators"]
    assert response.json()["notices"][0]["code"] == "model_unavailable"
    unsupported = client.post("/api/v1/analyze/email", json={"text": "これは日本語のメッセージです"}).json()
    assert unsupported["kind"] == "email"
    assert unsupported["modules"][0]["status"] == "unsupported_language_or_empty"
    assert unsupported["notices"][0]["code"] == "model_unavailable"
    assert unsupported["text_model_dataset"] is None


def test_email_fallback_identifies_sms_model(artifact_directory):
    with TestClient(create_app(Settings(artifacts=artifact_directory))) as instance:
        probe = instance.get("/api/v1/readiness")
        assert probe.status_code == 200 and probe.json()["email_mode"] == "sms_fallback"
        response = instance.post("/api/v1/analyze/email", json={"text": "claim prize"})
        text = instance.post("/api/v1/analyze/text", json={"text": "claim prize"}).json()
    assert response.status_code == 200
    report = response.json()
    assert report["text_model_dataset"] == "sms"
    assert report["modules"][0] == text["modules"][0]
    assert report["notices"][0]["code"] == "email_sms_fallback"


@pytest.mark.parametrize(("full", "expected_missing_sms"), [
    (False, ["Random Forest"]),
    (True, ["Random Forest", "XGBoost", "DistilBERT"]),
])
def test_readiness_reports_missing_required_capabilities(artifact_directory, monkeypatch, full, expected_missing_sms):
    monkeypatch.setattr("backend.ocr.ocr_ready", lambda: False)
    app = create_app(Settings(artifacts=artifact_directory, full_models=full))

    async def wait_for_probe():
        await app.state.ocr_probe

    with TestClient(app) as instance:
        instance.portal.call(wait_for_probe)
        assert instance.get("/health").status_code == 200
        readiness = instance.get("/ready")
        inventory = instance.get("/api/v1/readiness")
    assert readiness.status_code == 503
    assert inventory.status_code == 200 and inventory.json() == readiness.json()
    data = inventory.json()
    assert data["profile"] == ("full" if full else "lean")
    assert not data["ready"] and data["status"] == "degraded"
    assert data["ocr_status"] == "unavailable"
    assert data["missing_models"]["sms"] == expected_missing_sms
    assert data["missing_models"]["email"] == ["Logistic Regression", "Random Forest"]


def test_input_boundaries_hide_payload(client):
    assert client.post("/api/v1/analyze/text", json={"text": "\u200b"}).status_code == 422
    response = client.post("/api/v1/analyze/text", json={"text": "secret marker" * 1200})
    assert response.status_code == 422 and "secret marker" not in response.text
    assert client.post("/api/v1/analyze/text", content=b"x" * 65537).status_code == 413
    assert client.post("/api/v1/analyze/url", json={"url": "https://bad host"}).status_code == 422


def test_serving_thresholds_change_tier_without_changing_probability(artifact_directory):
    with TestClient(create_app(Settings(artifacts=artifact_directory, review_threshold=0.01,
                                        high_threshold=0.02))) as client:
        result = client.post("/api/v1/analyze/text", json={"text": "claim prize"}).json()
    assert result["risk"]["thresholds"] == {"review": 0.01, "high": 0.02}
    assert result["risk"]["level"] == "high"
    assert result["risk"]["score"] == result["modules"][0]["probability"]


def test_serving_thresholds_must_be_ordered():
    with pytest.raises(ValueError, match="review threshold"):
        Settings(review_threshold=0.8, high_threshold=0.7)


def test_internal_error_omits_private_data(client, monkeypatch):
    def unexpected_failure(*_):
        raise RuntimeError("private example content")

    monkeypatch.setattr("backend.main.analyze_content", unexpected_failure)
    response = client.post("/api/v1/analyze/text", json={"text": "private example content"})
    assert response.status_code == 500 and "private example content" not in response.text


def test_url_scans_without_network(client, monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("A static URL scan attempted network resolution.")

    monkeypatch.setattr("socket.getaddrinfo", blocked)
    response = client.post("/api/v1/analyze/url", json={"url": "http://192.0.2.1/a%20b?x=1"})
    assert response.status_code == 200
    assert response.json()["modules"][0]["characteristics"]["ip_address"] == 1


@pytest.mark.parametrize("url", ["example.com", "https://example.com", "https://demo@example.com"])
def test_url_accepts_bare_hosts_and_inspects_user_information(client, url):
    response = client.post("/api/v1/analyze/url", json={"url": url})
    assert response.status_code == 200
    assert response.json()["modules"][0]["characteristics"]["has_userinfo"] == ("@" in url)


def test_invalid_url_returns_safe_error_code(client):
    response = client.post("/api/v1/analyze/url", json={"url": "file:///tmp/private-marker"})
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_url" and "private-marker" not in response.text


def test_screenshot_mime_and_low_quality(client):
    assert client.post("/api/v1/analyze/screenshot", files={"file": ("bad.png", b"not png", "image/png")}).status_code == 422
    data = BytesIO()
    Image.new("RGB", (250, 250), "white").save(data, format="PNG")
    response = client.post("/api/v1/analyze/screenshot", files={"file": ("blank.png", data.getvalue(), "image/png")})
    assert response.status_code == 200
    assert response.json()["risk"]["score"] is None
    assert response.json()["ocr"]["text"] == ""


def test_screenshot_reports_ocr_degradation(client, monkeypatch):
    monkeypatch.setattr("backend.ocr._engine", lambda: None)
    data = BytesIO()
    Image.new("RGB", (250, 250), "white").save(data, format="PNG")
    response = client.post("/api/v1/analyze/screenshot", files={"file": ("blank.png", data.getvalue(), "image/png")})
    assert response.status_code == 200
    assert response.json()["notices"][0]["code"] == response.json()["modules"][0]["status"] == "ocr_unavailable"


def test_upload_limit_is_reported_and_enforced(tmp_path):
    limit = 65536
    data = BytesIO()
    Image.new("RGB", (250, 250), "white").save(data, format="PNG")
    png = data.getvalue().ljust(limit, b"\0")
    with TestClient(create_app(Settings(artifacts=tmp_path, max_image_bytes=limit))) as instance:
        assert instance.get("/api/v1/readiness").json()["max_image_bytes"] == limit
        assert instance.post("/api/v1/analyze/screenshot", files={"file": ("x.png", png, "image/png")}).status_code == 200
        over = instance.post("/api/v1/analyze/screenshot", files={"file": ("x.png", png + b"0", "image/png")})
        assert over.status_code == 413 and over.json()["code"] == "input_too_large"


def test_analysis_timeout_retains_capacity_until_worker_exits(tmp_path, monkeypatch):
    release = Event()
    started = Event()

    def slow_operation(*_):
        started.set()
        release.wait(5)
        return [], []

    monkeypatch.setattr("backend.main.analyze_content", slow_operation)
    app = create_app(Settings(artifacts=tmp_path, timeout_seconds=0.2, workers=1))
    with TestClient(app) as instance:
        try:
            timed_out = instance.post("/api/v1/analyze/text", json={"text": "Meeting agenda"})
            assert started.is_set()
            assert timed_out.status_code == 504 and timed_out.json()["code"] == "analysis_timeout"
            busy = instance.post("/api/v1/analyze/text", json={"text": "Meeting agenda"})
            assert busy.status_code == 503 and busy.json()["code"] == "workers_busy"
            assert busy.headers["retry-after"] == "2"
        finally:
            release.set()


def test_screenshot_service_unavailable_has_distinct_code(client, monkeypatch):
    def unavailable(*_):
        raise OCRUnavailable("private environment details")

    monkeypatch.setattr("backend.ocr.process_image", unavailable)
    response = client.post("/api/v1/analyze/screenshot", files={"file": ("x.png", b"data", "image/png")})
    assert response.status_code == 503 and response.json()["code"] == "screenshot_unavailable"
    assert "private environment details" not in response.text


def test_claim_separate_from_risk(client):
    response = client.post("/api/v1/analyze/claim", json={"text": "A unicorn runs the municipal bus service."})
    assert response.status_code == 200
    assert response.json()["fact"]["state"] == "insufficient_evidence"
    assert response.json()["risk"]["score"] is None


def test_rate_limit_and_history_default(client):
    for _ in range(10):
        assert client.post("/api/v1/analyze/text", json={"text": "A meeting agenda"}).status_code == 200
    assert client.post("/api/v1/analyze/text", json={"text": "A meeting agenda"}).status_code == 429
    assert client.get("/api/v1/history").status_code == 404


def test_registry_load_infer_and_checksum(artifact_directory):
    registry = Registry(artifact_directory).load()
    assert set(registry.models) == {"sms"}
    assert registry.predict("sms", "claim prize")["probability"] > registry.predict("sms", "meeting agenda")["probability"]
    assert registry.predict("sms", "unseenwords")["status"] == "out_of_vocabulary"
    model = next(Path(artifact_directory).rglob("*.skops"))
    model.write_bytes(b"bad artifact")
    assert Registry(artifact_directory).load().models == {}


def test_history_is_opt_in_metadata(tmp_path):
    url = f"sqlite:///{tmp_path / 'history.sqlite3'}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    engine.dispose()
    token = "test-token-for-local-fixtures-only"
    auth = {"Authorization": f"Bearer {token}"}
    settings = Settings(artifacts=tmp_path, database_url=url, history_token=token)
    with TestClient(create_app(settings)) as instance:
        assert instance.get("/api/v1/history").status_code == 401
        instance.post("/api/v1/analyze/text", json={"text": "Sensitive one"}, headers=auth)
        assert instance.get("/api/v1/history", headers=auth).json() == {"entries": []}
        entry = instance.post("/api/v1/analyze/text", json={"text": "Sensitive two"},
                              headers={**auth, "X-TruthLens-History": "1"}).json()
        response = instance.get("/api/v1/history", headers=auth)
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["entries"][0]["id"] == entry["id"]
        assert "Sensitive" not in response.text
        assert instance.delete(f"/api/v1/history/{entry['id']}", headers=auth).status_code == 204
        assert instance.get("/api/v1/history", headers=auth).json() == {"entries": []}

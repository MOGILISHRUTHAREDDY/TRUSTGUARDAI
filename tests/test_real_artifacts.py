"""Exercise the installed models and OCR through the application lifespan."""
import asyncio
import os
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.config import Settings
from backend.main import create_app

pytestmark = pytest.mark.skipif(os.environ.get("TRUTHLENS_TEST_REAL") != "1", reason="requires local model bundles and OCR")


def test_all_real_workflows(tmp_path):
    import cv2
    import numpy as np


    # The repository does not need to carry private images or corpus records.
    image = np.full((400, 860), 255, dtype=np.uint8)
    cv2.putText(image, "Claim your prize now", (15, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.5, 0, 3)
    qr = cv2.QRCodeEncoder_create().encode("https://example.com/verify")
    qr = cv2.resize(qr, (240, 240), interpolation=cv2.INTER_NEAREST)
    image[120:360, 30:270] = qr
    content = BytesIO()
    Image.fromarray(image).save(content, format="PNG")

    url = f"sqlite:///{tmp_path / 'history.sqlite3'}"
    from sqlalchemy import create_engine

    from backend.history import Base

    engine = create_engine(url)
    Base.metadata.create_all(engine)
    engine.dispose()
    headers = {"Authorization": "Bearer integration-test-token-only", "X-TruthLens-History": "1"}
    app = create_app(Settings(database_url=url, history_token="integration-test-token-only", request_limit=60,
                              full_models=True))
    prefix = "/api/v1"
    with TestClient(app) as client:
        async def wait_for_probe():
            await app.state.ocr_probe

        client.portal.call(wait_for_probe)
        assert client.get("/health").status_code == client.get(prefix + "/health").status_code == 200
        assert client.get("/ready").status_code == 200
        readiness = client.get(prefix + "/readiness").json()
        assert readiness["ocr"] and readiness["profile"] == "full" and readiness["status"] == "ready"
        assert not any(readiness["missing_models"].values())
        assert readiness["email_mode"] == "email"
        counts = {"sms": 4, "email": 2, "urls": 3}
        benchmarks = client.get(prefix + "/models/evaluations").json()["benchmarks"]
        for dataset, expected in counts.items():
            names = readiness["available"][dataset]
            assert len(names) == len(benchmarks[dataset]["models"]) == expected
            for name in names:
                response = client.post(prefix + "/models/predict",
                                       params={"dataset": dataset, "model": name, "explain": True},
                                       json={"text": "https://example.com" if dataset == "urls" else
                                             "Claim your free prize and cash reward today."})
                assert response.status_code == 200
                assert response.headers["cache-control"] == "no-store"
                result = response.json()
                assert result["model"] == name and result["probability"] is not None and result["version"]
                assert result["benchmark_confidence"]["test_count"] == benchmarks[dataset]["split"]["test"]["count"]
                assert "SHAP" in result["explanation_method"]
                if name != "Logistic Regression":
                    assert abs(result["explanation_remainder"]) <= 0.00003
                assert result["explanation_baseline"] + sum(item["contribution"] for item in result["explanation"]) + (
                    result["explanation_remainder"]
                ) == pytest.approx(result["explanation_margin"])

        for workflow, body in {"text": {"text": "Claim your free prize today"},
                               "email": {"text": "Win a free cash prize today"},
                               "url": {"url": "https://example.com"}}.items():
            response = client.post(prefix + "/analyze/" + workflow, json=body, headers=headers)
            assert response.status_code == 200
            result = response.json()
            assert result["risk"]["score"] is not None
            module = result["modules"][0]
            if workflow == "url":
                assert "SHAP" in module["explanation_method"]
                computed = module["explanation_baseline"] + module["explanation_remainder"]
                computed += sum(item["contribution"] for item in module["explanation"])
                assert computed == pytest.approx(module["explanation_margin"])

        response = client.post(prefix + "/analyze/screenshot", files={
            "file": ("synthetic.png", content.getvalue(), "image/png")})
        ocr = response.json()["ocr"]
        assert "claim your prize" in ocr["text"].lower() and ocr["confidence"] > 0.45
        assert ocr["qr_urls"] == ["https://example.com/verify"]
        assert {item["modality"] for item in response.json()["modules"] if item["probability"] is not None} == {
            "text", "url",
        }
        for statement, verdict in (("Apollo 11 landed on the Moon in 1969.", "supported"),
                                   ("A unicorn runs the municipal bus service.", "insufficient_evidence")):
            response = client.post(prefix + "/analyze/claim", json={"text": statement})
            assert response.json()["fact"]["state"] == verdict and response.json()["risk"]["score"] is None

        assert client.get(prefix + "/models/drift").json()["sample_count"] >= 2
        history = client.get(prefix + "/history", headers=headers).json()["entries"]
        assert len(history) == 3 and "Claim your free prize" not in str(history)
        assert client.delete(prefix + "/history/" + history[0]["id"], headers=headers).status_code == 204
        assert client.delete(prefix + "/history", headers=headers).status_code == 204
        assert client.get(prefix + "/history", headers=headers).json()["entries"] == []

        registry = app.state.registry
        for dataset, model in (("email", "Random Forest"), ("urls", "XGBoost")):
            bundle = registry.candidates.pop((dataset, model))
            degraded = client.get("/ready")
            assert degraded.status_code == 503
            assert degraded.json()["missing_models"][dataset] == [model]
            assert degraded.json()["ocr"]
            registry.candidates[dataset, model] = bundle

        async def disable_ocr():
            probe = asyncio.get_running_loop().create_future()
            probe.set_result(False)
            app.state.ocr_probe = probe

        client.portal.call(disable_ocr)
        degraded = client.get("/ready")
        assert degraded.status_code == 503 and degraded.json()["ocr_status"] == "unavailable"
        assert not any(degraded.json()["missing_models"].values())

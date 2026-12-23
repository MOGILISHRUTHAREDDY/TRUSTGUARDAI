"""Render and score a fixed synthetic, inference-only challenge."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from time import sleep

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "benchmarks/synthetic.json"
DEMO_ASSETS = ROOT / "frontend/public/demo-assets"


def render(case, path):
    import cv2
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (780, 570), "#f8fafc")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 780, 78), fill="#18223a")
    draw.text((28, 20), case["heading"], fill="white", font=ImageFont.load_default(30))
    for index, line in enumerate(case["lines"]):
        draw.text((30, 111 + 53 * index), line, fill="#101828", font=ImageFont.load_default(31))
    if case.get("qr_url"):
        matrix = cv2.QRCodeEncoder_create().encode(case["qr_url"])
        image.paste(Image.fromarray(matrix).resize((240, 240), Image.Resampling.NEAREST).convert("RGB"), (37, 231))
    image.save(path, optimize=True)


def tally(counts, probability, expected):
    counts["total"] += 1
    if probability is None:
        counts["abstained"] += 1
    elif (probability >= 0.5) == bool(expected):
        counts["correct"] += 1
    else:
        counts["false_negative" if expected else "false_positive"] += 1


def evaluate(cases):
    from tempfile import TemporaryDirectory

    from fastapi.testclient import TestClient

    from backend.config import Settings
    from backend.main import create_app
    from ml.features import extract_urls

    classification = defaultdict(Counter)
    model_challenge = defaultdict(Counter)
    screenshots = []
    claim_states = Counter()
    with TestClient(create_app(Settings(request_limit=600, database_url=None, history_token=None))) as client:
        ready = client.get("/api/v1/readiness").json()
        for _ in range(20):
            if ready["ocr"]:
                break
            sleep(0.1)
            ready = client.get("/api/v1/readiness").json()
        if sum(map(len, ready["available"].values())) != 9 or not ready["ocr"]:
            raise RuntimeError("The challenge requires all nine models and English OCR.")
        for dataset, group, language, expected, value in cases["classification"]:
            route = {"sms": "text", "email": "email", "urls": "url"}[dataset]
            body = {"url" if route == "url" else "text": value}
            response = client.post(f"/api/v1/analyze/{route}", json=body)
            response.raise_for_status()
            module = response.json()["modules"][0]
            probability = module["probability"]
            key = f"{dataset}/{group}/{language}"
            tally(classification[key], probability, expected)
            if language == "en":
                for model in ready["available"][dataset]:
                    response = client.post("/api/v1/models/predict", params={"dataset": dataset, "model": model},
                                           json={"text": value})
                    response.raise_for_status()
                    score = response.json()["probability"]
                    tally(model_challenge[f"{dataset}/{model}"], score, expected)
        with TemporaryDirectory() as scratch:
            for case in cases["screenshots"]:
                path = Path(scratch) / (case["id"] + ".png")
                render(case, path)
                response = client.post("/api/v1/analyze/screenshot", files={"file": (path.name, path.read_bytes(), "image/png")})
                response.raise_for_status()
                info = response.json()
                ocr = info["ocr"]
                text = " ".join(ocr["text"].casefold().split())
                screenshots.append({"id": case["id"], "phrases_found": sum(word in text for word in case["tokens"]),
                                    "phrases_expected": len(case["tokens"]), "ocr_confidence": ocr["confidence"],
                                    "urls_found": len(extract_urls(ocr["text"])), "urls_expected": case["urls"],
                                    "qr_found": ocr["qr_count"], "qr_expected": case["qr"],
                                    "qr_payload_matches": ocr["qr_urls"] == ([case["qr_url"]] if case["qr"] else []),
                                    "highlighted_regions": sum(region["suspicious"] for region in ocr["regions"]),
                                    "scored_modules": sum(module["probability"] is not None for module in info["modules"])})
        for text, expected in cases["claims"]:
            response = client.post("/api/v1/analyze/claim", json={"text": text})
            response.raise_for_status()
            observed = response.json()["fact"]["state"]
            claim_states["total"] += 1
            claim_states["matched"] += int(observed == expected)
            if observed != expected:
                claim_states[f"expected_{expected}_got_{observed}"] += 1
    return {"default_classifiers": classification, "candidate_classifiers": model_challenge,
            "screenshots": screenshots, "curated_claims": claim_states}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render-demo", action="store_true")
    args = parser.parse_args()
    cases = json.loads(FIXTURES.read_text())
    if args.render_demo:
        DEMO_ASSETS.mkdir(parents=True, exist_ok=True)
        for case in cases["screenshots"]:
            if case["id"] != "routine":
                render(case, DEMO_ASSETS / (case["id"] + ".png"))
    else:
        print(json.dumps(evaluate(cases), indent=2))


if __name__ == "__main__":
    main()

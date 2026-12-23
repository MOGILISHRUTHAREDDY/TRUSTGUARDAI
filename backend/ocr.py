"""Offline screenshot validation, OCR, and QR decoding."""

from __future__ import annotations

import csv
import os
import shutil
import subprocess
from collections import defaultdict
from functools import lru_cache
from io import BytesIO, StringIO
from math import ceil, floor
from pathlib import Path
from statistics import fmean
from typing import Any, Literal, TypedDict

from backend.assessment import indicators
from ml.features import extract_urls, parse_url, url_features

MIME_FORMATS = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}
MAX_PIXELS = 18_000_000
MAX_SIDE = 8_192
OCR_TIMEOUT = 6
MAX_REGIONS = 100
MAX_URLS = 5


class OCRUnavailable(RuntimeError):
    """The required local image-processing libraries are unavailable."""


class Region(TypedDict):
    text: str
    box: list[int]
    confidence: float
    suspicious: bool


class Screenshot(TypedDict):
    text: str
    confidence: float | None
    width: int
    height: int
    regions: list[Region]
    qr_count: int
    qr_urls: list[str]
    urls: list[str]
    limitations: list[str]
    engine_status: Literal["available", "unavailable", "failed"]


# Coordinates from each engine refer to the preprocessed image.
OCRLine = tuple[str, tuple[float, float, float, float], float]


@lru_cache(maxsize=1)
def _vision():
    try:
        import cv2
        import numpy as np
        from PIL import Image, ImageOps, UnidentifiedImageError
    except (ImportError, OSError) as exc:
        raise OCRUnavailable("OpenCV and Pillow are required for screenshot processing.") from exc
    return cv2, np, Image, ImageOps, UnidentifiedImageError


@lru_cache(maxsize=2)
def _easy_reader(directory: str):
    import easyocr

    path = Path(directory).expanduser().resolve(strict=True)
    return easyocr.Reader(
        ["en"], gpu=False, model_storage_directory=str(path),
        user_network_directory=str(path), download_enabled=False, verbose=False,
    )


@lru_cache(maxsize=4)
def _cli_has_english(executable: str, tessdata: str | None) -> bool:
    args = [executable, "--list-langs"]
    if tessdata:
        args.extend(["--tessdata-dir", tessdata])
    try:
        output = subprocess.run(args, capture_output=True, check=True, timeout=2, text=True)
    except (OSError, subprocess.SubprocessError):
        return False
    return "eng" in output.stdout.splitlines()


@lru_cache(maxsize=2)
def _binding_has_english(tessdata: str) -> bool:
    try:
        import tesserocr

        with tesserocr.PyTessBaseAPI(path=tessdata, lang="eng"):
            return True
    except (ImportError, OSError, RuntimeError):
        return False


def _engine() -> tuple[str, Any] | None:
    easy_directory = os.environ.get("TRUTHLENS_EASYOCR_DIR")
    if easy_directory:
        try:
            return "easyocr", _easy_reader(easy_directory)
        except (ImportError, OSError, RuntimeError, ValueError):
            pass
    tessdata = os.environ.get("TESSDATA_PREFIX")
    executable = shutil.which("tesseract")
    if executable and _cli_has_english(executable, tessdata):
        return "tesseract", executable
    if tessdata and _binding_has_english(tessdata):
        return "tesserocr", tessdata
    return None


def ocr_ready() -> bool:
    """Report whether English OCR and the image preprocessor can load locally."""
    try:
        _vision()
        return _engine() is not None
    except OCRUnavailable:
        return False


def _raster(data: bytes, mime: str):
    expected = MIME_FORMATS.get(mime.lower().strip())
    if expected is None:
        raise ValueError("Use a PNG, JPEG, or WebP screenshot MIME type.")
    _, _, image, image_ops, unidentified_image = _vision()
    try:
        with image.open(BytesIO(data), formats=list(MIME_FORMATS.values())) as opened:
            if opened.format != expected:
                raise ValueError("The screenshot MIME type differs from its file signature.")
            if getattr(opened, "n_frames", 1) != 1:
                raise ValueError("Upload a single-frame screenshot.")
            width, height = opened.size
            if max(width, height) > MAX_SIDE or width * height > MAX_PIXELS:
                raise ValueError("The screenshot exceeds the supported pixel dimensions.")
            opened.verify()
        with image.open(BytesIO(data), formats=[expected]) as opened:
            oriented = image_ops.exif_transpose(opened)
            if "A" in oriented.getbands() or "transparency" in oriented.info:
                foreground = oriented.convert("RGBA")
                white = image.new("RGBA", foreground.size, "white")
                return image.alpha_composite(white, foreground).convert("L")
            return oriented.convert("L")
    except image.DecompressionBombError:
        raise ValueError("The screenshot exceeds the supported pixel dimensions.") from None
    except (unidentified_image, OSError, SyntaxError, EOFError):
        raise ValueError("The screenshot is corrupt or has an unsupported file signature.") from None


def _scale(gray, max_side: int, min_side: int = 0):
    cv2, _, _, _, _ = _vision()
    side = max(gray.shape)
    if min_side <= side <= max_side:
        return gray
    target = min(max_side, max(min_side, side))
    width = max(1, round(gray.shape[1] * target / side))
    height = max(1, round(gray.shape[0] * target / side))
    interpolation = cv2.INTER_AREA if target < side else cv2.INTER_CUBIC
    return cv2.resize(gray, (width, height), interpolation=interpolation)


def _qr_codes(gray) -> tuple[int, list[str]]:
    cv2, _, _, _, _ = _vision()
    detector = cv2.QRCodeDetector()
    try:
        _, contents, points, _ = detector.detectAndDecodeMulti(gray)
        if points is not None and len(points):
            return min(len(points), 25), list(contents[:25])
        content, points, _ = detector.detectAndDecode(gray)
        return (1, [content]) if points is not None else (0, [])
    except (cv2.error, UnicodeDecodeError):
        # OpenCV decodes text payloads as UTF-8. Detect binary QR codes too.
        try:
            _, points = detector.detectMulti(gray)
            return min(len(points), 25) if points is not None else 0, []
        except cv2.error:
            return 0, []


def _read_easy(reader, gray) -> list[OCRLine]:
    lines = []
    for polygon, text, confidence in reader.readtext(gray, detail=1):
        xs, ys = zip(*polygon, strict=True)
        lines.append((text, (min(xs), min(ys), max(xs), max(ys)), float(confidence)))
    return sorted(lines, key=lambda line: (line[1][1], line[1][0]))


def _read_cli(executable: str, gray) -> list[OCRLine]:
    cv2, _, _, _, _ = _vision()
    _, encoded = cv2.imencode(".png", gray)
    output = subprocess.run(
        [executable, "stdin", "stdout", "-l", "eng", "--psm", "11", "tsv"],
        input=encoded.tobytes(), capture_output=True, check=True, timeout=OCR_TIMEOUT,
        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
    )
    grouped = defaultdict(list)
    for row in csv.DictReader(StringIO(output.stdout.decode("utf-8", errors="replace")), delimiter="\t"):
        text = (row["text"] or "").strip()
        if not text or row["level"] != "5":
            continue
        x, y, width, height = (int(row[key]) for key in ("left", "top", "width", "height"))
        key = tuple(row[column] for column in ("page_num", "block_num", "par_num", "line_num"))
        grouped[key].append((text, (x, y, x + width, y + height), float(row["conf"]) / 100))

    lines = []
    for words in grouped.values():
        text = " ".join(word[0] for word in words)
        left, top, right, bottom = zip(*(word[1] for word in words), strict=True)
        box = min(left), min(top), max(right), max(bottom)
        lines.append((text, box, fmean(word[2] for word in words)))
    return lines


def _read_binding(tessdata: str, gray) -> list[OCRLine]:
    import tesserocr

    _, _, image, _, _ = _vision()
    with tesserocr.PyTessBaseAPI(path=tessdata, lang="eng", psm=tesserocr.PSM.SPARSE_TEXT) as api:
        api.SetImage(image.fromarray(gray))
        api.Recognize()
        iterator = api.GetIterator()
        level = tesserocr.RIL.TEXTLINE
        if iterator is None or iterator.Empty(level):
            return []
        return [
            (line.GetUTF8Text(level), line.BoundingBox(level), line.Confidence(level) / 100)
            for line in tesserocr.iterate_level(iterator, level)
            if not line.Empty(level)
        ]


def _regions(
    lines: list[OCRLine], size: tuple[int, int], processed_size: tuple[int, int],
) -> list[Region]:
    width, height = size
    x_scale, y_scale = width / processed_size[0], height / processed_size[1]
    regions: list[Region] = []
    for text, (x1, y1, x2, y2), confidence in lines[:MAX_REGIONS]:
        text = " ".join(text.split())
        if not text:
            continue
        left, top = max(0, floor(x1 * x_scale)), max(0, floor(y1 * y_scale))
        right, bottom = min(width, ceil(x2 * x_scale)), min(height, ceil(y2 * y_scale))
        if right <= left or bottom <= top:
            continue
        characteristics = (url_features(url) for url in extract_urls(text))
        unusual_url = any(
            features["has_userinfo"] or features["ip_address"] or features["punycode"]
            for features in characteristics
        )
        regions.append({
            "text": text,
            "box": [left, top, right - left, bottom - top],
            "confidence": round(max(0.0, min(1.0, confidence)), 4),
            "suspicious": bool(indicators(text) or unusual_url),
        })
    return regions


def _http_qr_payloads(decoded: list[str]) -> list[str]:
    urls = []
    for payload in decoded:
        candidate = payload.strip()
        if not candidate.lower().startswith(("https://", "http://", "www.")):
            continue
        try:
            parse_url(candidate)
        except ValueError:
            continue
        urls.append(candidate)
    return urls


def process_image(data: bytes, mime: str) -> Screenshot:
    """Analyze a screenshot locally and return box coordinates in display pixels."""
    source = _raster(data, mime)
    cv2, np, _, _, _ = _vision()
    gray = _scale(np.asarray(source), max_side=2200)
    qr_count, decoded = _qr_codes(gray)
    limitations = []
    if min(source.size) < 120:
        limitations.append("The screenshot is small, so OCR may miss text.")
    contrast = float(gray.std())
    if contrast < 12:
        limitations.append("The screenshot has low contrast.")
    elif cv2.Laplacian(gray, cv2.CV_64F).var() < 45:
        limitations.append("The screenshot appears blurry, so OCR may miss text.")
    if qr_count > sum(bool(payload) for payload in decoded):
        limitations.append("Some detected QR codes could not be decoded.")

    regions = []
    engine = _engine()
    engine_status: Literal["available", "unavailable", "failed"] = "available"
    if engine is None:
        engine_status = "unavailable"
        limitations.append("English OCR is unavailable. QR detection ran locally.")
    else:
        kind, implementation = engine
        processed = _scale(gray, max_side=1800, min_side=1050)
        if contrast < 34:
            processed = cv2.normalize(processed, None, 0, 255, cv2.NORM_MINMAX)
        processed = cv2.bilateralFilter(processed, 5, 35, 35)
        if float(np.median(processed)) < 110:
            processed = cv2.bitwise_not(processed)
        read = {"easyocr": _read_easy, "tesseract": _read_cli, "tesserocr": _read_binding}[kind]
        try:
            lines = read(implementation, processed)
            regions = _regions(lines, source.size, (processed.shape[1], processed.shape[0]))
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, cv2.error):
            engine_status = "failed"
            limitations.append("English OCR could not complete. QR detection ran locally.")
        else:
            if not regions:
                limitations.append("OCR extracted no readable English text.")
            if len(lines) > MAX_REGIONS:
                limitations.append(f"Only the first {MAX_REGIONS} OCR regions were analyzed.")
    text = "\n".join(region["text"] for region in regions)
    confidence = None
    if regions:
        characters = sum(len(region["text"]) for region in regions)
        confidence = round(sum(region["confidence"] * len(region["text"]) for region in regions) / characters, 4)
        if confidence < 0.45:
            limitations.append("OCR confidence is low. Review the extracted text against the screenshot.")
    qr_urls = list(dict.fromkeys(_http_qr_payloads(decoded)))[:MAX_URLS]
    urls = list(dict.fromkeys([*qr_urls, *extract_urls(text)]))[:MAX_URLS]
    return {
        "text": text, "confidence": confidence, "width": source.width, "height": source.height,
        "regions": regions, "qr_count": qr_count, "qr_urls": qr_urls, "urls": urls, "limitations": limitations,
        "engine_status": engine_status,
    }

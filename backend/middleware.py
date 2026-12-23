import asyncio
import json
import logging
import time
from collections import OrderedDict
from uuid import uuid4

from starlette.responses import JSONResponse

LOGGER = logging.getLogger("truthlens.requests")


def error_response(status, code, detail, headers=None):
    return JSONResponse({"code": code, "detail": detail}, status, headers=headers)


class StructuredFormatter(logging.Formatter):
    def format(self, record):
        keys = ("route", "status", "latency_ms", "request_id", "modality", "error_type")
        fields = {key: getattr(record, key) for key in keys if hasattr(record, key)}
        return json.dumps({"event": record.getMessage(), "level": record.levelname, **fields})


class SafeErrors:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = False

        async def track(message):
            nonlocal started
            started |= message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, track)
        except Exception as exc:
            LOGGER.error("request_failed", extra={"error_type": type(exc).__name__})
            if started:
                raise RuntimeError("Response stream could not be completed.") from None
            await error_response(500, "internal_error", "The analysis service encountered an error.",
                                 {"Cache-Control": "no-store"})(scope, receive, send)


class RequestLimits:
    def __init__(self, app, image_limit, request_limit, timeout):
        self.app = app
        self.image_limit = image_limit
        self.request_limit = request_limit
        self.timeout = timeout
        self.buckets = OrderedDict()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        model_prediction = path == "/api/v1/models/predict"
        if scope["method"] != "POST" or not (path.startswith("/api/v1/analyze/") or model_prediction):
            return await self.app(scope, receive, send)
        start = time.monotonic()
        request_id = uuid4().hex
        status = None

        async def respond(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", []).extend([
                    (b"x-request-id", request_id.encode()),
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                ])
            await send(message)

        try:
            address = (scope.get("client") or ("unknown",))[0]
            minute = int(start // 60)
            previous, count = self.buckets.get(address, (minute, 0))
            count = count + 1 if previous == minute else 1
            self.buckets[address] = (minute, count)
            self.buckets.move_to_end(address)
            if len(self.buckets) > 4096:
                self.buckets.popitem(last=False)
            if count > self.request_limit:
                return await error_response(429, "rate_limited", "Too many analyses. Try again in a minute.",
                                            {"Retry-After": "60"})(scope, receive, respond)
            limit = self.image_limit + 65536 if path.endswith("/screenshot") else 65536
            buffer = bytearray()
            try:
                async with asyncio.timeout(self.timeout):
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            return
                        chunk = message.get("body", b"")
                        if len(buffer) + len(chunk) > limit:
                            return await error_response(413, "input_too_large",
                                                        "Request is too large.")(scope, receive, respond)
                        buffer.extend(chunk)
                        if not message.get("more_body"):
                            break
            except TimeoutError:
                return await error_response(408, "upload_timeout", "Upload timed out.")(scope, receive, respond)
            payload = bytes(buffer)
            buffer.clear()

            async def replay():
                nonlocal payload
                if payload is None:
                    return await receive()
                body, payload = payload, None
                return {"type": "http.request", "body": body, "more_body": False}

            try:
                async with asyncio.timeout(self.timeout):
                    await self.app(scope, replay, respond)
            except TimeoutError:
                if status is None:
                    return await error_response(504, "analysis_timeout",
                                                "Analysis timed out.")(scope, receive, respond)
                raise
        finally:
            route = "model_prediction" if model_prediction else path.removeprefix("/api/v1/analyze/")
            LOGGER.info("analysis_request", extra={
                "route": route if route in {"text", "email", "url", "screenshot", "claim", "model_prediction"} else "unknown",
                "status": status or 500, "latency_ms": round((time.monotonic() - start) * 1000, 1), "request_id": request_id,
            })

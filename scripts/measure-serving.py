"""Time warmed, sequential analysis requests in the local FastAPI process."""
from statistics import median, quantiles
from time import perf_counter

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app

PAYLOADS = {
    "text": {"text": "Claim your free reward today and send your password."},
    "email": {"text": "Subject: Special offer\n\nClaim your free reward today."},
}
WARMUPS = 10
SAMPLES = 70


def main():
    started = perf_counter()
    settings = Settings(request_limit=600, database_url=None, history_token=None)
    with TestClient(create_app(settings)) as client:
        print(f"startup_ms={(perf_counter() - started) * 1000:.1f}")
        for route, payload in PAYLOADS.items():
            endpoint = "/api/v1/analyze/" + route
            for _ in range(WARMUPS):
                client.post(endpoint, json=payload).raise_for_status()
            elapsed = []
            for _ in range(SAMPLES):
                started = perf_counter()
                response = client.post(endpoint, json=payload)
                elapsed.append((perf_counter() - started) * 1000)
                response.raise_for_status()
                if response.json()["modules"][0]["probability"] is None:
                    raise RuntimeError(f"No trained model score was returned for {route}.")
            print(f"{route} p50={median(elapsed):.3f} ms p95={quantiles(elapsed, n=20)[18]:.3f} ms")


if __name__ == "__main__":
    main()

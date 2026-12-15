"""Warm single-client microbenchmark. Uses only synthetic temporary records."""
import os
import statistics
import tempfile
import time

from fastapi.testclient import TestClient
from app.main import app
from app.simulation import storage

if __name__ == "__main__":
    print("URL status median_ms p95_ms body_bytes")
    with tempfile.TemporaryDirectory() as root:
        os.environ["TATKAL_DB"] = root + "/bench.db"
        with TestClient(app) as c:
            with storage.ledger() as db:
                for i in range(1000):
                    storage.persist(
                        db,
                        dict(
                            id=str(i),
                            status="confirmed",
                            fare=400,
                            events=[{"text": "x" * 90}] * 20,
                        ),
                    )
            for url in ["/api/simulation/runs", "/api/journey", "/"]:
                headers = {"accept-encoding": "gzip"}
                r = c.get(url, headers=headers)
                if r.headers.get("etag") and url.endswith("runs"):
                    headers["if-none-match"] = r.headers["etag"]
                times = []
                for i in range(100):
                    t = time.perf_counter()
                    r = c.get(url, headers=headers)
                    times.append(1000 * (time.perf_counter() - t))
                print(
                    url,
                    r.status_code,
                    round(statistics.median(times), 3),
                    round(sorted(times)[94], 3),
                    r.headers.get("content-length", len(r.content)),
                )

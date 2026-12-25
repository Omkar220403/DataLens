"""Run with the backend venv. Generated records are written only to a temporary file."""
import json
import socket
import threading
from contextlib import contextmanager
from http.client import HTTPConnection
import os
import tempfile
import time
from pathlib import Path

import uvicorn
from fastapi.testclient import TestClient

from app.main import app
from app.services.workspace import MAX_UPLOAD, acquire

def peak():
    if os.name == "nt":
        import subprocess
        return int(subprocess.check_output(["powershell.exe","-NoProfile","-Command",
                                            f"(Get-Process -Id {os.getpid()}).PeakWorkingSet64"])) / 1024**2
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def report(label, start):
    print(f"{label}: {time.perf_counter()-start:.3f}s, peak process working set {peak():.1f} MiB", flush=True)


@contextmanager
def local_http():
    # TestClient buffers upload bodies. Stream the test upload over a real TCP socket.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", lifespan="off"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            until = time.monotonic() + 20
            while not server.started:
                if time.monotonic() > until:
                    raise RuntimeError("Local API did not start.")
                time.sleep(0.1)
            yield HTTPConnection("127.0.0.1", port, timeout=300)
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def benchmark():
    base = "/api/v1/datasets/"
    with tempfile.TemporaryDirectory() as folder, TestClient(app) as client:
        path = Path(folder) / "sales.csv"
        batch = b"".join(
            f"{i % 45 + 1},2021-01-{i % 28 + 1:02}, {i * 1.25:.2f},{i % 2},000{i},store sales transaction item\n".encode()
            for i in range(10000)
        )
        with path.open("wb") as output:
            output.write(b"Store,Date,Sales,Holiday,Code,Note\n")
            batches = (MAX_UPLOAD - output.tell()) // len(batch)
            for _ in range(batches):
                output.write(batch)
            output.write(b"1,2021-01-01,,0,missing," + b" " * (MAX_UPLOAD-output.tell()-len(b"1,2021-01-01,,0,missing,\n")) + b"\n")
        assert path.stat().st_size == MAX_UPLOAD
        print("File bytes", path.stat().st_size, "rows", batches * 10000 + 1, flush=True)
        with local_http() as http, path.open("rb") as file:
            start = time.perf_counter()
            http.request("POST", base+"import", body=file,
                         headers={"Content-Type": "text/csv", "Content-Length": str(MAX_UPLOAD)})
            response = http.getresponse()
            payload = response.read()
            assert response.status == 201, payload[:200]
            token = json.loads(payload)["dataset_id"]
            http.close()
        report("Import and preview", start)
        with acquire(token) as session:
            print("Parquet bytes", session.parquet.stat().st_size, flush=True)

        def query(action, spec=None, **kwargs):
            start = time.perf_counter()
            result = client.post(base+"query/"+action, data={"dataset_id":token, "spec":json.dumps(spec or {}), **kwargs})
            assert result.status_code == 200, result.text[:240]
            report(action, start)
            return result.json()

        assert query("upload")["rows"] == batches * 10000 + 1
        assert query("page", {"offset":10000})["preview"][0][4] == "0000"
        spec = dict(measure="Sales", group="Store", time="Date", flag="Holiday")
        for group in [None,"1","2","3"]:
            result = query("dashboard", dict(spec, selected=group))
            assert result["count"] > 0 and result["trend"]
        assert query("chart", dict(goal="compare", x="Store", y="Sales"))["available"] == 45
        cleaning = {"columns":["Code"]}
        assert query("duplicates", cleaning)["removed"] == (batches-1)*10000
        cleaned = query("upload", deduplicate=json.dumps(cleaning), rules=json.dumps({"Sales":{"method":"mean"}}))
        assert cleaned["rows"] == 10001 and cleaned["profile"][2]["missing"] == 0
        assert query("dashboard", spec)["rows"] == batches*10000+1
        from urllib.parse import urlencode

        with local_http() as http:
            start = time.perf_counter()
            http.request("POST", base + "query/export", body=urlencode({"dataset_id": token}),
                         headers={"Content-Type": "application/x-www-form-urlencoded"})
            response = http.getresponse()
            assert response.status == 200
            received = 0
            while chunk := response.read(262144):
                received += len(chunk)
            assert received == int(response.getheader("Content-Length")) > MAX_UPLOAD
            print("Export bytes", received, flush=True)
            report("Export including download", start)
            http.close()
        assert client.delete(base + "session/" + token).is_success
        assert not session.path.exists()


if __name__ == "__main__":
    benchmark()

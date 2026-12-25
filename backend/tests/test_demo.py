from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import demo
from app.services import workspace

base = "/api/v1/datasets/"
auth = ("datalens", "unit-test-password")
csv_headers = {"Content-Type": "text/csv"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, "DEMO", True)
    monkeypatch.delenv("RENDER", raising=False)
    (tmp_path / "index.html").write_text("demo")
    with TestClient(demo.create_demo(tmp_path, auth[1])) as browser:
        yield browser


def test_requires_password(tmp_path):
    with pytest.raises(RuntimeError):
        demo.create_demo(tmp_path, " ")


def test_sign_in_limit_and_recovery(client, monkeypatch):
    now = 1000
    monkeypatch.setattr(demo, "monotonic", lambda: now)
    for _ in range(5):
        assert client.get("/", auth=("datalens", "wrong")).status_code == 401
    blocked = client.get("/", auth=auth)
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == "60"
    assert client.get("/api/v1/health").status_code == 200
    now += 61
    assert client.get("/", auth=auth).text == "demo"


def test_demo_routes(client):
    assert client.get("/").status_code == 401
    assert client.post(base+"import", headers=csv_headers, content=b"x\n1").status_code == 401
    assert client.post(base+"query/page", data={"dataset_id":"invalid"}).status_code == 401
    assert client.get("/openapi.json", auth=auth).status_code == 404
    for action in ["upload", "duplicates", "chart", "dashboard", "export"]:
        assert client.post(base+action, auth=auth).status_code in {404, 405}
    assert client.post(base+"import", auth=auth, headers={"Origin":"https://other.invalid"}).status_code == 403
    assert client.post(base+"query/upload", auth=auth, content=b"x"*(demo.FORM_LIMIT+1)).status_code == 413


def test_upload_throttle_and_session_reuse(client):
    ids = []
    try:
        for i in range(3):
            result = client.post(base+"import", headers=csv_headers, auth=auth, content=b"a,b\n1,2")
            assert result.status_code == 201, result.text
            ids.append(result.json()["dataset_id"])
        assert client.post(base+"import", headers=csv_headers, auth=auth, content=b"x\n1").status_code == 429
        assert client.post(base+"query/upload", auth=auth, data={"dataset_id":ids[0]}).json()["rows"] == 1
    finally:
        for token in ids:
            client.delete(base+"session/"+token, auth=auth)


@pytest.mark.parametrize("setting,limit", [("MAX_STORED", 1), ("MAX_SESSIONS", 0)])
def test_demo_capacity_cleanup(client, monkeypatch, setting, limit):
    monkeypatch.setattr(workspace, setting, limit)
    before = set(workspace.sessions)
    paths = set(Path(workspace.ROOT.name).iterdir())
    result = client.post(base+"import", auth=auth, headers=csv_headers, content=b"a,b\n1,2")
    assert result.status_code == 507, result.text
    assert set(workspace.sessions) == before
    assert set(Path(workspace.ROOT.name).iterdir()) == paths


def test_shared_cap_across_addresses():
    limiter = demo.Window(2, 3)
    assert limiter.allow("one") and limiter.allow("one")
    assert not limiter.allow("one")
    assert limiter.allow("two")
    assert not limiter.allow("three")

def test_shared_demo_admission(client, monkeypatch):
    monkeypatch.setattr(workspace, "MAX_SESSIONS", 1)
    response = client.post(base+"import", auth=auth, headers=csv_headers, content=b"x\n1")
    assert response.status_code == 201
    token = response.json()["dataset_id"]
    try:
        assert client.post(base+"import", auth=auth, headers=csv_headers, content=b"x\n2").status_code == 507
        assert client.delete(base+"session/"+token, auth=auth).is_success
        second = client.post(base+"import", auth=auth, headers=csv_headers, content=b"x\n3")
        assert second.status_code == 201
        client.delete(base+"session/"+second.json()["dataset_id"], auth=auth)
    finally:
        client.delete(base+"session/"+token, auth=auth)


def test_demo_cross_site_and_oversize(client):
    assert client.post(base+"import", auth=auth, headers={"Sec-Fetch-Site":"cross-site"}).status_code == 403
    assert client.post(base+"import", auth=auth, headers={
        "Content-Length": str(workspace.MAX_UPLOAD + 1), "Content-Type":"text/csv",
    }, content=b"x\n1").status_code == 413
    assert client.post(base+"import", auth=auth, headers={
        "Origin":"http://testserver", "Content-Type":"text/csv",
    }, content=b"").status_code == 422

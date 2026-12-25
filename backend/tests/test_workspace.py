import csv
import json
from io import StringIO

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import workspace

base = "/api/v1/datasets/"
csv_file = b"Store,Date,Sales,Holiday,Code\n1,31-12-2020,2,0,001\n2,01-01-2021,4,1,002\n2,01-01-2021,4,1,002\n1,02-01-2021,,0,003"


def upload(client, data):
    return client.post(base+"import", content=data, headers={"Content-Type": "text/csv"})


@pytest.fixture
def saved():
    with TestClient(app) as client:
        response = upload(client, csv_file)
        assert response.status_code == 201, response.text
        token = response.json()["dataset_id"]
        try:
            yield client, token
        finally:
            client.delete(base+"session/"+token)


def query(saved, action, spec=None, **settings):
    client, token = saved
    response = client.post(base+"query/"+action, data={
        "dataset_id": token, "spec": json.dumps(spec or {}),
        **{k: json.dumps(v) for k, v in settings.items()},
    })
    assert response.status_code == 200, response.text[:200]
    return response


def test_import_once_and_remove(saved):
    client, token = saved
    with workspace.acquire(token) as dataset:
        assert dataset.parquet.read_bytes()[:4] == b"PAR1"
        assert not (dataset.path / "input.csv").exists()
    assert query(saved, "page", {"offset": 2, "limit": 1}).json()["preview"] == [["2", "01-01-2021", "4", "1", "002"]]
    result = query(saved, "upload").json()
    assert result["rows"] == 4
    assert result["profile"][1]["type"] == "Date"
    assert result["profile"][3]["binary"]
    assert result["profile"][2]["missing"] == 1
    assert client.delete(base+"session/"+token).is_success
    assert not dataset.path.exists()
    assert client.post(base+"query/page",data={"dataset_id":token}).status_code == 410


def test_edits_and_streamed_download(saved):
    plan = {"columns":["Store","Date"]}
    assert query(saved, "duplicates", plan).json()["removed"] == 1
    for method in ["mode","median","mean","custom"]:
        result = query(saved,"upload",deduplicate=plan,
                       rules={"Sales":{"method":method,"value":"7"}}).json()
        assert result["rows"] == 3
        assert result["profile"][2]["missing"] == 0
        assert result["preview"][-1][2] == {"mode":"2","median":"3.0","mean":"3.0","custom":"7"}[method]
    edits = {"deduplicate":plan,"fills":{"Sales":"3.0"}}
    data = query(saved,"dashboard",dict(edits, measure="Sales", time="Date", group="Store",flag="Holiday", selected="1")).json()
    assert data["total"] == 5 and data["rows"] == 2
    assert data["trend"] == [{"x":"2020-12","y":2},{"x":"2021-01","y":3}]
    response = query(saved, "export", edits)
    assert "attachment" in response.headers["content-disposition"]
    result = list(csv.reader(StringIO(response.content.decode("utf-8-sig"))))
    assert len(result) == 4 and result[-1][2:] == ["3.0","0","003"]
    assert query(saved,"upload").json()["rows"] == 4


@pytest.mark.parametrize("goal,x,y", [
    ("trend","Date","Sales"), ("compare","Store","Sales"), ("frequency","Store",""),
    ("relationship","Store","Sales"), ("distribution","","Sales"),
])
def test_charts(saved, goal, x, y):
    spec = dict(goal=goal,x=x,y=y,interval="month",total=True)
    result = query(saved,"chart",spec).json()
    assert result["included"] == (4 if goal=="frequency" else 3)
    assert result["points"]
    if goal=="trend":
        assert result["points"][1] == {"x":"2021-01","y":8}


def test_expiry(saved):
    client, token = saved
    with workspace.acquire(token) as session:
        session.last_used = 0
        workspace.expire()
        assert session.path.exists()
    session.last_used -= workspace.IDLE_SECONDS + 1
    workspace.expire()
    assert not session.path.exists()
    assert client.post(base+"query/upload",data={"dataset_id":token}).status_code == 410


def test_limits_and_format(monkeypatch):
    with TestClient(app) as client:
        for content in (b"", b"a,a\n1,2", b"a,b\n1", b"a\n", b"a\n\x00", b"a\n\xff"):
            assert upload(client,content).status_code == 422
        import app.routers.workspaces as router
        monkeypatch.setattr(router,"MAX_UPLOAD",4)
        assert upload(client,b"a\n123").status_code == 413
        assert client.post(base+"query/page",data={"dataset_id":"../../bad"}).status_code == 410


def test_raw_values_paging_and_compatibility():
    data = b'\xef\xbb\xbfKey,key,description,Date\n01,1,"a,b",2020-01-01\n02,2,"x\ny",2020-01-02\n03,3,NA,'
    with TestClient(app) as client:
        result = upload(client, data)
        assert result.status_code == 201
        token = result.json()["dataset_id"]
        try:
            small = client.post(base+"upload", files={"file": ("tiny.csv", data)}).json()
            current = query((client, token), "upload").json()
            assert current["profile"] == small["profile"]
            assert current["preview"] == small["preview"]
            assert current["statistics"] == small["statistics"]
            assert current["preview"][0][0] == "01"
            assert query((client, token), "page", {"offset": 20}).json()["preview"] == []
            updated = query((client, token), "upload", rules={
                "Date": {"method": "custom", "value": "2020-01-03"},
                "description": {"method": "custom", "value": "O'Brien"},
            }).json()
            assert updated["preview"][-1][-2:] == ["O'Brien", "2020-01-03"]
        finally:
            client.delete(base+"session/"+token)


def test_cancel_and_slot_release(saved):
    _, token = saved
    with workspace.acquire(token) as dataset:
        job = workspace.Query()
        with job.connect(dataset):
            job.cancel()
            with pytest.raises(InterruptedError):
                job.check()
        with pytest.raises(InterruptedError), job.connect(dataset):
            pytest.fail("A cancelled query acquired a connection.")
        with workspace.Query().connect(dataset) as db:
            assert db.execute("SELECT count(*) FROM source").fetchone()[0] == 4


def test_full_page_after_duplicate_removal(saved):
    settings = {"deduplicate": {"columns": ["Store", "Date"]}, "offset": 1, "limit": 2}
    rows = query(saved, "page", settings).json()["preview"]
    assert [row[-1] for row in rows] == ["002", "003"]
    assert rows[-1][2] is None


def test_original_file_over_legacy_limit():
    chunk = b"0007,2022-05-10," + b"x"*1024 + b"\n"
    with TestClient(app) as client:
        result = client.post(base+"import", content=iter([b"ID,Day,Text\n"] + [chunk]*11000),
                             headers={"Content-Type":"text/csv"})
        assert result.status_code == 201
        token = result.json()["dataset_id"]
        try:
            assert result.json()["rows"] == 11000
            assert len(result.json()["preview"]) == 10
            assert query((client,token), "page", {"offset":10999}).json()["preview"][0][0] == "0007"
        finally:
            client.delete(base+"session/"+token)

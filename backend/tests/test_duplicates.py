import json

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
data = b"Store,Date,Sales\n1,2020-01-01,2\n1,2020-01-01,2\n1,2020-01-01,9\n2,2020-01-01,6\n1,2020-01-02,"
keys = {"columns": ["Store", "Date"]}


def post(path, content=data, **options):
    return client.post(
        f"/api/v1/datasets/{path}",
        files={"file": ("sales.csv", content)},
        data={name: json.dumps(value) for name, value in options.items()},
    )


def test_review_exact_and_conflicts():
    exact = post("duplicates").json()
    assert exact["removed"] == 1
    assert exact["conflicts"] == 0
    review = post("duplicates", spec=keys).json()
    assert (review["rows"], review["removed"], review["conflicts"]) == (5, 2, 1)
    assert review["examples"][1] == {
        "kept": 1, "removed": 3,
        "differences": [{"column": "Sales", "first": "2", "repeat": "9"}],
    }
    assert post("upload").json()["rows"] == 5
    assert post("upload", deduplicate={}).json()["rows"] == 4


def test_clean_before_fills_and_charts():
    result = post("upload", deduplicate=keys, rules={"Sales": {"method": "mean"}}).json()
    assert result["rows"] == 3
    assert [row[2] for row in result["preview"]] == ["2", "6", "4.0"]
    assert result["statistics"][1]["mean"] == 4
    spec = {"goal": "trend", "x": "Date", "y": "Sales", "total": True,
            "deduplicate": keys, "fills": {"Sales": "4"}}
    result = post("chart", spec=spec).json()
    assert result["included"] == 3
    assert [point["y"] for point in result["points"]] == [8, 4]


@pytest.mark.parametrize("columns", [["Store", "Store"], ["unknown"]])
def test_invalid_keys(columns):
    plan = {"columns": columns}
    assert post("duplicates", spec=plan).status_code == 422
    assert post("upload", deduplicate=plan).status_code == 422


def test_exact_text_and_multiline():
    csv = b'key,value\n01,"x,y"\n1,"x,y"\n01,"x,y"\n01,"x\ny"\n01,NA\n01,'
    result = post("duplicates", csv).json()
    assert result["removed"] == 1
    assert result["rows"] == 6
    assert post("duplicates", b"a,b\n1,2\n3").status_code == 422

import json

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
sales = b"Store,Date,Sales,Holiday\n1,31-12-2020,2,0\n2,01-01-2021,4,1\n1,01-01-2021,8,1\n1,01-01-2021,8,1\n1,02-01-2021,,0"
options = dict(measure="Sales", group="Store", time="Date", flag="Holiday")


def view(data=sales, **spec):
    return client.post("/api/v1/datasets/dashboard", files={"file": ("a.csv", data)},
                       data={"spec": json.dumps(spec)})


def test_dashboard_cleaned_results():
    result = view(**options, deduplicate={"columns": []}, fills={"Sales": "6"}).json()
    assert result["rows"] == result["count"] == 4
    assert result["total"] == 20
    assert result["average"] == 5
    assert result["distinct"] == 2
    assert result["trend"] == [{"x": "2020-12", "y": 2}, {"x": "2021-01", "y": 18}]
    assert result["ranking"][0] == {"x": "1", "y": 16}
    assert result["split"] == [{"x": "0", "y": 8}, {"x": "1", "y": 12}]


def test_combined_filters_and_empty():
    result = view(**options, selected="1", status="1", start="2021-01-01",
                  end="2021-01-01", average=True, interval="week").json()
    assert result["rows"] == 2
    assert result["total"] == 16
    assert result["trend"] == [{"x": "2020-12-28", "y": 8}]
    assert result["ranking"] == [{"x": "1", "y": 8}]
    assert result["split"] == [{"x": "1", "y": 8}]
    assert result["groups"] == ["1", "2"]
    assert view(**options, start="2030-01-01").json()["rows"] == 0
    assert view(**options, start="2022-01-01", end="2020-01-01").status_code == 422


def test_counts_missing_and_text_only():
    result = view(**options).json()
    assert (result["rows"], result["count"]) == (5, 4)
    counts = view(b"city\nA\nB\nA", group="city").json()
    assert counts["ranking"][0] == {"x": "A", "y": 2}
    assert view(group="absent").status_code == 422

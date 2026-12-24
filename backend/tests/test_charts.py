import json

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def chart(csv, goal, **options):
    return client.post(
        "/api/v1/datasets/chart",
        files={"file": ("data.csv", csv.encode())},
        data={"spec": json.dumps({"goal": goal, **options})},
    )


def test_trend_orders_and_aggregates():
    data = "d,v\n12-01-2020,5\n25-12-2019,2\n12-01-2020,7\n,3"
    result = chart(data, "trend", x="d", y="v", total=True).json()
    assert result["points"] == [{"x": "25-12-2019", "y": 2}, {"x": "12-01-2020", "y": 12}]
    assert result["skipped"] == 1


def test_full_file_and_fills():
    data = "g,v\n" + "a,2\n" * 10 + "b,4\nb,"
    assert chart(data, "frequency", x="g").json()["points"][1]["y"] == 2
    result = chart(data, "compare", x="g", y="v", fills={"v": "8"}).json()
    assert result["points"] == [{"x": "b", "y": 6}, {"x": "a", "y": 2}]
    assert result["included"] == 12


def test_scatter_and_histogram():
    data = "x,y\n-1,3\n0,\n1,4"
    result = chart(data, "relationship", x="x", y="y").json()
    assert result["points"] == [{"x": -1, "y": 3}, {"x": 1, "y": 4}]
    bins = chart(data, "distribution", y="x").json()["points"]
    assert [b["y"] for b in bins] == [1, 2]
    assert chart("x\n2\n2", "distribution", y="x").json()["points"][0]["y"] == 2


@pytest.mark.parametrize("goal", ["trend", "relationship", "compare"])
def test_invalid_chart(goal):
    assert chart("a,b\nx,text", goal, x="a", y="b").status_code == 422
    assert chart("a,b\nx,1", goal, x="missing", y="b").status_code == 422


@pytest.mark.parametrize("interval,expected", [
    ("week", [("2020-12-28", 6), ("2021-01-04", 4), ("2021-03-29", 8)]),
    ("month", [("2020-12", 1), ("2021-01", 9), ("2021-04", 8)]),
    ("quarter", [("2020 Q4", 1), ("2021 Q1", 9), ("2021 Q2", 8)]),
    ("year", [("2020", 1), ("2021", 17)]),
])
def test_calendar_intervals(interval, expected):
    csv = "d,v\n2021-04-01,8\n2021-01-04,4\n2021-01-01,2\n2020-12-31,1\n2021-01-01,3"
    result = chart(csv, "trend", x="d", y="v", total=True, interval=interval).json()
    assert result["points"] == [{"x": x, "y": y} for x, y in expected]
    assert result["available"] == len(expected)


def test_period_average_weights_each_row():
    data = "d,v\n31-01-2022,9\n01-01-2022,3\n01-01-2022, "
    result = chart(data, "trend", x="d", y="v", interval="month", fills={"v": "0"}).json()
    assert result["points"] == [{"x": "2022-01", "y": 4}]
    assert chart(data, "trend", x="d", y="v", interval="decade").status_code == 422

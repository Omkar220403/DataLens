import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
url = "/api/v1/datasets/upload"


def test_upload():
    response = client.post(url, files={"file": ("sample.CSV", b'\xef\xbb\xbfkey,value\r\n1,"x,y"\n2,"a\nb"')})
    assert response.status_code == 200
    assert response.json() == {
        "rows": 2,
        "columns": 2,
        "statistics": [{
            "name": "key", "count": 2, "mean": 1.5, "median": 1.5,
            "minimum": 1, "maximum": 2, "range": 1, "std_dev": pytest.approx(0.70710678),
        }],
        "preview": [["1", "x,y"], ["2", "a\nb"]],
        "profile": [
            {"name": "key", "type": "Integer", "missing": 0, "unique": 2},
            {"name": "value", "type": "Text", "missing": 0, "unique": 2},
        ],
    }


def test_preview_preserves_cells_and_profiles_all_rows():
    data = "code,amount,note\n\n" + "".join(
        f"{i:03d},1.00,\n" for i in range(12)
    )
    result = client.post(url, files={"file": ("sales.csv", data.encode())}).json()
    assert result["preview"] == [[f"{i:03d}", "1.00", None] for i in range(10)]
    assert result["rows"] == result["profile"][0]["unique"] == 12
    assert result["profile"][2]["missing"] == 12


    assert result["statistics"][0]["mean"] == 5.5


def test_statistics_include_duplicates_and_ignore_blanks():
    data = b"sales,one,mixed,empty\n-2.5,4,1,\n1.5,,x,\n1.5,,2,\n ,,3,"
    sales, one = client.post(url, files={"file": ("sales.csv", data)}).json()["statistics"]
    assert sales["count"] == 3
    assert sales["mean"] == pytest.approx(1 / 6)
    assert sales["median"] == 1.5
    assert sales["range"] == 4
    assert one["std_dev"] is None
    assert one["range"] == 0


def test_unrepresentable_number():
    data = b"huge,val\n1e999,1\n2,1"
    result = client.post(url, files={"file": ("large.csv", data)}).json()
    assert [item["name"] for item in result["statistics"]] == ["val"]
    assert result["statistics"][0]["std_dev"] == 0


def test_invalid_row_after_preview():
    data = b"a,b\n" + b"1,2\n" * 10 + b"3\n"
    assert client.post(url, files={"file": ("bad.csv", data)}).status_code == 422


def test_profile():
    data = (b"Date,Sales,Holiday,Empty,Code,Invalid\n"
            b"05-02-2010,1.5,true,,001,31-02-2020\n"
            b"19-02-2010,2,false, ,1,abc\n"
            b"19-02-2010, ,TRUE,,001,abc")
    profile = client.post(url, files={"file": ("sales.csv", data)}).json()["profile"]
    assert [col["type"] for col in profile] == [
        "Date", "Number", "Boolean", "Empty", "Integer", "Text"
    ]
    assert [col["missing"] for col in profile] == [0, 1, 0, 3, 0, 0]
    assert [col["unique"] for col in profile] == [2, 2, 3, 0, 2, 2]


@pytest.mark.parametrize("data", [
    b"", b"a,b", b"a,a\n1,2", b"a,\n1,2", b"a,b\n1", b'a\n"oops',
    b"a\n\xff", b"a\n\x00",
])
def test_invalid_csv(data: bytes):
    assert client.post(url, files={"file": ("bad.csv", data)}).status_code == 422


def test_upload_limits():
    assert client.post(url, files={"file": ("a.txt", b"a\n1")}).status_code == 415
    large = b"x" * (10 * 1024 * 1024 + 1)
    assert client.post(url, files={"file": ("a.csv", large)}).status_code == 413


def test_null_markers_across_preview_profile_and_statistics():
    data = b"amount,label\n0,NAmerica\n NA ,a\nn/A,b\nNuLl,c\nNaN,d\n ,e\n,f\n2,g"
    result = client.post(url, files={"file": ("missing.csv", data)}).json()
    assert [row[0] for row in result["preview"]] == ["0"] + [None] * 6 + ["2"]
    assert result["preview"][0][1] == "NAmerica"
    assert result["profile"][0] == {
        "name": "amount", "type": "Integer", "missing": 6, "unique": 2,
    }
    assert result["statistics"][0]["count"] == 2
    assert result["statistics"][0]["mean"] == 1


def fill(data, rules):
    import json

    return client.post(url, files={"file": ("sample.csv", data)}, data={"rules": json.dumps(rules)})


@pytest.mark.parametrize("method,value", [
    ("mean", ""), ("median", ""), ("custom", "0.1"), ("custom", "0.5"),
    ("custom", "0.6"), ("custom", "2"), ("custom", "-1"),
])
@pytest.mark.parametrize("values", [b"0\n1", b"1.0\n1", b"0\n0"])
def test_flag_rejects_unsafe_fills(method, value, values):
    response = fill(b"flag\n" + values + b'\n""', {"flag": {"method": method, "value": value}})
    assert response.status_code == 422
    assert "0 or 1" in response.json()["detail"]


def test_fill_full_dataset():
    data = b"flag,sales,price,label,keep\n0,2,2,x,\n1,4,4,y,\n1,12,12,x,\n" + b",,,,\n" * 10
    rules = {
        "flag": {"method": "mode"}, "sales": {"method": "mean"},
        "price": {"method": "median"}, "label": {"method": "custom", "value": "Other"},
    }
    result = fill(data, rules).json()
    assert result["preview"][3] == ["1", "6.0", "4.0", "Other", None]
    assert [c["missing"] for c in result["profile"]] == [0, 0, 0, 0, 13]
    assert result["statistics"][1]["count"] == 13
    assert result["statistics"][1]["mean"] == 6
    assert result["profile"][0]["filled_with"] == "1"
    assert result["profile"][3]["unique"] == 3


def test_flag_and_empty_custom():
    data = b"flag,empty\n0,\n,"
    assert fill(data, {}).json()["profile"][0]["binary"]
    result = fill(data, {"flag": {"method": "custom", "value": "1"},
                         "empty": {"method": "custom", "value": "new"}}).json()
    assert result["preview"] == [["0", "new"], ["1", "new"]]
    assert fill(data, {"empty": {"method": "mode"}}).status_code == 422


@pytest.mark.parametrize("method,value", [
    ("custom", "0.5"), ("custom", "2"), ("mean", ""), ("median", ""), ("mode", ""),
])
def test_empty_flag_rejects_invalid_fill(method, value):
    rule = {"role": "flag", "method": method, "value": value}
    assert fill(b"flag,n\n,1\n,2", {"flag": rule}).status_code == 422


@pytest.mark.parametrize("value", ["0", "1"])
def test_empty_flag_accepts_binary_fill(value):
    rule = {"role": "flag", "method": "custom", "value": value}
    result = fill(b"flag,n\n,1\n,2", {"flag": rule}).json()
    assert result["preview"] == [[value, "1"], [value, "2"]]
    assert result["profile"][0]["binary"]


def test_role_cannot_bypass_binary_or_identifier_rules():
    data = b"flag,Store\n0,10\n1,20\n,"
    assert fill(data, {"flag": {"role": "measure", "method": "mean"}}).status_code == 422
    assert fill(data, {"Store": {"role": "identifier", "method": "median"}}).status_code == 422
    assert fill(data, {"Store": {"role": "flag", "method": "custom", "value": "1"}}).status_code == 422

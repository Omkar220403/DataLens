import csv
import json
from io import StringIO

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def export(content, **spec):
    return client.post(
        "/api/v1/datasets/export",
        files={"file": ("sales.csv", content.encode())},
        data={"spec": json.dumps(spec)},
    )


def rows(response):
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    return list(csv.reader(StringIO(response.content.decode("utf-8-sig"))))


def test_export_all_rows_and_applied_edits():
    content = "Store,Sales,Text\n" + "".join(f'{i},NA,"a,b"\n' for i in range(12))
    content += '0,8,other\n12,-2.50,"line\nbreak"'
    cleaned = rows(export(content, deduplicate={"columns": ["Store"]}, fills={"Sales": "4"}))
    assert len(cleaned) == 14
    assert cleaned[1] == ["0", "4", "a,b"]
    assert cleaned[-2] == ["11", "4", "a,b"]
    assert cleaned[-1] == ["12", "-2.50", "line\nbreak"]
    original = rows(export(content))
    assert len(original) == 15
    assert original[1][1] == "NA"


def test_spreadsheet_and_raw():
    content = "=x,name\n-0.25, @formula\n+12,=1+1"
    assert rows(export(content)) == [["'=x", "name"], ["-0.25", "' @formula"], ["+12", "'=1+1"]]
    assert rows(export(content, protect=False))[2][1] == "=1+1"


@pytest.mark.parametrize("spec", [{"fills": {"b": "1"}}, {"deduplicate": {"columns": ["bad"]}}])
def test_invalid_export(spec):
    assert export("a\n1", **spec).status_code == 422
    assert export("a,b\n1").status_code == 422

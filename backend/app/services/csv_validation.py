import csv
from collections.abc import Iterator
from io import BytesIO, TextIOWrapper

from app.services.duplicates import DuplicatePlan, retained
from app.services.imputation import NULL_MARKERS, Rule, fill_columns
from app.services.profiling import ColumnStats, DatasetProfile

MAX_BYTES = 10 * 1024 * 1024
PREVIEW_ROWS = 10



def normalize_cell(value: str) -> str | None:
    return None if value.strip().casefold() in NULL_MARKERS else value


def csv_records(content: bytes) -> Iterator[list[str]]:
    if b"\x00" in content:
        raise ValueError("Choose a text CSV without null bytes.")
    with TextIOWrapper(BytesIO(content), encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            header = [name.strip() for name in next(reader, [])]
            if not header or not all(header):
                raise ValueError("Provide a header with a name for every column.")
            if len(set(header)) != len(header):
                raise ValueError("Each column needs a unique name.")
            if len(header) > 2000:
                raise ValueError("Use at most 2,000 columns.")
            yield header
            for row in reader:
                if not row:
                    continue
                if len(row) != len(header):
                    raise ValueError(f"Check the column count at line {reader.line_num}.")
                yield row
        except UnicodeDecodeError as exc:
            raise ValueError("Save the CSV using UTF-8 encoding.") from exc
        except csv.Error as exc:
            raise ValueError(f"CSV error near line {reader.line_num}: {exc}") from exc

def validate_csv(content: bytes, rules: dict[str, Rule] | None = None,
                 deduplicate: DuplicatePlan | None = None) -> DatasetProfile:
    rules = rules or {}
    records = csv_records(content)
    if deduplicate is not None:
        records = retained(records, deduplicate)
    header = next(records)
    stats = [
        ColumnStats(name, name in rules and rules[name].method == "mode")
        for name in header
    ]
    preview: list[list[str | None]] = []
    count = 0
    for row in records:
        cells = [normalize_cell(value) for value in row]
        if len(preview) < PREVIEW_ROWS:
            preview.append(cells)
        for column, value in zip(stats, cells):
            column.add(value)
        count += 1
    if not count:
        raise ValueError("Include at least one data row below the header.")
    if rules:
        fill_columns(stats, preview, rules)
    return DatasetProfile(
        rows=count,
        columns=len(header),
        preview=preview,
        statistics=[
            summary for column in stats
            if (summary := column.statistics()) is not None
        ],
        profile=[column.summary() for column in stats],
    )

import csv
from io import BytesIO, TextIOWrapper

from pydantic import BaseModel, Field

from app.services.csv_validation import csv_records, normalize_cell
from app.services.duplicates import DuplicatePlan, retained
from app.services.profiling import NUMBER


class ExportOptions(BaseModel):
    deduplicate: DuplicatePlan | None = None
    fills: dict[str, str] = Field(default_factory=dict)
    protect: bool = True


def spreadsheet_cell(value: str) -> str:
    stripped = value.lstrip()
    if stripped.startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")) and not NUMBER.fullmatch(stripped):
        return "'" + value
    return value


def export_csv(content: bytes, options: ExportOptions) -> bytes:
    records = csv_records(content)
    if options.deduplicate is not None:
        records = retained(records, options.deduplicate)
    header = next(records)
    if options.fills.keys() - set(header):
        raise ValueError("Choose fill columns from the CSV.")
    if any(len(value) > 131072 or "\x00" in value or normalize_cell(value) is None
           for value in options.fills.values()):
        raise ValueError("Check the fill values before exporting.")
    replacements = [(header.index(name), value) for name, value in options.fills.items()]
    output = BytesIO()
    with TextIOWrapper(output, encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, quoting=csv.QUOTE_ALL)

        def write(row: list[str]) -> None:
            writer.writerow([spreadsheet_cell(v) for v in row] if options.protect else row)
            if stream.tell() > 32 * 1024 * 1024:
                raise ValueError("The exported CSV exceeds 32 MiB. Try fewer fills.")

        write(header)
        count = 0
        for count, row in enumerate(records, 1):
            for index, value in replacements:
                if normalize_cell(row[index]) is None:
                    row[index] = value
            write(row)
        if not count:
            raise ValueError("Include at least one data row below the header.")
        stream.flush()
        return output.getvalue()

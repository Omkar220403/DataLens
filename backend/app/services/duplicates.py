from collections.abc import Iterator

from hashlib import sha256

from pydantic import BaseModel, Field


class DuplicatePlan(BaseModel):
    columns: list[str] = Field(default_factory=list, max_length=2000)

    def indices(self, header: list[str]) -> list[int]:
        if len(set(self.columns)) != len(self.columns) or set(self.columns) - set(header):
            raise ValueError("Choose distinct columns from the CSV.")
        return [header.index(name) for name in self.columns or header]


class Difference(BaseModel):
    column: str
    first: str
    repeat: str


class Match(BaseModel):
    kept: int
    removed: int
    differences: list[Difference]


class Review(BaseModel):
    rows: int
    removed: int
    conflicts: int
    examples: list[Match]


def fingerprint(row: list[str], indices: list[int]) -> bytes:
    # The CSV reader rejects null bytes, so the separator cannot occur in a field.
    return sha256("\x00".join(row[i] for i in indices).encode()).digest()


def retained(records: Iterator[list[str]], plan: DuplicatePlan) -> Iterator[list[str]]:
    header = next(records)
    indices = plan.indices(header)
    yield header
    seen: set[bytes] = set()
    for row in records:
        key = fingerprint(row, indices)
        if key not in seen:
            seen.add(key)
            yield row


def review_duplicates(content: bytes, plan: DuplicatePlan) -> Review:
    from app.services.csv_validation import csv_records

    records = csv_records(content)
    header = next(records)
    indices = plan.indices(header)
    all_indices = list(range(len(header)))
    seen: dict[bytes, tuple[int, bytes]] = {}
    pairs: list[tuple[int, int]] = []
    count = conflicts = 0
    for count, row in enumerate(records, 1):
        key = fingerprint(row, indices)
        full = fingerprint(row, all_indices) if plan.columns else key
        if key in seen:
            original, previous = seen[key]
            conflicts += previous != full
            if len(pairs) < 5:
                pairs.append((original, count))
        else:
            seen[key] = (count, full)
    if not count:
        raise ValueError("Include at least one data row below the header.")
    examples = []
    if pairs:
        wanted = {index for pair in pairs for index in pair}
        records = csv_records(content)
        next(records)
        rows = {i: row for i, row in enumerate(records, 1) if i in wanted}
        for first, other in pairs:
            differences = [
                Difference(column=name, first=a[:100], repeat=b[:100])
                for name, a, b in zip(header, rows[first], rows[other]) if a != b
            ]
            examples.append(Match(kept=first, removed=other, differences=differences[:8]))
    return Review(rows=count, removed=count - len(seen), conflicts=conflicts, examples=examples)

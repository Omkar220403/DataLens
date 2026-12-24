import re
from array import array
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
from math import isfinite

from pydantic import BaseModel


from app.services.descriptive import NumericSummary, summarize


class ColumnProfile(BaseModel):
    name: str
    type: str
    missing: int
    unique: int
    binary: bool = False
    filled_with: str | None = None


class DatasetProfile(BaseModel):
    rows: int
    columns: int
    profile: list[ColumnProfile]
    preview: list[list[str | None]]
    statistics: list[NumericSummary]


INTEGER = re.compile(r"[+-]?[0-9]+")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
DATE = re.compile(r"([0-9]{2})[-/]([0-9]{2})[-/]([0-9]{4})")


def infer_type(values: set[str]) -> str:
    if not values:
        return "Empty"
    if all(value.lower() in {"true", "false"} for value in values):
        return "Boolean"
    if all(INTEGER.fullmatch(value) for value in values):
        return "Integer"
    if all(NUMBER.fullmatch(value) for value in values):
        return "Number"
    if all(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v) for v in values):
        try:
            for value in values:
                date.fromisoformat(value)
            return "Date"
        except ValueError:
            return "Text"
    # Require a consistent day/month order across the column.
    orders = {(1, 2), (2, 1)}
    for value in values:
        match = DATE.fullmatch(value)
        if not match or value[2] != value[5]:
            return "Text"
        for day, month in orders.copy():
            try:
                date(int(match[3]), int(match[month]), int(match[day]))
            except ValueError:
                orders.remove((day, month))
        if not orders:
            return "Text"
    return "Date"


class ColumnStats:
    def __init__(self, name: str, count_mode: bool = False):
        self.name = name
        self.values: set[str] = set()
        self.missing = 0
        self.filled_with: str | None = None
        self.frequencies: Counter[str] | None = Counter() if count_mode else None
        self.numbers: array | None = array("d")

    def add(self, value: str | None) -> None:
        if value is None:
            self.missing += 1
            return
        value = value.strip()
        if value:
            self.values.add(value)
            if self.frequencies is not None:
                self.frequencies[value] += 1
            if self.numbers is not None:
                if NUMBER.fullmatch(value) and isfinite(number := float(value)):
                    self.numbers.append(number)
                else:
                    self.numbers = None


    def statistics(self) -> NumericSummary | None:
        if self.numbers is None:
            return None
        return summarize(self.name, self.numbers)

    def summary(self) -> ColumnProfile:
        profile = ColumnProfile(
            name=self.name,
            type=infer_type(self.values),
            missing=self.missing,
            unique=len(self.values),
        )
        if self.filled_with is not None:
            profile.filled_with = self.filled_with
        if is_flag(self.values):
            profile.binary = True
        return profile


def is_flag(values: set[str]) -> bool:
    if not values:
        return False
    try:
        return all(NUMBER.fullmatch(v) and Decimal(v) in (0, 1) for v in values)
    except InvalidOperation:
        return False

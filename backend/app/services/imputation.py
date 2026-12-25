from decimal import Decimal
from math import isfinite
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.services.profiling import NUMBER, ColumnStats, infer_type, is_flag

NULL_MARKERS = {"", "na", "n/a", "null", "nan"}


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["measure", "identifier", "category", "flag", "date", "ignore"] | None = None
    method: Literal["mean", "median", "mode", "custom"]
    value: str = Field(default="", max_length=1024)


def replacement(column: ColumnStats, rule: Rule) -> str:
    return choose_fill(
        rule, infer_type(column.values), is_flag(column.values), column.statistics(),
        column.frequencies.most_common(1)[0][0] if column.frequencies else None,
        column.values,
    )


def choose_fill(rule: Rule, kind: str, flag: bool, summary, mode: str | None,
                date_values: set[str]) -> str:
    if rule.role == "flag":
        if kind != "Empty" and not flag:
            raise ValueError("A flag can contain only 0 or 1.")
        flag = True
    if rule.role == "ignore":
        raise ValueError("Keep ignored columns unchanged.")
    if rule.method in {"mean", "median"}:
        if flag:
            raise ValueError("Use 0 or 1 for a binary flag.")
        if rule.role not in {None, "measure"}:
            raise ValueError("Mean and median require a measurement.")
        if summary is None:
            raise ValueError("Choose a numeric column with available statistics.")
        return str(summary.mean if rule.method == "mean" else summary.median)
    if rule.method == "mode":
        if mode is None:
            raise ValueError("No populated values to count.")
        value = mode
        return str(int(Decimal(value))) if flag else value

    value = rule.value.strip()
    if value.casefold() in NULL_MARKERS:
        raise ValueError("Enter a non-missing value.")
    if flag and value not in {"0", "1"}:
        raise ValueError("Use 0 or 1 for a binary flag.")
    if kind in {"Integer", "Number"}:
        if not NUMBER.fullmatch(value) or not isfinite(float(value)):
            raise ValueError("Enter a finite number.")
    if kind in {"Boolean", "Date"} and infer_type(date_values | {value}) != kind:
        raise ValueError(f"Enter a compatible {kind} value.")
    return value


def fill_columns(stats: list[ColumnStats], preview: list[list[str | None]],
                 rules: dict[str, Rule]) -> None:
    if rules.keys() - {column.name for column in stats}:
        raise ValueError("Unknown column in fill request.")
    for index, column in enumerate(stats):
        if column.name not in rules:
            continue
        if not column.missing:
            raise ValueError(f"{column.name} has no missing cells.")
        try:
            value = replacement(column, rules[column.name])
        except ValueError as exc:
            raise ValueError(f"{column.name}: {exc}") from exc
        count = column.missing
        column.filled_with = value
        column.missing = 0
        column.values.add(value)
        if column.numbers is not None:
            if NUMBER.fullmatch(value) and isfinite(number := float(value)):
                column.numbers.extend([number] * count)
            else:
                column.numbers = None
        for row in preview:
            if row[index] is None:
                row[index] = value

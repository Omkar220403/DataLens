from array import array
from math import isfinite
from statistics import mean, median, stdev

from pydantic import BaseModel


class NumericSummary(BaseModel):
    name: str
    count: int
    mean: float
    median: float
    minimum: float
    maximum: float
    range: float
    std_dev: float | None


def summarize(name: str, values: array) -> NumericSummary | None:
    if not values:
        return None
    low, high = min(values), max(values)
    if not isfinite(high - low):
        return None
    middle = median(values)
    if not isfinite(middle):
        # Averaging two large central values can overflow during addition.
        ordered = sorted(values)
        mid = len(values) // 2
        middle = mean(ordered[mid - 1:mid + 1])
    return NumericSummary(
        name=name,
        count=len(values),
        mean=mean(values),
        median=middle,
        minimum=low,
        maximum=high,
        range=high - low,
        std_dev=stdev(values) if len(values) > 1 else None,
    )

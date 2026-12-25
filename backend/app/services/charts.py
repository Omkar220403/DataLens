from array import array
from collections import defaultdict
from datetime import date, timedelta
from math import fsum, isfinite
from random import Random
from statistics import mean
from typing import Literal

from pydantic import BaseModel

from app.services.csv_validation import csv_records, normalize_cell
from app.services.duplicates import DuplicatePlan, retained
from app.services.profiling import DATE, NUMBER

MAX_POINTS = 2000


Interval = Literal["day", "week", "month", "quarter", "year"]


class ChartRequest(BaseModel):
    deduplicate: DuplicatePlan | None = None
    interval: Interval = "day"
    goal: Literal["trend", "compare", "frequency", "relationship", "distribution"]
    x: str = ""
    y: str = ""
    total: bool = False
    fills: dict[str, str] = {}


class Point(BaseModel):
    x: str | float
    y: float


class ChartData(BaseModel):
    points: list[Point]
    included: int
    skipped: int
    available: int


def number(value: str) -> float:
    if not NUMBER.fullmatch(value) or not isfinite(result := float(value)):
        raise ValueError("Choose a measurement with finite numeric values.")
    return result


def period_label(day: date, interval: Interval) -> str:
    if interval == "week":
        return (day - timedelta(days=day.weekday())).isoformat()
    if interval == "month":
        return day.isoformat()[:7]
    if interval == "quarter":
        return f"{day.year:04d} Q{(day.month - 1) // 3 + 1}"
    if interval == "year":
        return f"{day.year:04d}"
    return day.isoformat()


def parse_dates(values: set[str]) -> dict[str, date]:
    # Use one date order for the entire column, preferring day-first for ties.
    for day, month in [(1, 2), (2, 1)]:
        def parse(value: str) -> date:
            match = DATE.fullmatch(value)
            if match:
                return date(int(match[3]), int(match[month]), int(match[day]))
            return date.fromisoformat(value)
        try:
            dates = {key: parse(key) for key in values}
        except ValueError:
            continue
        break
    else:
        raise ValueError("Choose a consistent date column.")

    return dates


def time_groups(groups: dict[str, array], interval: Interval) -> dict[str, array]:
    dates = parse_dates(set(groups))
    if interval == "day":
        return {key: groups[key] for key in sorted(groups, key=dates.get)}
    periods: dict[str, array] = defaultdict(lambda: array("d"))
    for key, day in dates.items():
        periods[period_label(day, interval)].extend(groups[key])
    return dict(sorted(periods.items()))


def histogram(values: array) -> list[Point]:
    low, high = min(values), max(values)
    if low == high:
        return [Point(x=str(low), y=len(values))]
    bins = min(20, max(2, round(len(values) ** 0.5)))
    width = high - low
    if not isfinite(width) or width / bins == 0:
        raise ValueError("Choose a column with a representable numeric range.")
    counts = [0] * bins
    for value in values:
        counts[min(bins - 1, int((value - low) / width * bins))] += 1
    edges = [low + width * (i / bins) for i in range(bins)] + [high]
    return [
        Point(x=f"[{edges[i]:.8g}, {edges[i + 1]:.8g}{']' if i == bins - 1 else ')'}", y=count)
        for i, count in enumerate(counts)
    ]


def chart_data(content: bytes, request: ChartRequest) -> ChartData:
    records = csv_records(content)
    if request.deduplicate is not None:
        records = retained(records, request.deduplicate)
    header = next(records)
    goal = request.goal
    names = ([request.y] if goal == "distribution" else
             [request.x] if goal == "frequency" else [request.x, request.y])
    if len(set(names)) != len(names) or not set(names).issubset(header):
        raise ValueError("Select distinct columns from the CSV.")
    indices = [header.index(name) for name in names]
    groups: dict[str, array] = defaultdict(lambda: array("d"))
    values = array("d")
    points: list[Point] = []
    rng = Random(42)
    included = skipped = 0
    for row in records:
        cells = [normalize_cell(row[i]) or request.fills.get(name)
                 for i, name in zip(indices, names)]
        if not all(cells):
            skipped += 1
            continue
        included += 1
        first = cells[0].strip()
        if goal == "distribution":
            values.append(number(first))
        elif goal == "relationship":
            point = Point(x=number(first), y=number(cells[1].strip()))
            # Reservoir sampling gives every eligible pair the same inclusion probability.
            if included <= MAX_POINTS:
                points.append(point)
            elif (slot := rng.randrange(included)) < MAX_POINTS:
                points[slot] = point
        else:
            groups[first].append(1 if goal == "frequency" else number(cells[1].strip()))

    if goal == "trend":
        groups = time_groups(groups, request.interval)
    available = len(groups)
    if goal == "distribution" and values:
        points = histogram(values)
        available = len(points)
    elif goal == "relationship":
        available = included
    elif goal == "trend" and available > MAX_POINTS:
        raise ValueError("Choose a coarser time interval to display at most 2,000 periods.")
    elif groups:
        def aggregate(key: str) -> float:
            if goal == "frequency":
                return len(groups[key])
            try:
                return fsum(groups[key]) if request.total else mean(groups[key])
            except OverflowError as exc:
                raise ValueError("The sum is too large. Try average.") from exc

        if goal == "trend":
            points = [Point(x=k, y=aggregate(k)) for k in groups]
        else:
            from heapq import nlargest
            limit = 10 if available > 30 else available
            top = nlargest(limit, ((aggregate(k), k) for k in groups), key=lambda item: item[0])
            points = [Point(x=k, y=v) for v, k in top]
    return ChartData(points=points, included=included, skipped=skipped, available=available)

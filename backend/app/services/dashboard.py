from array import array
from collections import defaultdict
from datetime import date
from heapq import nlargest
from math import fsum
from statistics import mean

from pydantic import BaseModel, Field

from app.services.charts import Interval, Point, number, parse_dates, period_label
from app.services.csv_validation import csv_records, normalize_cell
from app.services.duplicates import DuplicatePlan, retained


class DashboardRequest(BaseModel):
    measure: str = ""
    group: str = ""
    flag: str = ""
    time: str = ""
    start: date | None = None
    end: date | None = None
    selected: str | None = None
    status: str | None = None
    interval: Interval = "month"
    average: bool = False
    fills: dict[str, str] = Field(default_factory=dict)
    deduplicate: DuplicatePlan | None = None


class DashboardData(BaseModel):
    rows: int
    count: int
    total: float
    average: float | None
    distinct: int
    groups: list[str]
    flags: list[str]
    trend: list[Point]
    ranking: list[Point]
    split: list[Point]
    ranked: int
    group_count: int
    flag_count: int


def dashboard(content: bytes, spec: DashboardRequest) -> DashboardData:
    def data_rows():
        records = csv_records(content)
        return retained(records, spec.deduplicate) if spec.deduplicate is not None else records

    records = data_rows()
    header = next(records)
    names = [name for name in (spec.measure, spec.group, spec.time, spec.flag) if name]
    if len(set(names)) != len(names) or set(names) - set(header):
        raise ValueError("Choose distinct columns in the dashboard.")
    if spec.start and spec.end and spec.start > spec.end:
        raise ValueError("Choose a start date on or before the end date.")
    positions = {name: header.index(name) for name in names}

    def cell(row: list[str], name: str) -> str | None:
        if not name:
            return None
        value = normalize_cell(row[positions[name]]) or spec.fills.get(name)
        return value.strip() if value else None

    dates: dict[str, date] = {}
    if spec.time:
        # Infer date order from the whole retained column before applying any filters.
        dates = parse_dates({v for row in records if (v := cell(row, spec.time))})
        records = data_rows()
        next(records)

    options: set[str] = set()
    flags: set[str] = set()
    distinct: set[str] = set()
    measures = array("d")
    trend = defaultdict(lambda: array("d"))
    ranking = defaultdict(lambda: array("d"))
    split = defaultdict(lambda: array("d"))
    rows = 0
    for row in records:
        group = cell(row, spec.group)
        flag = cell(row, spec.flag)
        day = dates.get(cell(row, spec.time))
        if group is not None:
            options.add(group)
        if flag is not None:
            flags.add(flag)
        if spec.selected is not None and group != spec.selected:
            continue
        if spec.status is not None and flag != spec.status:
            continue
        if spec.start and (day is None or day < spec.start):
            continue
        if spec.end and (day is None or day > spec.end):
            continue
        rows += 1
        if group is not None:
            distinct.add(group)
        raw = cell(row, spec.measure)
        if spec.measure and raw is None:
            continue
        value = number(raw) if raw else 1.0
        measures.append(value)
        if day:
            trend[period_label(day, spec.interval)].append(value)
        if group is not None:
            ranking[group].append(value)
        if flag is not None:
            split[flag].append(value)

    def metric(values: array) -> float:
        return mean(values) if spec.measure and spec.average else fsum(values)

    try:
        top = nlargest(10, ((key, metric(values)) for key, values in ranking.items()),
                       key=lambda pair: pair[1])
        if len(trend) > 2000:
            raise ValueError("Choose a wider time interval or a shorter date range.")
        return DashboardData(
            rows=rows, count=len(measures), total=fsum(measures),
            average=mean(measures) if measures else None, distinct=len(distinct),
            groups=sorted(options)[:500], flags=sorted(flags)[:500],
            trend=[Point(x=k, y=metric(trend[k])) for k in sorted(trend)],
            ranking=[Point(x=k, y=v) for k, v in top],
            split=[Point(x=k, y=metric(split[k])) for k in sorted(split)[:10]],
            ranked=len(ranking), group_count=len(options), flag_count=len(flags),
        )
    except OverflowError as exc:
        raise ValueError("Choose a measurement with a smaller total.") from exc

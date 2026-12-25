"""Column-projected SQL for the chart and linked dashboard views."""

from math import isfinite

from app.services.charts import MAX_POINTS, ChartData, ChartRequest, Point
from app.services.dashboard import DashboardData, DashboardRequest
from app.services.workspace import cell, column, prepare


def expression(header, name, fills):
    if not name:
        return "NULL::VARCHAR"
    return f"trim({cell(column(header, name), fills.get(name))})"


def date_expression(db, sql):
    for fmt in ["['%Y-%m-%d','%d-%m-%Y','%d/%m/%Y']", "['%Y-%m-%d','%m-%d-%Y','%m/%d/%Y']"]:
        parsed = f"try_strptime({sql}, {fmt})::DATE"
        if not db.execute(f"SELECT 1 FROM records WHERE {sql} IS NOT NULL AND {parsed} IS NULL LIMIT 1").fetchone():
            return parsed
    raise ValueError("Choose a consistent date column.")


def period(key, interval):
    # Interval is validated against the chart model's literal choices.
    if interval == "quarter":
        return f"strftime({key},'%Y') || ' Q' || quarter({key})::VARCHAR"
    fmt = {"year": "%Y", "month": "%Y-%m", "week": "%Y-%m-%d", "day": "%Y-%m-%d"}[interval]
    return f"strftime(date_trunc('{interval}', {key}),'{fmt}')"


def points(db, sql):
    result = []
    for key, value in db.execute(sql).fetchall():
        if not isfinite(value):
            raise ValueError("Choose a smaller range or try an average.")
        result.append(Point(x=key, y=value))
    return result


def chart(db, header, spec: ChartRequest):
    prepare(db, header, spec.deduplicate)
    goal = spec.goal
    x = expression(header, spec.x, spec.fills) if goal != "distribution" else "1"
    y = expression(header, spec.y, spec.fills) if goal != "frequency" else "1"
    if x == y or x.startswith("NULL") or y.startswith("NULL"):
        raise ValueError("Choose distinct columns from the file.")
    if goal == "trend":
        x = date_expression(db, x)
    if goal == "relationship":
        x = f"cast({x} AS DOUBLE)"
    db.execute(f"CREATE VIEW pairs AS SELECT {x} AS a, cast({y} AS DOUBLE) AS b FROM records")
    db.execute("CREATE VIEW valid AS SELECT * FROM pairs WHERE a IS NOT NULL AND b IS NOT NULL")
    rows, count = db.execute("SELECT count(*), count(*) FILTER (WHERE a IS NOT NULL AND b IS NOT NULL) FROM pairs").fetchone()
    output = []
    available = 0
    if count and goal == "relationship":
        available = count
        output = points(db, f"SELECT a,b FROM valid USING SAMPLE reservoir({MAX_POINTS} ROWS) REPEATABLE(42)")
    elif count and goal == "distribution":
        low, high = db.execute("SELECT min(b), max(b) FROM valid").fetchone()
        width = high - low
        if low == high:
            output = [Point(x=str(low), y=count)]
        else:
            bins = min(20, max(2, round(count ** 0.5)))
            if not isfinite(width) or not width / bins:
                raise ValueError("Choose a smaller numeric range.")
            counts = dict(db.execute(
                "SELECT least(?,floor((b-?)/?*?)::INT), count(*) FROM valid GROUP BY 1",
                [bins - 1, low, width, bins]).fetchall())
            edges = [low + width * (i / bins) for i in range(bins)] + [high]
            for i in range(bins):
                closing = "]" if i == bins - 1 else ")"
                output.append(Point(x=f"[{edges[i]:.8g}, {edges[i+1]:.8g}{closing}", y=counts.get(i, 0)))
        available = len(output)
    elif count:
        metric = "count(*)" if goal == "frequency" else "fsum(b)" if spec.total else "avg(b)"
        key = period("a", spec.interval) if goal == "trend" else "a"
        db.execute(f"CREATE VIEW grouped AS SELECT {key} AS k, {metric} AS v FROM valid GROUP BY 1")
        available = db.execute("SELECT count(*) FROM grouped").fetchone()[0]
        if goal == "trend":
            if available > MAX_POINTS:
                raise ValueError("Choose a wider interval for at most 2,000 periods.")
            output = points(db, "SELECT * FROM grouped ORDER BY k")
        else:
            limit = 10 if available > 30 else 30
            output = points(db, f"SELECT * FROM grouped ORDER BY v DESC,k LIMIT {limit}")
    return ChartData(points=output, included=count, skipped=rows-count, available=available)


def dashboard_query(db, header, spec: DashboardRequest):
    prepare(db, header, spec.deduplicate)
    names = [name for name in [spec.time, spec.group, spec.flag, spec.measure] if name]
    if len(set(names)) != len(names):
        raise ValueError("Choose distinct dashboard fields.")
    if spec.start and spec.end and spec.start > spec.end:
        raise ValueError("Choose a start date before or equal to the end date.")

    def field(name):
        return expression(header, name, spec.fills)

    day = date_expression(db, field(spec.time)) if spec.time else "NULL::DATE"
    metric = f"cast({field(spec.measure)} AS DOUBLE)" if spec.measure else "1.0::DOUBLE"
    db.execute(f"""CREATE VIEW projected AS SELECT {day} AS d, {metric} AS m,
                   {field(spec.group)} AS g, {field(spec.flag)} AS f FROM records""")
    conditions, args = [], []
    for condition, value in [("g=?", spec.selected), ("f=?", spec.status),
                             ("d>=?", spec.start), ("d<=?", spec.end)]:
        if value is not None:
            conditions.append(condition)
            args.append(value)
    db.execute("CREATE TEMP TABLE filtered AS SELECT * FROM projected WHERE " +
               (" AND ".join(conditions) or "true"), args)
    rows, count, total, average, distinct = db.execute("""
        SELECT count(*),count(m),coalesce(fsum(m),0),avg(m),count(distinct g) FROM filtered
    """).fetchone()
    if not isfinite(total) or not isfinite(average or 0):
        raise ValueError("Select a smaller range for your measurement.")

    def options(key):
        result = db.execute(f"""SELECT {key},count(*) OVER () FROM
            (SELECT DISTINCT {key} FROM projected WHERE {key} IS NOT NULL)
            ORDER BY 1 LIMIT 500""").fetchall()
        return [row[0] for row in result], result[0][1] if result else 0

    groups, group_count = options("g") if spec.group else ([], 0)
    flags, flag_count = options("f") if spec.flag else ([], 0)
    aggregate = "avg(m)" if spec.average and spec.measure else "fsum(m)"

    def breakdown(key, order, limit):
        return points(db, f"""SELECT {key}, {aggregate} FROM filtered
                   WHERE m IS NOT NULL AND {key} IS NOT NULL GROUP BY 1
                   ORDER BY {order} LIMIT {limit}""")

    trend = breakdown(period("d", spec.interval), "1", 2001) if spec.time else []
    if len(trend) > 2000:
        raise ValueError("Use a coarser time interval or a shorter date range.")
    ranked = db.execute("SELECT count(distinct g) FROM filtered WHERE m IS NOT NULL").fetchone()[0]
    return DashboardData(
        rows=rows, count=count, total=total, average=average, distinct=distinct,
        groups=groups, flags=flags, trend=trend, ranked=ranked,
        ranking=breakdown("g", "2 DESC,1", 10) if spec.group else [],
        split=breakdown("f", "1", 10) if spec.flag else [],
        group_count=group_count, flag_count=flag_count,
    )

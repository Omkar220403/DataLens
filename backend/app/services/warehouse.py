"""Bounded result sets for profiling, duplicate review and file downloads."""

import csv
from math import isfinite
from pathlib import Path

from app.services.descriptive import NumericSummary
from app.services.duplicates import DuplicatePlan, Review
from app.services.export import ExportOptions, spreadsheet_cell
from app.services.imputation import Rule, choose_fill
from app.services.profiling import ColumnProfile, DatasetProfile, NUMBER
from app.services.workspace import MAX_EXPORT, Query, cell, page, prepare, quote

ISO = "%Y-%m-%d"
DAY_FIRST = ["%d-%m-%Y", "%d/%m/%Y"]
MONTH_FIRST = ["%m-%d-%Y", "%m/%d/%Y"]


def describe(db, key, name, fill=None):
    value = cell(key, fill)
    check = rf"""
        WITH col AS (SELECT trim({value}, E' \t\r\n') AS v FROM records)
        SELECT count(*) - count(v), count(distinct v),
          bool_and(lower(v) IN ('true','false')),
          bool_and(regexp_full_match(v,'[+-]?[0-9]+')),
          bool_and(regexp_full_match(v,?)),
          bool_and(regexp_full_match(v,'[+-]?(0+(\.0*)?|0*1(\.0*)?|\.0+)([Ee][+-]?0+)?')),
          bool_and(CASE WHEN length(v) = 10 AND substr(v,5,1) = '-' THEN try_strptime(v, '%Y-%m-%d') IS NOT NULL ELSE v IS NULL END),
          bool_and(CASE WHEN length(v) = 10 AND substr(v,3,1) IN ('-','/') THEN try_strptime(v, ['%d-%m-%Y','%d/%m/%Y']) IS NOT NULL ELSE v IS NULL END),
          bool_and(CASE WHEN length(v) = 10 AND substr(v,3,1) IN ('-','/') THEN try_strptime(v, ['%m-%d-%Y','%m/%d/%Y']) IS NOT NULL ELSE v IS NULL END)
        FROM col"""
    missing, unique, boolean, integer, numeric, binary, iso, dmy, mdy = db.execute(
        check, [NUMBER.pattern]).fetchone()
    kind = ("Empty" if not unique else "Boolean" if boolean else "Integer" if integer
            else "Number" if numeric else "Date" if iso or dmy or mdy else "Text")
    profile = ColumnProfile(name=name, type=kind, missing=missing, unique=unique)
    if binary:
        profile.binary = True
    if fill is not None:
        profile.filled_with = fill
    summary = None
    if numeric:
        n, avg, middle, low, high, sd = db.execute(f"""
            SELECT count(v), favg(v), median(v), min(v), max(v), stddev_samp(v)
            FROM (SELECT try_cast({value} AS DOUBLE) AS v FROM records)
        """).fetchone()
        if n and all(isfinite(v) for v in (avg, middle, low, high, high-low, sd or 0)):
            summary = NumericSummary(name=name, count=n, mean=avg, median=middle,
                                     minimum=low, maximum=high, range=high-low, std_dev=sd)
    return profile, summary


def profile_data(db, header, job: Query, rules: dict[str, Rule], plan=None):
    prepare(db, header, plan)
    if set(rules) - set(header):
        raise ValueError("Unknown column in fill request.")
    count = db.execute("SELECT count(*) FROM records").fetchone()[0]
    if not count:
        raise ValueError("Include at least one data row below the header.")
    profiles, statistics, fills = [], [], {}
    for index, name in enumerate(header):
        job.check()
        key = f"c{index}"
        profile, summary = describe(db, key, name)
        if name in rules:
            if not profile.missing:
                raise ValueError(f"{name} has no missing cells.")
            rule = rules[name]
            mode = None
            dates = set()
            if rule.method == "mode":
                row = db.execute(f"""SELECT trim({cell(key, None)}) AS v FROM records
                     WHERE v IS NOT NULL GROUP BY v ORDER BY count(*) DESC, min(rid) LIMIT 1""").fetchone()
                mode = row[0] if row else None
            if profile.type == "Date" and rule.method == "custom":
                # Only a witness for each incompatible date order is needed.
                for formats in ([ISO], DAY_FIRST, MONTH_FIRST):
                    sample = db.execute(f"""
                        SELECT trim({cell(key, None)}) AS v FROM records
                        WHERE v IS NOT NULL AND try_strptime(v, ?) IS NULL LIMIT 1
                    """, [formats]).fetchone()
                    if sample:
                        dates.add(sample[0])
                if not dates:
                    dates.add(db.execute(f"SELECT min(trim({cell(key, None)})) FROM records").fetchone()[0])
            try:
                fill = choose_fill(rule, profile.type, profile.binary, summary, mode, dates)
            except ValueError as exc:
                raise ValueError(f"{name}: {exc}") from exc
            fills[name] = fill
            profile, summary = describe(db, key, name, fill)
        profiles.append(profile)
        if summary:
            statistics.append(summary)
    return DatasetProfile(rows=count, columns=len(header), profile=profiles,
                          statistics=statistics, preview=page(db, header, fills))


def duplicates(db, header, plan: DuplicatePlan) -> Review:
    keys = ",".join(f"c{i}" for i in plan.indices(header))
    db.execute(f"""CREATE TEMP TABLE matches AS
        SELECT rid, min(rid) OVER (PARTITION BY {keys}) AS kept FROM source""")
    count, removed = db.execute("SELECT count(*), countif(rid != kept) FROM matches").fetchone()
    conflicts = 0
    if plan.columns and removed:
        different = " OR ".join(f"a.c{i} != b.c{i}" for i in range(len(header)))
        conflicts = db.execute(f"""SELECT count(*) FROM matches m JOIN source a ON m.kept=a.rid
                                    JOIN source b ON m.rid=b.rid
                                    WHERE m.rid != m.kept AND ({different})""").fetchone()[0]
    examples = []
    pairs = db.execute("SELECT kept,rid FROM matches WHERE kept != rid ORDER BY rid LIMIT 5").fetchall()
    for kept, removed_id in pairs:
        first, repeat = db.execute(
            "SELECT * EXCLUDE(rid) FROM source WHERE rid IN (?,?) ORDER BY rid",
            [kept, removed_id]).fetchall()
        diffs = [dict(column=name, first=a[:100], repeat=b[:100])
                 for name, a, b in zip(header, first, repeat) if a != b]
        examples.append(dict(kept=kept, removed=removed_id, differences=diffs[:8]))
    return Review(rows=count, removed=removed, conflicts=conflicts, examples=examples)


def write_export(db, header, options: ExportOptions, path: Path, job: Query):
    prepare(db, header, options.deduplicate)
    if set(options.fills) - set(header):
        raise ValueError("Unknown fill column.")
    fields = []
    for i, name in enumerate(header):
        key = f"c{i}"
        if name in options.fills:
            value = options.fills[name]
            if len(value) > 131072:
                raise ValueError("Fill value too long.")
            key = f"CASE WHEN {cell(key, None)} IS NULL THEN {quote(value)} ELSE {key} END"
        fields.append(key)
    db.execute(f"SELECT {','.join(fields)} FROM records ORDER BY rid")
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
        def write(row):
            writer.writerow([spreadsheet_cell(v) for v in row] if options.protect else row)
        write(header)
        while batch := db.fetchmany(max(1, 4096 // len(header))):
            job.check()
            for row in batch:
                write(row)
            if stream.tell() > MAX_EXPORT:
                raise ValueError(f"This export exceeds {MAX_EXPORT // 1024**2} MiB. Choose shorter fill values.")

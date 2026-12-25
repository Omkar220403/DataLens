import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { RotateCcw } from "lucide-react";
import type { Dataset } from "@/components/csv-upload";
import type { Role } from "@/lib/recommendations";

type Point = { x: string; y: number };
type Summary = {
  rows: number;
  count: number;
  total: number;
  average: number | null;
  distinct: number;
  groups: string[];
  flags: string[];
  trend: Point[];
  ranking: Point[];
  split: Point[];
  ranked: number;
  group_count: number;
  flag_count: number;
};
type Props = {
  datasetId: string;
  dataset: Dataset;
  roles: Map<string, Role>;
  columns?: string[];
};

const format = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });
const compact = new Intl.NumberFormat(undefined, { notation: "compact", maximumSignificantDigits: 4 });
const control = "mt-1 block w-full min-w-0 rounded-md border border-slate-300 bg-white p-2 text-sm font-normal focus-visible:outline-teal-700";
const panel = "min-w-0 rounded-xl border border-slate-200 bg-white p-4";
const filters = { selected: "", status: "", start: "", end: "" };

function Choice({ label, value, options, onChange, empty }: {
  label: string; value: string; options: string[]; onChange: (value: string) => void; empty?: string;
}) {
  return (
    <label className="min-w-0 wrap-anywhere">{label}
      <select className={control} value={value} onChange={(event) => onChange(event.target.value)}>
        {empty && <option value="">{empty}</option>}
        {value && !options.includes(value) && <option value={value}>{value}</option>}
        {options.map((item) => <option key={item} value={item}>{item}</option>)}
      </select>
    </label>
  );
}

function Ranking({ title, points, select, selected, color }: {
  title: string; points: Point[]; select: (key: string) => void; selected: string; color: string;
}) {
  const min = Math.min(0, ...points.map((p) => p.y));
  const max = Math.max(0, ...points.map((p) => p.y));
  const scale = max - min || 1;
  return (
    <section className={panel}>
      <h4 className="mb-3 font-semibold wrap-anywhere">{title}</h4>
      {!points.length && <p className="text-sm text-slate-500">No populated groups in this selection.</p>}
      {points.map(({ x, y }) => (
        <button key={x} type="button" title={x + " · " + y} aria-pressed={x === selected}
          onClick={() => select(selected === x ? "" : x)}
          className="grid w-full cursor-pointer grid-cols-[minmax(0,1fr)_2fr_auto] items-center gap-3 rounded-md px-2 py-2 text-left text-sm hover:bg-slate-50 focus-visible:outline-teal-700 aria-pressed:bg-teal-50">
          <span className="truncate">{x}</span>
          <span className="relative h-3 overflow-hidden rounded-sm bg-slate-100">
            <span className={color + " absolute inset-y-0 rounded-sm"} style={{
              left: ((Math.min(y, 0) - min) / scale * 100) + "%",
              width: (Math.abs(y) / scale * 100) + "%",
            }} />
          </span>
          <span className="font-medium tabular-nums">{compact.format(y)}</span>
        </button>
      ))}
    </section>
  );
}

export function Dashboard({ datasetId, dataset, roles, columns }: Props) {
  const fields = dataset.profile.filter((column) => column.unique > 0);
  const names = (...types: Role[]) => fields.filter((c) => types.includes(roles.get(c.name)!)).map((c) => c.name);
  const measures = names("measure");
  const groups = names("identifier", "category");
  const dates = names("date");
  const flags = names("flag");
  const [measure, setMeasure] = useState(measures.find((n) => /sales|revenue/i.test(n)) ?? measures[0] ?? "");
  const [group, setGroup] = useState(groups.find((n) => /^store$/i.test(n)) ?? groups[0] ?? "");
  const [time, setTime] = useState(dates[0] ?? "");
  const [flag, setFlag] = useState(flags.find((n) => /holiday/i.test(n)) ?? flags[0] ?? "");
  const [interval, setInterval] = useState("month");
  const [average, setAverage] = useState(false);
  const [filter, setFilter] = useState(filters);
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<{ spec: string; data?: Summary; error?: string } | null>(null);
  const active = [measure, group, time, flag];
  const spec = JSON.stringify({
    measure, group, time, flag, interval, average,
    selected: filter.selected || null, status: filter.status || null,
    start: filter.start || null, end: filter.end || null,
    deduplicate: columns ? { columns } : undefined,
    fills: Object.fromEntries(fields.filter((c) => active.includes(c.name) && c.filled_with != null)
      .map((c) => [c.name, c.filled_with])),
  });
  const current = result?.spec === spec ? result : null;
  const data = current?.data;
  const metric = measure ? (average ? "Average " : "Total ") + measure : "Rows";

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      const body = new FormData();
      body.append("dataset_id", datasetId);
      body.append("spec", spec);
      try {
        const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/datasets/query/dashboard`, {
          method: "POST", body, signal: AbortSignal.any([controller.signal, AbortSignal.timeout(180000)]),
        });
        const value = await response.json();
        if (!controller.signal.aborted) {
          setResult(response.ok ? { spec, data: value } : { spec, error: value.detail });
        }
      } catch {
        if (!controller.signal.aborted) setResult({ spec, error: "Dashboard unavailable. Check your API connection." });
      }
    }
    const timer = setTimeout(load, 200);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [datasetId, spec, attempt]);

  function change(key: keyof typeof filters, value: string) {
    setFilter((prev) => ({ ...prev, [key]: value }));
  }

  const cards = [
    ["Rows in view", data?.rows.toLocaleString()],
    ...(measure ? [["Total " + measure, data?.count ? format.format(data.total) : "—"],
      ["Average " + measure, data?.average == null ? "—" : format.format(data.average)]] : []),
    ...(group ? [["Distinct " + group, data?.distinct.toLocaleString()]] : []),
  ];

  return (
    <section aria-label="Interactive dashboard" className="mt-8 border-t border-slate-200 pt-6 text-left">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-xl font-semibold">Interactive dashboard</h3>
          <p className="mt-1 text-sm text-slate-600">Filters update this dashboard only. Select a bar to filter, then select it again to clear.</p>
        </div>
        <button className="flex items-center gap-2 rounded-lg border px-3 py-2 text-sm hover:bg-slate-50"
          onClick={() => setFilter(filters)}><RotateCcw size={15} />Reset filters</button>
      </div>
      <div className="mt-5 grid gap-3 rounded-xl bg-slate-50 p-4 text-sm font-medium sm:grid-cols-2 lg:grid-cols-4">
        {measures.length > 0 && <Choice label="Metric" options={measures} value={measure} onChange={setMeasure} empty="Row count" />}
        {group && <Choice label={group} value={filter.selected} options={data?.groups ?? [filter.selected].filter(Boolean)}
          onChange={(v) => change("selected", v)} empty="All groups" />}
        {flag && <Choice label={flag} value={filter.status} options={data?.flags ?? [filter.status].filter(Boolean)}
          onChange={(v) => change("status", v)} empty="All values" />}
        {time && (["start", "end"] as const).map((key) => (
          <label key={key} className="min-w-0">{key === "start" ? "From" : "Through"}
            <input type="date" className={control} value={filter[key]} onChange={(event) => change(key, event.target.value)} />
          </label>
        ))}
      </div>
      {data && (data.group_count > 500 || data.flag_count > 500) && (
        <p className="mt-2 text-xs text-slate-600">Each filter lists the first 500 distinct values. All matching groups contribute to totals.</p>
      )}
      <details className="my-3 text-sm">
        <summary className="cursor-pointer font-medium text-teal-800">Customize dashboard</summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {groups.length > 0 && <Choice label="Group column" options={groups} value={group}
            onChange={(v) => { setGroup(v); change("selected", ""); }} />}
          {flags.length > 0 && <Choice label="Flag column" options={flags} value={flag}
            onChange={(v) => { setFlag(v); change("status", ""); }} />}
          {dates.length > 0 && <Choice label="Time column" options={dates} value={time}
            onChange={(v) => { setTime(v); setFilter({ ...filter, start: "", end: "" }); }} />}
          {measure && <Choice label="Chart aggregation" options={["Sum", "Average"]} value={average ? "Average" : "Sum"}
            onChange={(v) => setAverage(v === "Average")} />}
        </div>
      </details>
      {!current && <p role="status" className="py-6 text-sm text-teal-800">Updating dashboard...</p>}
      {current?.error && time && <Choice label="Time interval" options={["day", "week", "month", "quarter", "year"]} value={interval} onChange={setInterval} />}
      {current?.error && <p role="alert" className="py-3 text-red-700">{current.error}
        <button className="ml-2 underline" onClick={() => { setResult(null); setAttempt(attempt + 1); }}>Retry</button></p>}
      {data && (
        <>
          <p role="status" className="mb-3 text-sm text-slate-600">
            {data.rows.toLocaleString()} of {dataset.rows.toLocaleString()} rows match
            {measure && ` · ${data.count.toLocaleString()} with a measurement`}
          </p>
          {data.rows > 0 && measure && !data.count && <p className="mb-3 text-sm text-amber-900">The selected measurement is missing in every matching row.</p>}
          {!data.rows ? <p className="rounded-lg bg-amber-50 p-4">No matching rows. Adjust or reset the filters.</p> : (
            <>
              <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                {cards.map(([name, value]) => (
                  <div key={name} className="rounded-lg border border-teal-100 bg-teal-50 p-4 wrap-anywhere">
                    <dt className="text-xs font-medium text-teal-900">{name}</dt>
                    <dd className="mt-2 text-xl font-semibold tracking-tight text-teal-950 tabular-nums">{value}</dd>
                  </div>
                ))}
              </dl>
              <div className="mt-4 grid gap-4 lg:grid-cols-2">
                {time && (
                  <section className={panel + " lg:col-span-2"}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h4 className="font-semibold wrap-anywhere">{metric} by {time}</h4>
                      <select className="rounded-md border p-2 text-sm" aria-label="Dashboard interval"
                        value={interval} onChange={(event) => setInterval(event.target.value)}>
                        {["day", "week", "month", "quarter", "year"].map((unit) => (
                          <option key={unit} value={unit}>{unit[0].toUpperCase() + unit.slice(1)}</option>
                        ))}
                      </select>
                    </div>
                    {data.trend.length ? (
                      <div className="mt-4 h-64 text-xs">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={data.trend}>
                            <CartesianGrid vertical={false} stroke="#e2e8f0" />
                            <XAxis dataKey="x" minTickGap={22} tickLine={false} />
                            <YAxis width={64} tickFormatter={(v) => compact.format(v)} domain={["auto", "auto"]} axisLine={false} tickLine={false} />
                            <Tooltip formatter={(v) => typeof v === "number" ? format.format(v) : String(v)} />
                            <Line dataKey="y" name={metric} stroke="#0f766e" strokeWidth={2.5} dot={data.trend.length < 25} isAnimationActive={false} />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    ) : <p className="mt-3 text-sm">No complete dates and values.</p>}
                  </section>
                )}
                {group && <Ranking title={metric + " by " + group + (data.ranked > 10 ? " · Top 10" : "")}
                  points={data.ranking} color="bg-teal-600" selected={filter.selected} select={(v) => change("selected", v)} />}
                {flag && <Ranking title={metric + " by " + flag + (data.flags.length > 10 ? " · First 10" : "")} points={data.split}
                  color="bg-indigo-500" selected={filter.status} select={(v) => change("status", v)} />}
              </div>
              {!group && !time && !flag && <p className="mt-3 text-sm">Choose a date, category, identifier or flag in Column profile to add breakdowns.</p>}
            </>
          )}
        </>
      )}
    </section>
  );
}

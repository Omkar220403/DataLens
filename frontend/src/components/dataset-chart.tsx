import { Button } from "@/components/ui/button";
import { downloadChart } from "@/lib/download-chart";
import { useEffect, useRef, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer,
  Scatter, ScatterChart, Tooltip, XAxis, YAxis,
} from "recharts";

type ChartData = {
  points: { x: string | number; y: number }[];
  included: number;
  skipped: number;
  available: number;
};

type Props = {
  datasetId: string;
  spec: string;
  goal: string;
  horizontal: string;
  vertical: string;
  title: string;
};

const compact = new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 2 });
const precise = new Intl.NumberFormat(undefined, { maximumSignificantDigits: 12 });

function tick(value: string | number) {
  if (typeof value === "number") return compact.format(value);
  return value.length > 15 ? value.slice(0, 14) + "…" : value;
}

export function DatasetChart({ datasetId, spec, goal, horizontal, vertical, title }: Props) {
  const figure = useRef<HTMLElement>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [data, setData] = useState<ChartData | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      const body = new FormData();
      body.append("dataset_id", datasetId);
      body.append("spec", spec);
      try {
        const response = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL}/datasets/query/chart`,
          { method: "POST", body, signal: AbortSignal.any([controller.signal, AbortSignal.timeout(180000)]) },
        );
        const result = await response.json();
        if (controller.signal.aborted) return;
        if (response.ok) setData(result);
        else setError(typeof result.detail === "string" ? result.detail : "Check your chart settings.");
      } catch {
        if (!controller.signal.aborted) setError("Could not load chart. Check your API connection.");
      }
    }
    const timer = setTimeout(load, 200);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [datasetId, spec, attempt]);

  if (error) return (
    <p role="alert" className="mt-4 text-sm text-red-700">
      {error} <button className="underline" onClick={() => {
        setError("");
        setAttempt(attempt + 1);
      }}>Retry</button>
    </p>
  );
  if (!data) return <p role="status" className="mt-4 text-sm text-slate-600">Preparing chart...</p>;
  if (!data.points.length) return <p role="status" className="mt-4">No rows have values for all selected columns.</p>;

  const scatter = goal === "relationship";
  const axes = (
    <>
      <CartesianGrid vertical={false} stroke="#e2e8f0" />
      <XAxis dataKey="x" name={horizontal} type={scatter ? "number" : "category"}
        domain={scatter ? ["auto", "auto"] : undefined} tickFormatter={tick}
        tickLine={false} minTickGap={22} tickMargin={10} height={42} />
      <YAxis dataKey="y" name={vertical} tickFormatter={tick} tickLine={false} axisLine={false}
        domain={scatter || goal === "trend" ? ["auto", "auto"] : [0, "auto"]} width={64} />
      <Tooltip formatter={(value) => typeof value === "number" ? precise.format(value) : String(value)}
        contentStyle={{ maxWidth: 260, overflowWrap: "anywhere" }} />
    </>
  );

  return (
    <figure ref={figure} className="mt-4 min-w-0 rounded-xl border border-slate-200 bg-white p-3 sm:p-5">
      <figcaption className="mb-4 flex flex-wrap items-center justify-between gap-3 text-sm font-medium text-slate-700 wrap-anywhere">
        {title}
        <Button variant="outline" disabled={saving} onClick={async () => {
          if (!figure.current) return;
          setSaving(true);
          setSaveError("");
          try {
            await downloadChart(figure.current, title, horizontal);
          } catch {
            setSaveError("Could not save the chart. Wait for it to render and try again.");
          } finally {
            setSaving(false);
          }
        }}>{saving ? "Saving..." : "Download PNG"}</Button>
      </figcaption>
      <p role="alert" className="text-sm text-red-700 empty:hidden">{saveError}</p>
      <div className="h-80 w-full text-xs text-slate-600">
        <ResponsiveContainer width="100%" height="100%">
          {scatter ? (
            <ScatterChart>
              {axes}
              <Scatter data={data.points} fill="#0f766e" fillOpacity={0.55} isAnimationActive={false} />
            </ScatterChart>
          ) : goal === "trend" ? (
            <LineChart data={data.points}>
              {axes}
              <Line dataKey="y" name={vertical} stroke="#0f766e" strokeWidth={2.5}
                dot={data.points.length <= 30} isAnimationActive={false} />
            </LineChart>
          ) : (
            <BarChart data={data.points} barCategoryGap={goal === "distribution" ? 1 : "14%"}>
              {axes}
              <Bar dataKey="y" name={vertical} fill="#0f766e" maxBarSize={84} radius={[3, 3, 0, 0]} isAnimationActive={false} />
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
      <p className="text-center text-xs text-slate-600 wrap-anywhere">{horizontal}</p>
      <p className="mt-4 text-xs text-slate-600">
        {data.included.toLocaleString()} rows included · {data.skipped.toLocaleString()} skipped for missing values.
        {data.available > data.points.length && (scatter
          ? ` Showing a sample of ${data.points.length.toLocaleString()} pairs.`
          : ` Showing the top ${data.points.length} of ${data.available.toLocaleString()} groups.`)}
      </p>
    </figure>
  );
}

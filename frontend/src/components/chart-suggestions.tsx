import { DatasetChart } from "@/components/dataset-chart";
import { useState } from "react";
import { recommend, type ColumnProfile, type Role } from "@/lib/recommendations";

const periods = { day: "Day", week: "Week", month: "Month", quarter: "Quarter", year: "Year" };
type Period = keyof typeof periods;

const control = "mt-1 block w-full min-w-0 rounded-md border border-slate-300 bg-white p-2 text-sm font-normal focus-visible:outline-teal-700";

type Props = { deduplicate?: string[]; datasetId: string; profile: ColumnProfile[]; roles: Map<string, Role> };

export function ChartSuggestions({ deduplicate, datasetId, profile, roles }: Props) {
  const [goal, setGoal] = useState("");
  const [measure, setMeasure] = useState("");
  const [group, setGroup] = useState("");
  const [period, setPeriod] = useState<Period>("day");
  const [aggregation, setAggregation] = useState("");
  const populated = profile.filter((column) => column.unique > 0);
  const measures = populated.filter((c) => roles.get(c.name) === "measure");
  const dates = populated.filter((c) => roles.get(c.name) === "date" && c.unique > 1);
  const groups = populated.filter((c) => {
    const role = roles.get(c.name);
    return (role === "category" || role === "identifier" || role === "flag") && c.unique > 1;
  });
  const goals = [
    { id: "trend", label: "Change over time", enabled: measures.length && dates.length },
    { id: "compare", label: "Compare groups", enabled: measures.length && groups.length },
    { id: "distribution", label: "Distribution", enabled: measures.length },
    { id: "relationship", label: "Relationship", enabled: measures.length > 1 },
    { id: "frequency", label: "Group sizes", enabled: groups.length },
  ].filter((option) => option.enabled);
  const active = goals.find((option) => option.id === goal)?.id ?? goals[0]?.id;
  const y = measures.find((c) => c.name === measure)?.name ??
    measures.find((c) => /sales|revenue/i.test(c.name))?.name ?? measures[0]?.name ?? "";
  const choices = active === "trend" ? dates : active === "relationship"
    ? measures.filter((c) => c.name !== y) : groups;
  const x = choices.find((c) => c.name === group) ?? choices[0];
  const aggregate = active === "compare" || active === "trend";
  const total = (aggregation || (active === "trend" && /sales|revenue/i.test(y) ? "sum" : "average")) === "sum";
  const suggestion = recommend(active, x?.name, y, total);

  const horizontal = active === "distribution" ? y : x?.name;
  const vertical = active === "frequency" || active === "distribution" ? "Row count" :
    aggregate ? `${total ? "Total" : "Average"} ${y}` : y;
  const axis = active === "trend" ? periods[period] : horizontal;
  const title = active === "trend" ? `${vertical} by ${axis}` : suggestion.axes;
  const selected = [horizontal, active === "frequency" ? "" : y];
  const fills = Object.fromEntries(profile
    .filter((column) => selected.includes(column.name) && column.filled_with != null)
    .map((column) => [column.name, column.filled_with]));
  const spec = JSON.stringify({
    deduplicate: deduplicate ? { columns: deduplicate } : undefined,
    interval: active === "trend" ? period : undefined,
    goal: active, x: active === "distribution" ? "" : horizontal,
    y: active === "frequency" ? "" : y, total: aggregate && total, fills,
  });

  return (
    <section className="mt-8 border-t border-slate-200 pt-6 text-left">
      <h3 className="text-lg font-semibold">Interactive charts</h3>
      {!active ? (
        <p className="mt-2 text-sm text-slate-600">Choose a populated measurement or a group with multiple values in the column profile.</p>
      ) : (
        <>
          <div className="mt-4 grid gap-3 text-sm font-medium sm:grid-cols-2 lg:grid-cols-[repeat(auto-fit,minmax(0,1fr))]">
            <label>Explore
              <select className={control} value={active} onChange={(e) => {
                setGoal(e.target.value);
                setGroup("");
                setAggregation("");
              }}>
                {goals.map((g) => <option key={g.id} value={g.id}>{g.label}</option>)}
              </select>
            </label>
            {active !== "frequency" && (
              <label>Measurement
                <select className={control} value={y} onChange={(e) => setMeasure(e.target.value)}>
                  {measures.map((c) => <option key={c.name}>{c.name}</option>)}
                </select>
              </label>
            )}
            {active !== "distribution" && (
              <label>{active === "trend" ? "Date" : active === "relationship" ? "Second measurement" : "Group by"}
                <select className={control} value={x.name} onChange={(e) => setGroup(e.target.value)}>
                  {choices.map((c) => <option key={c.name}>{c.name}</option>)}
                </select>
              </label>
            )}
            {active === "trend" && (
              <label>Time interval
                <select className={control} value={period} onChange={(event) => setPeriod(event.target.value as Period)}>
                  {Object.entries(periods).map(([key, label]) => (
                    <option key={key} value={key}>{label}</option>
                  ))}
                </select>
              </label>
            )}
            {aggregate && (
              <label>Aggregation
                <select className={control} value={total ? "sum" : "average"} onChange={(e) => setAggregation(e.target.value)}>
                  <option value="average">Average</option>
                  <option value="sum">Sum</option>
                </select>
              </label>
            )}
          </div>
          <div aria-live="polite" className="mt-4 rounded-lg bg-teal-50 p-4 text-sm text-teal-950 wrap-anywhere">
            <h4 className="font-semibold">{suggestion.chart} · {title}</h4>
            <p className="mt-1">{active === "trend"
              ? `${total ? "Sum" : "Average"} all available rows in each ${period}.${period === "week" ? " Weeks start on Monday and are labeled by their start date." : ""}`
              : suggestion.reason}</p>
          </div>
          <DatasetChart key={spec} datasetId={datasetId} spec={spec} goal={active}
            horizontal={axis} vertical={vertical} title={title} />
        </>
      )}
    </section>
  );
}

import { useState } from "react";
import { Button } from "@/components/ui/button";
import type { Dataset } from "@/components/csv-upload";

import { numeric, type Role } from "@/lib/recommendations";

type Rule = { method: string; value: string; role: Role };

type Props = {
  roles: Map<string, Role>;
  deduplicate?: string[];
  datasetId: string;
  original: Dataset;
  applied: boolean;
  onChange: (result: Dataset) => void;
};

const control = "min-w-0 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus-visible:outline-teal-700";

export function MissingValues({ deduplicate, roles, datasetId, original, applied, onChange }: Props) {
  const [rules, setRules] = useState<Map<string, Rule>>(new Map());
  const [reviewed, setCandidate] = useState<{ data: Dataset; plan: string } | null>(null);
  const activeRules = [...rules].filter(([name, rule]) => roles.get(name) === rule.role);
  const plan = JSON.stringify(Object.fromEntries(activeRules));
  const candidate = reviewed?.plan === plan ? reviewed.data : null;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const columns = original.profile.filter((column) => column.missing > 0);
  if (!columns.length) return null;

  function update(name: string, method: string, value = "") {
    const next = new Map(rules);
    if (method) next.set(name, { method, value, role: roles.get(name)! });
    else next.delete(name);
    setRules(next);
    setError("");
    setCandidate(null);
  }

  async function review() {
    setBusy(true);
    setError("");
    const body = new FormData();
    body.append("dataset_id", datasetId);
    if (deduplicate) body.append("deduplicate", JSON.stringify({ columns: deduplicate }));
    body.append("rules", plan);
    try {
      const response = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL}/datasets/query/upload`,
        { method: "POST", body, signal: AbortSignal.timeout(180000) },
      );
      const result = await response.json();
      if (!response.ok) {
        setError(typeof result.detail === "string" ? result.detail : "Check your fill values.");
        return;
      }
      setCandidate({ data: result, plan });
    } catch {
      setError("Could not review changes. Check the API connection and try again.");
    } finally {
      setBusy(false);
    }
  }


  return (
    <section className="mt-8 border-t border-slate-200 pt-6 text-left">
      <h3 className="text-lg font-semibold">Handle missing values</h3>
      {applied ? (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <p role="status" className="text-sm text-teal-800">
            Changes applied to this session. Filled cells are highlighted in the preview.
          </p>
          <Button variant="outline" onClick={() => {
            setCandidate(null);
            onChange(original);
          }}>Undo changes</Button>
        </div>
      ) : (
        <>
          <p className="mt-1 text-sm text-slate-600">
            Choose a method per column. Change ignored columns to a category or binary flag above to fill them. Review uses the stored dataset. Applying updates this session only.
          </p>
          <fieldset disabled={busy} className="mt-4 max-h-96 overflow-auto rounded-lg border border-slate-200">
            {columns.map((column) => {
              const { name, missing, type } = column;
              const role = roles.get(name);
              const binary = role === "flag" || column.binary;
              const rule = rules.get(name)?.role === role ? rules.get(name) : undefined;
              const measurement = numeric(column) && role === "measure";
              return (
                <div key={name} className="grid items-center gap-3 border-b border-slate-100 p-3 last:border-0 sm:grid-cols-3">
                  <div className="text-sm font-medium wrap-anywhere">
                    {name}
                    <p className="text-xs font-normal text-slate-600">
                      {binary ? "Binary flag (0 or 1)" : type} · {missing.toLocaleString()} missing
                    </p>
                  </div>
                  <select disabled={role === "ignore"} aria-label={`Method for ${name}`} className={control}
                    value={rule?.method ?? ""} onChange={(event) => update(name, event.target.value)}>
                    <option value="">Keep missing</option>
                    {measurement && !binary && <option value="mean">Mean</option>}
                    {measurement && !binary && <option value="median">Median</option>}
                    {type !== "Empty" && <option value="mode">Most frequent</option>}
                    <option value="custom">Custom value</option>
                  </select>
                  {rule?.method === "custom" && (
                    binary || type === "Boolean" ? (
                      <select className={control} aria-label={`Value for ${name}`} value={rule.value}
                        onChange={(event) => update(name, "custom", event.target.value)}>
                        <option value="">Choose value</option>
                        {(binary ? ["0", "1"] : ["true", "false"]).map((v) => <option key={v}>{v}</option>)}
                      </select>
                    ) : (
                      <input className={control} aria-label={`Value for ${name}`} maxLength={1024}
                        placeholder={numeric(column) ? "Enter number" : "Enter value"} value={rule.value}
                        onChange={(event) => update(name, "custom", event.target.value)} />
                    )
                  )}
                </div>
              );
            })}
          </fieldset>
          <p role="alert" className="mt-3 text-sm text-red-700 wrap-anywhere empty:hidden">{error}</p>
          {candidate ? (
            <div className="mt-4 rounded-lg bg-teal-50 p-4 text-sm text-teal-950">
              <h4 className="font-semibold">Proposed changes</h4>
              <ul className="mt-2 max-h-48 overflow-auto">
                {candidate.profile.map((column, index) => column.filled_with != null && (
                  <li key={column.name} className="wrap-anywhere">
                    {column.name} · Fill {original.profile[index].missing.toLocaleString()} cells with <strong>{column.filled_with}</strong>
                  </li>
                ))}
              </ul>
              <Button className="mt-4 bg-teal-700 text-white hover:bg-teal-800" onClick={() => onChange(candidate)}>
                Apply changes
              </Button>
            </div>
          ) : (
            <Button className="mt-4" disabled={busy || !activeRules.length} onClick={review}>
              {busy ? "Reviewing..." : "Review changes"}
            </Button>
          )}
        </>
      )}
    </section>
  );
}

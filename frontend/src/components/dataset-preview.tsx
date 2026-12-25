import { useState } from "react";
import type { Dataset } from "@/components/csv-upload";
import { requestData } from "@/lib/datasets";

type Props = { datasetId: string; dataset: Dataset; baseline: Dataset; columns?: string[] };

export function DatasetPreview({ datasetId, dataset, baseline, columns }: Props) {
  const profile = dataset.profile;
  const [rows, setRows] = useState(baseline.preview);
  const [offset, setOffset] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function load(next: number) {
    setBusy(true);
    setError("");
    try {
      const body = new FormData();
      body.append("dataset_id", datasetId);
      body.append("spec", JSON.stringify({ offset: next, deduplicate: columns ? { columns } : undefined }));
      const result = await requestData("query/page", body);
      setRows(result.preview);
      setOffset(next);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load this page.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mt-8 border-t border-slate-200 pt-6 text-left">
      <h3 id="preview-title" className="text-lg font-semibold">Dataset preview</h3>
      <p className="mt-1 text-sm text-slate-600">
        Showing {(offset + 1).toLocaleString()} to {(offset + rows.length).toLocaleString()} of {dataset.rows.toLocaleString()} rows
      </p>
      <div className="mt-3 flex items-center gap-3 text-sm">
        <button disabled={busy || !offset} className="rounded border px-3 py-2 disabled:opacity-40" onClick={() => load(offset - 10)}>Previous</button>
        <button disabled={busy || offset + rows.length >= dataset.rows} className="rounded border px-3 py-2 disabled:opacity-40" onClick={() => load(offset + 10)}>Next</button>
        <span role="status">{busy ? "Loading rows..." : error}</span>
      </div>
      <div
        tabIndex={0}
        role="region"
        aria-labelledby="preview-title"
        className="mt-4 max-h-[32rem] overflow-auto rounded-lg border border-slate-200 focus-visible:outline-teal-700"
      >
        <table aria-labelledby="preview-title" className="w-full border-separate border-spacing-0 text-sm tabular-nums">
          <thead className="sticky top-0 z-10 bg-teal-50 text-teal-950">
            <tr>
              <th scope="col" className="sticky left-0 bg-teal-50 p-3 text-right">#</th>
              {profile.map((column) => (
                <th key={column.name} scope="col" className="border-l border-teal-100 p-3">
                  <div className="max-w-72 wrap-anywhere">{column.name}</div>
                  <span className="text-xs font-normal text-teal-700">{column.type}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={index} className="hover:bg-teal-50/50">
                <th scope="row" className="sticky left-0 border-t border-slate-200 bg-slate-50 p-3 text-right font-normal text-slate-500">
                  {offset + index + 1}
                </th>
                {row.map((raw, i) => {
                  const value = raw ?? profile[i].filled_with ?? null;
                  return (
                  <td key={profile[i].name} className="border-t border-l border-slate-200 p-3 align-top">
                    <div className="max-w-72 w-max whitespace-pre-wrap wrap-anywhere">
                      {row[i] === null && value !== null && (
                        <span className="mr-2 rounded bg-amber-100 px-1.5 py-0.5 text-xs text-amber-900">Filled</span>
                      )}
                      {value ?? <span className="italic text-slate-500">null</span>}
                    </div>
                  </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

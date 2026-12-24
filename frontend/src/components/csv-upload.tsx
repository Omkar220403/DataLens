"use client";

import { useRef, useState } from "react";
import { Duplicates } from "@/components/duplicates";
import { MissingValues } from "@/components/missing-values";
import { Upload } from "lucide-react";
import { Button } from "@/components/ui/button";

import { DescriptiveStatistics, type NumericSummary } from "@/components/descriptive-statistics";

import { labels, roleOptions, suggestRole, type ColumnProfile, type Role } from "@/lib/recommendations";
import { ChartSuggestions } from "@/components/chart-suggestions";

export type Dataset = {
  rows: number;
  columns: number;
  profile: ColumnProfile[];
  preview: (string | null)[][];
  statistics: NumericSummary[];
};

export function CsvUpload() {
  const input = useRef<HTMLInputElement>(null);
  const [source, setSource] = useState<{ file: File; original: Dataset } | null>(null);
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [cleaned, setCleaned] = useState<{ data: Dataset; columns: string[] } | null>(null);
  const baseline = cleaned?.data ?? source?.original;
  const profile = dataset?.profile ?? [];
  const [overrides, setOverrides] = useState<Map<string, Role>>(new Map());
  const roles = new Map<string, Role>();
  source?.original.profile.forEach((column) => {
    roles.set(column.name, overrides.get(column.name) ?? suggestRole(column));
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function upload(file: File) {
    setOverrides(new Map());
    setCleaned(null);
    setSource(null);
    setDataset(null);
    setMessage("");
    setError("");
    if (!/\.csv$/i.test(file.name) || file.size > 10 * 1024 * 1024) {
      setError("Choose a .csv file up to 10 MiB.");
      return;
    }

    setBusy(true);
    const body = new FormData();
    body.append("file", file);
    try {
      const response = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL}/datasets/upload`,
        { method: "POST", body, signal: AbortSignal.timeout(30000) },
      );
      const result = await response.json();
      if (!response.ok) {
        setError(typeof result.detail === "string" ? result.detail : "Check your CSV and try again.");
        return;
      }
      setSource({ file, original: result });
      setDataset(result);
      setMessage(`${file.name} passed validation. Rows: ${result.rows}. Columns: ${result.columns}.`);
    } catch {
      setError("Upload failed. Check the API connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <p id="requirements" className="mt-2 text-sm text-slate-500">
        UTF-8 CSV with a header row, up to 10 MiB. The server discards each file after processing. Your tab keeps it for edits.
      </p>
      <input
        hidden
        type="file"
        accept=".csv,text/csv"
        ref={input}
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) void upload(file);
        }}
      />
      <Button
        disabled={busy}
        onClick={() => input.current?.click()}
        aria-describedby="requirements"
        className="mt-6 h-11 bg-teal-700 px-6 text-white hover:bg-teal-800"
      >
        <Upload aria-hidden /> {busy ? "Profiling..." : "Upload CSV"}
      </Button>
      <p role="status" className="mt-4 text-sm text-teal-800 wrap-anywhere empty:hidden">{cleaned ? `Current rows: ${dataset?.rows.toLocaleString()}` : message}</p>
      <p role="alert" className="mt-4 text-sm text-red-700 empty:hidden">{error}</p>
      {profile.length > 0 && (
        <div className="mt-8 border-t border-slate-200 pt-6 text-left">
          <h3 className="text-lg font-semibold">Column profile</h3>
          <p className="mt-1 text-sm text-slate-600">
            Blanks, NA, N/A, NULL and NaN count as missing. Adjust suggested roles to update chart and fill choices.
            Undo fills to edit roles on filled columns.
          </p>
          <div className="mt-4 max-h-96 overflow-auto rounded-lg border border-slate-200">
            <table aria-label="Column profile" className="w-full text-right text-sm tabular-nums">
              <thead className="sticky top-0 bg-slate-100 text-slate-600">
                <tr>
                  <th className="p-3 text-left">Column</th>
                  <th className="p-3 text-left">Inferred type</th>
                  <th className="p-3 text-left">Column role</th>
                  <th className="p-3">Missing</th>
                  <th className="p-3">Unique</th>
                </tr>
              </thead>
              <tbody>
                {profile.map((column, index) => (
                  <tr key={column.name} className="border-t border-slate-100">
                    <th scope="row" className="min-w-28 p-3 text-left font-medium wrap-anywhere">{column.name}</th>
                    <td className="p-3 text-left text-teal-800">{column.type}</td>
                    <td className="p-3 text-left">
                      <select
                        aria-label={`Role for ${column.name}`}
                        className="rounded-md border border-slate-300 bg-white p-2 disabled:bg-slate-100"
                        disabled={column.filled_with != null}
                        value={roles.get(column.name)}
                        onChange={(event) => setOverrides(new Map(overrides).set(column.name, event.target.value as Role))}
                      >
                        {roleOptions(source?.original.profile[index] ?? column).map((role) => (
                          <option key={role} value={role}>{labels[role]}</option>
                        ))}
                      </select>
                    </td>
                    <td className="p-3">{column.missing.toLocaleString()}</td>
                    <td className="p-3">{column.unique.toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      {source && dataset && (
        <Duplicates {...source} cleaned={!!cleaned} filled={dataset !== baseline} onChange={(data, columns) => {
          setCleaned(columns ? { data, columns } : null);
          setDataset(data);
        }} />
      )}
      {source && baseline && dataset && (
        <MissingValues key={JSON.stringify(cleaned?.columns)} file={source.file} original={baseline}
          deduplicate={cleaned?.columns} roles={roles} applied={dataset !== baseline} onChange={setDataset} />
      )}
      {dataset && (
        <section className="mt-8 border-t border-slate-200 pt-6 text-left">
          <h3 id="preview-title" className="text-lg font-semibold">Dataset preview</h3>
          <p className="mt-1 text-sm text-slate-600">
            Showing {dataset.preview.length} of {dataset.rows.toLocaleString()} rows
          </p>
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
                {dataset.preview.map((row, index) => (
                  <tr key={index} className="hover:bg-teal-50/50">
                    <th scope="row" className="sticky left-0 border-t border-slate-200 bg-slate-50 p-3 text-right font-normal text-slate-500">
                      {index + 1}
                    </th>
                    {row.map((value, i) => (
                      <td key={profile[i].name} className="border-t border-l border-slate-200 p-3 align-top">
                        <div className="max-w-72 w-max whitespace-pre-wrap wrap-anywhere">
                          {baseline?.preview[index][i] === null && value !== null && (
                            <span className="mr-2 rounded bg-amber-100 px-1.5 py-0.5 text-xs text-amber-900">Filled</span>
                          )}
                          {value ?? <span className="italic text-slate-500">null</span>}
                        </div>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {source && dataset && <ChartSuggestions deduplicate={cleaned?.columns} file={source.file} profile={profile} roles={roles} />}
      {dataset && <DescriptiveStatistics statistics={dataset.statistics} />}
    </>
  );
}

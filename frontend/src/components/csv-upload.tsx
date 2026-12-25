"use client";

import { useRef, useState } from "react";
import { importCsv, removeDataset, requestData, type Imported } from "@/lib/datasets";
import { DatasetPreview } from "@/components/dataset-preview";
import { Dashboard } from "@/components/dashboard";
import { CsvExport } from "@/components/csv-export";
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

const maxMiB = Number(process.env.NEXT_PUBLIC_UPLOAD_MIB || 100);
const hosted = process.env.NEXT_PUBLIC_DEMO === "1";

export function CsvUpload() {
  const processing = useRef<AbortController | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const [source, setSource] = useState<{ datasetId: string; original: Dataset } | null>(null);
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

  const [early, setEarly] = useState<Imported | null>(null);

  async function remove() {
    if (!source) return;
    try {
      setBusy(true);
      await removeDataset(source.datasetId);
      setSource(null);
      setDataset(null);
      setCleaned(null);
      setMessage("Dataset removed.");
      setError("");
    } catch {
      setError("Could not remove this dataset. Check your API connection.");
    } finally {
      setBusy(false);
    }
  }

  async function upload(file: File) {
    if (!/\.csv$/i.test(file.name) || file.size > maxMiB * 1024 * 1024) {
      setError("Choose a .csv file up to " + maxMiB + " MiB.");
      return;
    }
    setBusy(true);
    if (source) {
      try {
        await removeDataset(source.datasetId);
      } catch {
        setError("Could not remove the previous dataset. Check your connection and try again.");
        setBusy(false);
        return;
      }
    }
    setOverrides(new Map());
    setCleaned(null);
    setSource(null);
    setDataset(null);
    setError("");
    const controller = new AbortController();
    processing.current = controller;
    setMessage("Uploading and converting to Parquet...");
    let id = "";
    try {
      const imported = await importCsv(file, controller.signal);
      id = imported.dataset_id;
      setEarly(imported);
      setMessage(`${file.name} - ${imported.rows.toLocaleString()} rows - Calculating column statistics...`);
      const request = new FormData();
      request.append("dataset_id", id);
      const result: Dataset = await requestData("query/upload", request, AbortSignal.any([controller.signal, AbortSignal.timeout(300000)]));
      setSource({ datasetId: id, original: result });
      setDataset(result);
      setMessage(`${file.name} passed validation. Rows: ${result.rows}. Columns: ${result.columns}.`);
    } catch (reason) {
      if (id) void removeDataset(id).catch(() => undefined);
      if (controller.signal.aborted) {
        setMessage("Processing cancelled.");
      } else {
        setMessage("");
        setError(reason instanceof Error ? reason.message : "Could not process your CSV.");
      }
    } finally {
      processing.current = null;
      setEarly(null);
      setBusy(false);
    }
  }

  return (
    <>
      <p id="requirements" className="mt-2 text-sm text-slate-500">
        UTF-8 CSV with a header, up to {maxMiB} MiB. {hosted
          ? "Demo server. Use sample data only. Uploads expire on restart or after 15 minutes of inactivity."
          : "The API stores a temporary Parquet copy for one hour of inactivity."}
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
        <Upload aria-hidden /> {busy ? "Processing..." : "Upload CSV"}
      </Button>
      {busy && !source && (
        <Button variant="outline" className="mt-6 ml-2 h-11" onClick={() => processing.current?.abort()}>Cancel</Button>
      )}
      {source && <Button variant="outline" className="mt-6 ml-2 h-11" disabled={busy} onClick={remove}>Remove dataset</Button>}
      {early && (
        <div className="mt-4 max-h-64 overflow-auto text-left text-sm">
          <table aria-label="Initial preview" className="w-full">
            <thead><tr>{early.header.map((name) => <th className="bg-teal-50 p-2" key={name}>{name}</th>)}</tr></thead>
            <tbody>{early.preview.map((row, i) => <tr key={i}>
              {row.map((v, j) => <td key={j} className="max-w-60 truncate border-b p-2">{v ?? "null"}</td>)}
            </tr>)}</tbody>
          </table>
        </div>
      )}
      <p role="status" className="mt-4 text-sm text-teal-800 wrap-anywhere empty:hidden">{cleaned ? `Current rows: ${dataset?.rows.toLocaleString()}` : message}</p>
      <p role="alert" className="mt-4 text-sm text-red-700 empty:hidden">{error}</p>
      {source && dataset && (
        <Dashboard key={JSON.stringify([...roles])} datasetId={source.datasetId} dataset={dataset}
          columns={cleaned?.columns} roles={roles} />
      )}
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
        <MissingValues key={JSON.stringify(cleaned?.columns)} datasetId={source.datasetId} original={baseline}
          deduplicate={cleaned?.columns} roles={roles} applied={dataset !== baseline} onChange={setDataset} />
      )}
      {source && dataset && baseline && (
        <DatasetPreview key={JSON.stringify(cleaned?.columns)} datasetId={source.datasetId}
          dataset={dataset} baseline={baseline} columns={cleaned?.columns} />
      )}
      {source && dataset && <CsvExport key={JSON.stringify([cleaned?.columns, profile.map((c) => c.filled_with)])}
        datasetId={source.datasetId} dataset={dataset} columns={cleaned?.columns} />}
      {source && dataset && <ChartSuggestions deduplicate={cleaned?.columns} datasetId={source.datasetId} profile={profile} roles={roles} />}
      {dataset && <DescriptiveStatistics statistics={dataset.statistics} />}
    </>
  );
}

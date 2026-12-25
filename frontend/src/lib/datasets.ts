const base = `${process.env.NEXT_PUBLIC_API_URL}/datasets`;

export async function removeDataset(id: string) {
  const response = await fetch(`${base}/session/${id}`, { method: "DELETE", keepalive: true });
  if (!response.ok) throw new Error("Could not remove the dataset. Please retry.");
}

export async function requestData(action: string, body: FormData, signal?: AbortSignal) {
  const response = await fetch(`${base}/${action}`, {
    method: "POST", body, signal: signal ?? AbortSignal.timeout(300000),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Check the CSV and try again.");
  return result;
}

export type Imported = {
  dataset_id: string;
  rows: number;
  header: string[];
  preview: (string | null)[][];
};

export async function importCsv(file: File, signal: AbortSignal): Promise<Imported> {
  const response = await fetch(`${base}/import`, {
    method: "POST", body: file, headers: { "Content-Type": "text/csv" },
    signal: AbortSignal.any([signal, AbortSignal.timeout(300000)]),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Check the CSV format.");
  return result;
}

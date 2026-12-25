import { useState } from "react";
import { Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Dataset } from "@/components/csv-upload";

type Props = { datasetId: string; dataset: Dataset; columns?: string[] };

export function CsvExport({ datasetId, dataset, columns }: Props) {
  const [protect, setProtect] = useState(true);
  const fills = dataset.profile.filter((c) => c.filled_with != null);

  function save() {
    // Use the browser download manager instead of retaining the whole response as a Blob.
    const form = document.createElement("form");
    form.method = "POST";
    form.action = process.env.NEXT_PUBLIC_API_URL + "/datasets/query/export";
    form.target = "_blank";
    form.rel = "noopener";
    const spec = JSON.stringify({
      deduplicate: columns ? { columns } : undefined,
      fills: Object.fromEntries(fills.map((c) => [c.name, c.filled_with])),
      protect,
    });
    for (const [name, value] of Object.entries({ dataset_id: datasetId, spec })) {
      const input = document.createElement("input");
      input.type = "hidden";
      input.name = name;
      input.value = value;
      form.append(input);
    }
    document.body.append(form);
    form.submit();
    form.remove();
  }

  return (
    <section className="mt-8 rounded-xl border border-teal-200 bg-teal-50 p-5 text-left">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-lg font-semibold text-teal-950">Export dataset</h3>
          <p className="mt-1 text-sm text-slate-700">
            {dataset.rows.toLocaleString()} rows · {dataset.columns.toLocaleString()} columns · {columns ? "Duplicates removed" : "All rows retained"} · {fills.length} columns filled
          </p>
        </div>
        <Button onClick={save} className="bg-teal-700 text-white hover:bg-teal-800">
          <Download aria-hidden /> Download CSV
        </Button>
      </div>
      <label className="mt-4 flex items-start gap-2 text-sm text-slate-700">
        <input type="checkbox" className="mt-1 accent-teal-700" checked={protect}
          onChange={(event) => setProtect(event.target.checked)} />
        Prefix formula-like text with an apostrophe for spreadsheets. Clear to preserve exact cell values.
      </label>
    </section>
  );
}

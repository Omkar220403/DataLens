import { useState } from "react";
import { Button } from "@/components/ui/button";
import type { Dataset } from "@/components/csv-upload";

type Review = {
  rows: number;
  removed: number;
  conflicts: number;
  examples: { kept: number; removed: number; differences: { column: string; first: string; repeat: string }[] }[];
};

type Props = {
  datasetId: string;
  original: Dataset;
  cleaned: boolean;
  filled: boolean;
  onChange: (result: Dataset, columns: string[] | null) => void;
};

export function Duplicates({ datasetId, original, cleaned, filled, onChange }: Props) {
  const [keys, setKeys] = useState<string[]>([]);
  const [review, setReview] = useState<Review | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function select(columns: string[]) {
    setKeys(columns);
    setReview(null);
    setError("");
  }

  async function processRows(apply: boolean) {
    setBusy(true);
    setError("");
    const body = new FormData();
    body.append("dataset_id", datasetId);
    body.append(apply ? "deduplicate" : "spec", JSON.stringify({ columns: keys }));
    try {
      const response = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL}/datasets/query/${apply ? "upload" : "duplicates"}`,
        { method: "POST", body, signal: AbortSignal.timeout(180000) },
      );
      const result = await response.json();
      if (!response.ok) {
        setError(typeof result.detail === "string" ? result.detail : "Check the selected columns.");
      } else if (apply) {
        onChange(result, keys);
      } else {
        setReview(result);
      }
    } catch {
      setError("Could not process duplicates. Check the API connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mt-8 border-t border-slate-200 pt-6 text-left text-sm">
      <h3 className="text-lg font-semibold">Check for duplicates</h3>
      {cleaned && review && (
        <p role="status" className="mt-2 text-teal-800 wrap-anywhere">
          Removed {review.removed.toLocaleString()} rows. Kept the first occurrence for {keys.length ? keys.join(", ") : "each exact match"}.
        </p>
      )}
      {filled ? (
        <p className="mt-2 text-slate-600">Undo missing-value changes below to edit duplicate removal.</p>
      ) : cleaned ? (
        <Button className="mt-3" variant="outline" onClick={() => {
          setReview(null);
          onChange(original, null);
        }}>Undo duplicate removal</Button>
      ) : (
        <fieldset disabled={busy} className="mt-2">
          <p className="text-slate-600">
            Compare entire rows or select columns that identify a record. Matches use exact cell text before fills.
            The first occurrence stays. Your original CSV is preserved.
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-4">
            <label className="flex items-center gap-2">
              <input type="radio" name="matching" checked={!keys.length} onChange={() => select([])} />Entire row
            </label>
            <label className="flex items-center gap-2">
              <input type="radio" name="matching" checked={keys.length > 0} onChange={() => select([original.profile[0].name])} />Selected columns
            </label>
          </div>
          {keys.length > 0 && (
            <div className="mt-3 flex max-h-48 flex-wrap gap-2 overflow-auto">
              {original.profile.map(({ name }) => (
                <label key={name} className="flex items-center gap-2 rounded-md border border-slate-200 px-3 py-2 wrap-anywhere has-checked:bg-teal-50">
                  <input type="checkbox" checked={keys.includes(name)} disabled={keys.length === 1 && keys.includes(name)}
                    onChange={(e) => select(e.target.checked ? [...keys, name] : keys.filter((key) => key !== name))} />
                  {name}
                </label>
              ))}
            </div>
          )}
          <Button className="mt-4" variant="outline" onClick={() => processRows(false)}>
            {busy ? "Processing..." : "Check duplicates"}
          </Button>
          {review && (
            <div className="mt-4 rounded-lg bg-slate-50 p-4">
              <p role="status" className="font-semibold">
                {review.removed.toLocaleString()} repeated rows found · {(review.rows - review.removed).toLocaleString()} rows would remain
              </p>
              {review.conflicts > 0 && (
                <p className="mt-2 text-amber-900">
                  {review.conflicts.toLocaleString()} matching rows differ in other columns. Removing them discards those differences.
                </p>
              )}
              {review.removed > 0 && (
                <>
                  <p className="mt-3 text-slate-600">First {review.examples.length} matches. Data rows start at 1. Showing up to 8 differences per pair and 100 characters per value.</p>
                  <ul className="mt-2 divide-y divide-slate-200">
                    {review.examples.map((pair) => (
                      <li key={pair.removed} className="py-2 wrap-anywhere">
                        Keep row {pair.kept} · Remove row {pair.removed} · {pair.differences.length
                          ? "Different values" : "Identical"}
                        {pair.differences.map((diff) => (
                          <div key={diff.column} className="mt-1 text-slate-700">
                            <strong>{diff.column}</strong> · Keep <code>{JSON.stringify(diff.first)}</code> · Remove <code>{JSON.stringify(diff.repeat)}</code>
                          </div>
                        ))}
                      </li>
                    ))}
                  </ul>
                  <Button className="mt-4" onClick={() => processRows(true)}>
                    Remove {review.removed.toLocaleString()} repeated rows
                  </Button>
                </>
              )}
            </div>
          )}
          <p role="alert" className="mt-2 text-red-700 empty:hidden">{error}</p>
        </fieldset>
      )}
    </section>
  );
}

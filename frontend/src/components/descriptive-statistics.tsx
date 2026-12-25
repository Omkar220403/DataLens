import { Button } from "@/components/ui/button";
import { download, statisticsCsv } from "@/lib/download";

export type NumericSummary = {
  name: string;
  count: number;
  mean: number;
  median: number;
  minimum: number;
  maximum: number;
  range: number;
  std_dev: number | null;
};

const metrics = [
  ["count", "Count"],
  ["mean", "Mean"],
  ["median", "Median"],
  ["minimum", "Min"],
  ["maximum", "Max"],
  ["range", "Range"],
  ["std_dev", "Sample std. dev."],
] as const;

const numbers = new Intl.NumberFormat(undefined, { maximumFractionDigits: 4 });
const scientific = new Intl.NumberFormat(undefined, {
  notation: "scientific",
  maximumSignificantDigits: 6,
});

function format(value: number | null) {
  if (value === null) return "—";
  const magnitude = Math.abs(value);
  if (magnitude >= 1e12 || (magnitude > 0 && magnitude < 0.0001)) {
    return scientific.format(value);
  }
  return numbers.format(value);
}

export function DescriptiveStatistics({ statistics }: { statistics: NumericSummary[] }) {
  return (
    <section className="mt-8 border-t border-slate-200 pt-6 text-left">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 id="stats-title" className="text-lg font-semibold">Descriptive statistics</h3>
        {statistics.length > 0 && (
          <Button variant="outline" onClick={() => {
            const csv = statisticsCsv([
              ["Column", ...metrics.map(([, label]) => label)],
              ...statistics.map((column) => [column.name, ...metrics.map(([key]) => column[key])]),
            ]);
            download(csv, "datalens-statistics.csv");
          }}>Download statistics CSV</Button>
        )}
      </div>
      {statistics.length === 0 ? (
        <p className="mt-1 text-sm text-slate-600">No numeric columns available to summarize.</p>
      ) : (
        <>
          <p className="mt-1 text-sm text-slate-600">
            Includes all nonblank numeric values across the file. Sample standard deviation requires at least two values.
          </p>
          <div
            role="region"
            aria-labelledby="stats-title"
            tabIndex={0}
            className="mt-4 max-h-96 overflow-auto rounded-lg border border-slate-200 focus-visible:outline-teal-700"
          >
            <table aria-labelledby="stats-title" className="w-full border-separate border-spacing-0 text-right text-sm tabular-nums">
              <thead className="sticky top-0 z-10 bg-teal-50 text-teal-950">
                <tr>
                  <th scope="col" className="sticky left-0 bg-teal-50 p-3 text-left">Column</th>
                  {metrics.map(([key, label]) => (
                    <th key={key} scope="col" className="p-3 whitespace-nowrap">{label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {statistics.map((column) => (
                  <tr key={column.name} className="hover:bg-teal-50/50">
                    <th scope="row" className="sticky left-0 min-w-32 border-t border-slate-200 bg-slate-50 p-3 text-left font-medium">
                      <div className="max-w-48 wrap-anywhere">{column.name}</div>
                    </th>
                    {metrics.map(([key]) => (
                      <td key={key} title={column[key]?.toString()} className="border-t border-slate-200 p-3 whitespace-nowrap">
                        {format(column[key])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

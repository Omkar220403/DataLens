import { ChartNoAxesColumn, FileSpreadsheet } from "lucide-react";
import { ApiStatus } from "@/components/api-status";
import { CsvUpload } from "@/components/csv-upload";

export default function Home() {
  return (
    <>
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-18 max-w-6xl items-center justify-between px-5 sm:px-10">
          <div className="flex items-center gap-2 text-xl font-bold tracking-tight">
            <span className="grid size-9 place-items-center rounded-xl bg-teal-700 text-white">
              <ChartNoAxesColumn strokeWidth={3} aria-hidden />
            </span>
            DataLens
          </div>
          <ApiStatus />
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-5 py-16 text-center sm:py-28">
        <h1 className="text-balance text-4xl font-bold tracking-[-0.05em] sm:text-5xl lg:text-6xl">
          Upload. Explore. <span className="text-teal-700">Understand.</span>
        </h1>
        <p className="mx-auto mt-5 max-w-lg text-pretty leading-relaxed text-slate-600 sm:text-lg">
          Explore your CSV files, spot patterns, and check data quality
          without writing code.
        </p>
        <section className="mx-auto mt-12 max-w-xl has-[table]:max-w-full rounded-2xl border border-slate-200 bg-white px-6 py-12 shadow-sm">
          <div className="mx-auto grid size-16 place-items-center rounded-2xl bg-teal-50 text-teal-700">
            <FileSpreadsheet size={32} strokeWidth={1.7} aria-hidden />
          </div>
          <h2 className="mt-5 text-xl font-semibold tracking-tight">Start with a dataset</h2>
          <CsvUpload />
        </section>
      </main>
    </>
  );
}

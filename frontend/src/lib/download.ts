export function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

export function statisticsCsv(rows: (string | number | null)[][]) {
  const csv = rows.map((row) => row.map((cell) => {
    const value = typeof cell === "string" && /^\s*[=+@＝＋＠－-]/u.test(cell) ? "'" + cell : cell;
    return `"${String(value ?? "").replaceAll('"', '""')}"`;
  }).join(",")).join("\r\n");
  return new Blob(["\uFEFF", csv, "\r\n"], { type: "text/csv;charset=utf-8" });
}

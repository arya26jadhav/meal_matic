// Download rows as a CSV file. `columns` is [[header, key | (row) => value], ...].
export function downloadCsv(filename, columns, rows) {
  const esc = (v) => {
    const s = v === null || v === undefined ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const get = (row, k) => (typeof k === "function" ? k(row) : row[k]);
  const lines = [columns.map(([h]) => esc(h)).join(",")];
  rows.forEach((r) => lines.push(columns.map(([, k]) => esc(get(r, k))).join(",")));
  const blob = new Blob(["\ufeff" + lines.join("\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

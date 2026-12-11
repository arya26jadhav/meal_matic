// Fetch a file from the API and save it, so server errors can be shown instead of a raw JSON page.
export async function downloadFile(url, fallbackName = "download") {
  const res = await fetch(url);
  if (!res.ok) {
    let msg = "Could not download the file.";
    try { msg = (await res.json()).detail || msg; } catch { /* not JSON */ }
    throw new Error(msg);
  }
  const blob = await res.blob();
  const match = /filename="?([^";]+)"?/i.exec(res.headers.get("Content-Disposition") || "");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = match ? match[1] : fallbackName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

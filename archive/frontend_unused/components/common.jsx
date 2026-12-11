import { useEffect, useState } from "react";

export function PageHeader({ icon: Icon, title, subtitle }) {
  return (
    <div className="page-head">
      <div className="page-head-icon"><Icon size={22} /></div>
      <div>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
    </div>
  );
}

export function Toast({ message, onDone }) {
  useEffect(() => {
    if (!message) return;
    const t = setTimeout(onDone, 2500);
    return () => clearTimeout(t);
  }, [message, onDone]);
  return message ? <div className="toast">{message}</div> : null;
}

export function usePagination(items, perPage) {
  const [page, setPage] = useState(1);
  const pages = Math.max(1, Math.ceil(items.length / perPage));
  useEffect(() => { if (page > pages) setPage(1); }, [pages, page]);
  const slice = items.slice((page - 1) * perPage, page * perPage);
  return { page, setPage, pages, slice };
}

export function Pager({ page, pages, setPage, total, shown, label }) {
  const start = total === 0 ? 0 : (page - 1) * shown + 1;
  return (
    <div className="pager">
      <span>Showing {start}–{Math.min(page * shown, total)} of {total} {label}</span>
      <div className="pager-btns">
        <button onClick={() => setPage(Math.max(1, page - 1))} disabled={page === 1}>‹</button>
        {Array.from({ length: pages }, (_, i) => i + 1).map((p) => (
          <button key={p} className={p === page ? "active" : ""} onClick={() => setPage(p)}>{p}</button>
        ))}
        <button onClick={() => setPage(Math.min(pages, page + 1))} disabled={page === pages}>›</button>
      </div>
    </div>
  );
}

export const formatINR = (n) => "₹ " + Number(n).toLocaleString("en-IN");

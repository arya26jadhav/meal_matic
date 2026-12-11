// Small shared pieces used by the Allocation, Documents and Budget pages.
import { useEffect, useMemo, useState } from "react";
import { getLocations } from "../services/governmentPortalApi";
import "../styles/governmentPages.css";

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
    const t = setTimeout(onDone, 3500);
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

export const formatINR = (n) => "₹ " + Number(n || 0).toLocaleString("en-IN");

export function useDebounced(value, delay = 300) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), delay);
    return () => clearTimeout(t);
  }, [value, delay]);
  return v;
}

// State / District / Block units the logged-in admin can see.
export function useLocations() {
  const [units, setUnits] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    getLocations()
      .then((d) => setUnits(d.units || []))
      .catch((e) => setError(e.message));
  }, []);

  return useMemo(() => {
    const ofType = (t) => units.filter((u) => u.unit_type === t);
    return {
      error,
      units,
      states: ofType("STATE"),
      districts: ofType("DISTRICT"),
      districtsOf: (stateId) =>
        ofType("DISTRICT").filter((d) => !stateId || String(d.parent_unit_id) === String(stateId)),
      blocksOf: (districtId) =>
        ofType("BLOCK").filter((b) => String(b.parent_unit_id) === String(districtId)),
    };
  }, [units, error]);
}

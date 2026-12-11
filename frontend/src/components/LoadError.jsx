import { TriangleAlert, RefreshCw } from "lucide-react";

// Shown when the backend can't be reached or returns an error (no fake data is substituted).
export default function LoadError({ what, error, onRetry }) {
  return (
    <div className="gx-state" role="alert">
      <TriangleAlert size={28} />
      <strong>Could not load {what}</strong>
      {error?.message || "The server could not be reached."}
      {onRetry && (
        <div style={{ marginTop: 14 }}>
          <button className="gx-btn outline" onClick={onRetry}><RefreshCw size={15} /> Try again</button>
        </div>
      )}
    </div>
  );
}

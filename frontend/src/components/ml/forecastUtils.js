export const pct = (x, digits = 1) => (x == null ? "—" : `${(x * 100).toFixed(digits)}%`);
export const num = (x) => (x == null ? "—" : Number(x).toLocaleString("en-IN"));

export function dayLabel(iso, weekday) {
  const d = new Date(`${iso}T00:00:00`);
  return `${weekday} ${d.toLocaleDateString("en-IN", { day: "2-digit", month: "short" })}`;
}

// Short text describing how the numbers were produced.
export function modelSummary(model, basis) {
  if (basis === "ml" && model?.model_type === "ml") {
    const mae = model.metrics?.mae_pct_points;
    return `Learned model${mae != null ? ` · typically off by about ${mae} percentage points` : ""}`;
  }
  if (basis === "school_recent_average") return "Recent-average estimate (not enough data for a learned model yet)";
  return "Not enough data to predict waste yet";
}

export const CONFIDENCE_TEXT = { high: "High confidence", medium: "Medium confidence", low: "Low confidence" };

import "./MealAnalysisPanel.css";

const NUTRIENT_LABEL = { calories: "Calories", protein: "Protein", iron: "Iron", calcium: "Calcium" };
const PART_LABEL = { menu_match: "Menu match", nutrition: "Nutrition", portion: "Portion", adherence: "Plan adherence" };

export function statusClass(status) {
  if (status === "Good") return "good";
  if (status === "Moderate") return "moderate";
  if (status === "Flagged") return "bad";
  return "neutral";
}

function ringColor(total) {
  return total >= 80 ? "#1f9d55" : total >= 60 ? "#e0a100" : "#d9534f";
}

function barClass(pct) {
  return pct < 60 ? "low" : pct < 90 ? "mid" : "";
}

/** What the system planned for the selected delivery (shown BEFORE the photo is taken). */
export function PlannedMealCard({ info }) {
  if (!info) return null;
  if (!info.plan_found) {
    return (
      <div className="map-card">
        <h3>Planned meal</h3>
        <span className="map-muted">{info.message || "No meal plan found for this delivery date."} The photo will still be analysed, but it cannot be scored against a plan.</span>
      </div>
    );
  }
  const exp = info.expected;
  return (
    <div className="map-card">
      <h3>Planned meal: {exp?.meal_name || "—"}</h3>
      <div className="map-muted">
        From the system meal plan ({info.plan?.plan_status || "plan"}) · {info.plan?.expected_students ?? "—"} students expected
      </div>
      {exp?.components?.length > 0 && (
        <div className="map-chips">
          {exp.components.map((c) => <span className="map-chip" key={c.name}>{c.name} {Math.round(c.grams)} g</span>)}
        </div>
      )}
      {exp?.nutrition && (
        <div className="map-muted">
          Planned per student: {Math.round(exp.nutrition.calories)} kcal · {exp.nutrition.protein} g protein · {exp.nutrition.iron} mg iron · {Math.round(exp.nutrition.calcium)} mg calcium
        </div>
      )}
      {info.candidates?.length > 1 && (
        <div className="map-muted">{info.candidates.length} meals are planned that day; comparing with the first.</div>
      )}
    </div>
  );
}

/** The AI analysis of the submitted photo, cross-checked with the plan. */
export default function MealAnalysisPanel({ ai }) {
  if (!ai) return null;
  if (ai.available === false) {
    return (
      <div className="map-card">
        <h3>AI analysis</h3>
        <div className="map-flag medium">Photo saved, but the AI analysis could not run: {ai.reason}</div>
      </div>
    );
  }
  const score = ai.score || {};
  const total = score.total;
  return (
    <div className="map-card">
      <h3>AI meal verification</h3>

      <div className="map-score-row">
        {total != null && (
          <div className="map-ring" style={{ "--p": total, "--c": ringColor(total) }}>
            <div><div><strong>{Math.round(total)}</strong><small>/ 100</small></div></div>
          </div>
        )}
        <div>
          <span className={`map-status ${statusClass(score.status)}`}>{score.status}</span>
          <div className="map-muted" style={{ marginTop: 4 }}>
            Confidence: {score.confidence}
            {ai.expected?.meal_name ? ` · compared with plan: ${ai.expected.meal_name}` : ""}
          </div>
        </div>
      </div>

      {total != null && score.breakdown && (
        <div className="map-breakdown">
          {Object.entries(score.breakdown).map(([k, v]) => (
            <div key={k}><span>{PART_LABEL[k] || k} ({v.weight} pts)</span><strong>{v.score == null ? "n/a" : `${Math.round(v.score)}%`}</strong></div>
          ))}
        </div>
      )}

      {ai.flags?.length > 0 && ai.flags.map((f, i) => (
        <div key={i} className={`map-flag ${f.severity}`}>{f.message}</div>
      ))}

      {ai.components?.length > 0 && (
        <>
          <h3 style={{ marginTop: 12 }}>Planned vs served</h3>
          <table className="map-table">
            <thead><tr><th>Planned item</th><th>In photo</th><th>Note</th></tr></thead>
            <tbody>
              {ai.components.map((c) => (
                <tr key={c.component}>
                  <td>{c.component}</td>
                  <td className={`map-st-${c.status}`}>{c.status}</td>
                  <td className="map-muted">{c.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      {ai.nutrition_comparison?.length > 0 && (
        <>
          <h3 style={{ marginTop: 12 }}>Nutrition: planned vs estimated from photo</h3>
          <table className="map-table">
            <thead><tr><th>Nutrient</th><th>Planned</th><th>Estimated</th><th>% of plan</th></tr></thead>
            <tbody>
              {ai.nutrition_comparison.map((n) => (
                <tr key={n.nutrient}>
                  <td>{NUTRIENT_LABEL[n.nutrient] || n.nutrient}</td>
                  <td>{n.planned} {n.unit}</td>
                  <td>≈ {n.estimated} {n.unit}</td>
                  <td>
                    <div className="map-bar" style={{ display: "inline-block", width: 70, marginRight: 6 }}>
                      <i style={{ width: `${Math.min(100, n.pct_of_planned)}%` }} className={barClass(n.pct_of_planned)} />
                    </div>
                    {n.pct_of_planned}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      {!ai.nutrition_comparison?.length && ai.nutrition_estimate && (
        <div className="map-muted" style={{ marginTop: 8 }}>
          Estimated on the plate: ≈ {Math.round(ai.nutrition_estimate.calories)} kcal · {ai.nutrition_estimate.protein} g protein · {ai.nutrition_estimate.iron} mg iron · {Math.round(ai.nutrition_estimate.calcium)} mg calcium
        </div>
      )}

      {ai.observed?.items?.length > 0 && (
        <>
          <h3 style={{ marginTop: 12 }}>Foods detected</h3>
          <table className="map-table">
            <thead><tr><th>Item</th><th>≈ Weight</th><th>kcal</th><th>Protein</th><th>Iron</th><th>Calcium</th></tr></thead>
            <tbody>
              {ai.observed.items.map((it, i) => (
                <tr key={i}>
                  <td>{it.name}</td>
                  <td>{it.estimated_grams != null ? `${Math.round(it.estimated_grams)} g` : "—"}</td>
                  <td>{it.calories != null ? Math.round(it.calories) : "—"}</td>
                  <td>{it.protein_g != null ? `${it.protein_g} g` : "—"}</td>
                  <td>{it.iron_mg != null ? `${it.iron_mg} mg` : "—"}</td>
                  <td>{it.calcium_mg != null ? `${Math.round(it.calcium_mg)} mg` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      {ai.observed?.notes && <div className="map-muted" style={{ marginTop: 8 }}>AI note: {ai.observed.notes}</div>}
      {ai.disclaimer && <div className="map-muted" style={{ marginTop: 6 }}>{ai.disclaimer}</div>}
    </div>
  );
}

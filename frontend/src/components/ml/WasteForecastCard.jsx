import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, RefreshCw, Sparkles } from "lucide-react";
import { getWastageForecast, getUserId } from "../../services/apiService";
import WasteChart from "./WasteChart";
import { CONFIDENCE_TEXT, dayLabel, modelSummary, num, pct } from "./forecastUtils";
import "./forecast.css";

/**
 * Wastage forecast for the logged-in school: predicted waste for the coming days
 * and how many meals to prepare to cut it.
 */
export default function WasteForecastCard() {
  const userId = getUserId();
  const [days, setDays] = useState(7);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    if (!userId) {
      setError("No logged-in user found.");
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    getWastageForecast(userId, days)
      .then(setData)
      .catch((e) => setError(e.message || "Could not load the forecast."))
      .finally(() => setLoading(false));
  }, [userId, days]);

  useEffect(() => { load(); }, [load]);

  const w = data?.wastage;
  const rows = w?.days || [];
  const open = rows.filter((r) => r.is_working_day && r.recommended_prepared != null);
  const canPredict = w?.status === "ok";
  const summary = w?.summary || {};

  return (
    <section className="fc-card">
      <div className="fc-head">
        <div className="fc-title">
          <div className="fc-icon"><Sparkles size={19} /></div>
          <div>
            <h3>Wastage Forecast</h3>
            <p>Predicted food waste for the coming days and how many meals to prepare.</p>
          </div>
        </div>
        <div className="fc-controls">
          <div className="fc-seg">
            {[3, 7, 14].map((n) => (
              <button key={n} type="button" className={days === n ? "on" : ""} onClick={() => setDays(n)}>
                {n} days
              </button>
            ))}
          </div>
          <button type="button" className="fc-refresh" onClick={load} title="Refresh" aria-label="Refresh forecast">
            <RefreshCw size={14} />
          </button>
        </div>
      </div>

      {loading && <div className="fc-loading">Calculating forecast…</div>}
      {error && <div className="fc-error">{error}</div>}

      {!loading && !error && w && (
        <>
          <div className="fc-badges">
            <span className={`fc-badge ${w.basis === "ml" ? "ml" : ""}`}>{modelSummary(data.model, w.basis)}</span>
            <span className={`fc-badge conf-${w.confidence}`}>{CONFIDENCE_TEXT[w.confidence]}</span>
          </div>

          {data.warnings?.length > 0 && (
            <div className="fc-notes">
              {data.warnings.map((m) => (
                <div className="fc-note" key={m}><AlertTriangle size={14} /><span>{m}</span></div>
              ))}
            </div>
          )}

          {!open.length && <div className="fc-empty">No working days in this period, or enrollment data is missing.</div>}

          {open.length > 0 && (
            <>
              {canPredict && (
                <div className="fc-stats">
                  <div className="fc-stat">
                    <span>Predicted waste (usual preparation)</span>
                    <strong>{num(summary.total_predicted_waste_meals)}</strong>
                    <small>meals over {summary.working_days} working day(s) · avg {pct(summary.avg_predicted_waste_rate)}</small>
                  </div>
                  <div className="fc-stat good">
                    <span>Meals you could save</span>
                    <strong>{num(summary.total_potential_savings_meals)}</strong>
                    <small>by preparing the recommended amount</small>
                  </div>
                  <div className="fc-stat">
                    <span>Next open day</span>
                    <strong>{num(open[0].recommended_prepared)}</strong>
                    <small>meals recommended · {dayLabel(open[0].date, open[0].weekday)}</small>
                  </div>
                  <div className="fc-stat">
                    <span>Students expected</span>
                    <strong>{num(open[0].expected_present)}</strong>
                    <small>on {dayLabel(open[0].date, open[0].weekday)}</small>
                  </div>
                </div>
              )}

              {canPredict && (
                <div className="fc-chart-wrap">
                  <div className="fc-legend">
                    <span><i style={{ background: "#d98b6c" }} />Wasted meals · usual preparation</span>
                    <span><i style={{ background: "#4c8878" }} />Wasted meals · recommended preparation</span>
                  </div>
                  <WasteChart
                    rows={open.map((r) => ({
                      label: dayLabel(r.date, r.weekday),
                      usual: r.predicted_waste_meals,
                      recommended: r.waste_meals_at_recommended,
                    }))}
                  />
                </div>
              )}

              <div className="fc-table-wrap">
                <table className="fc-table">
                  <thead>
                    <tr>
                      <th>Day</th>
                      <th>Students expected</th>
                      <th>Recommended to prepare</th>
                      <th>Usual / planned</th>
                      <th>Predicted waste</th>
                      <th>Leftover (kg)</th>
                      <th>Meals saved</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => (
                      r.is_working_day && r.recommended_prepared != null ? (
                        <tr key={r.date}>
                          <td>{dayLabel(r.date, r.weekday)}</td>
                          <td>{num(r.expected_present)}</td>
                          <td className="rec">{num(r.recommended_prepared)}</td>
                          <td>
                            {num(r.planned_prepared)}
                            {r.prepared_basis && (
                              <small>{r.prepared_basis === "meal_plan" ? "from meal plan" : "recent practice"}</small>
                            )}
                          </td>
                          <td>
                            {r.predicted_waste_meals == null ? "—" : (
                              <>
                                {num(r.predicted_waste_meals)} meals
                                <small>{pct(r.predicted_waste_rate)} ({pct(r.waste_rate_lower, 0)}–{pct(r.waste_rate_upper, 0)})</small>
                              </>
                            )}
                          </td>
                          <td>{r.predicted_leftover_kg == null ? "—" : r.predicted_leftover_kg}</td>
                          <td className="save">{r.potential_savings_meals == null ? "—" : num(r.potential_savings_meals)}</td>
                        </tr>
                      ) : (
                        <tr key={r.date} className="closed">
                          <td>{dayLabel(r.date, r.weekday)}</td>
                          <td colSpan={6} style={{ textAlign: "left" }}>
                            {r.is_working_day ? "No forecast" : `School closed (${r.closed_reason})`}
                          </td>
                        </tr>
                      )
                    ))}
                  </tbody>
                </table>
              </div>

              <p className="fc-foot">
                Recommended meals = expected students × the share who normally eat, plus a safety margin that covers about {Math.round((w.service_level || 0.8) * 100)}% of likely demand.
                Ranges show the likely spread of waste. Forecasts improve as more daily attendance and wastage reports are submitted.
              </p>
            </>
          )}
        </>
      )}
    </section>
  );
}

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, ChevronDown, ChevronRight, RefreshCw, TrendingUp } from "lucide-react";
import OrganizationLayout from "../components/organization/OrganizationLayout";
import { getOrganizationWastageForecast, resolveOrganizationId } from "../services/organizationApi";
import WasteChart from "../components/ml/WasteChart";
import ForecastTabs from "../components/ml/ForecastTabs";
import { CONFIDENCE_TEXT, dayLabel, modelSummary, num, pct } from "../components/ml/forecastUtils";
import "../components/ml/forecast.css";

function SchoolForecast({ school, model }) {
  const [open, setOpen] = useState((school.warnings?.length ?? 0) > 0 && school.wastage?.uptake_basis === "assumed");
  const w = school.wastage;
  const s = w.summary || {};

  return (
    <div className="fc-school">
      <button type="button" onClick={() => setOpen(!open)}>
        <div>
          <strong>{school.school_name || `School #${school.school_id}`}</strong>
          <span>
            {school.enrolled_total ? `${num(school.enrolled_total)} students enrolled` : "No enrollment data"}
            {s.total_predicted_waste_meals != null && ` · ${num(s.total_predicted_waste_meals)} meals predicted waste`}
            {s.total_potential_savings_meals != null && ` · ${num(s.total_potential_savings_meals)} could be saved`}
          </span>
        </div>
        <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span className={`fc-badge conf-${w.confidence}`}>{CONFIDENCE_TEXT[w.confidence]}</span>
          {open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
        </span>
      </button>

      {open && (
        <div className="fc-school-body">
          <div className="fc-badges">
            <span className={`fc-badge ${w.basis === "ml" ? "ml" : ""}`}>{modelSummary(model, w.basis)}</span>
          </div>
          {school.warnings?.length > 0 && (
            <div className="fc-notes">
              {school.warnings.map((m) => (
                <div className="fc-note" key={m}><AlertTriangle size={14} /><span>{m}</span></div>
              ))}
            </div>
          )}
          <div className="fc-table-wrap">
            <table className="fc-table">
              <thead>
                <tr>
                  <th>Day</th><th>Students expected</th><th>Recommended to prepare</th>
                  <th>Usual / planned</th><th>Predicted waste</th><th>Leftover (kg)</th><th>Meals saved</th>
                </tr>
              </thead>
              <tbody>
                {w.days.map((r) => (
                  r.is_working_day && r.recommended_prepared != null ? (
                    <tr key={r.date}>
                      <td>{dayLabel(r.date, r.weekday)}</td>
                      <td>{num(r.expected_present)}</td>
                      <td className="rec">{num(r.recommended_prepared)}</td>
                      <td>
                        {num(r.planned_prepared)}
                        {r.prepared_basis && <small>{r.prepared_basis === "meal_plan" ? "from meal plan" : "recent practice"}</small>}
                      </td>
                      <td>
                        {r.predicted_waste_meals == null ? "—" : (
                          <>{num(r.predicted_waste_meals)} meals<small>{pct(r.predicted_waste_rate)}</small></>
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
        </div>
      )}
    </div>
  );
}

export default function OrganizationForecast() {
  const [days, setDays] = useState(7);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const orgId = await resolveOrganizationId();
      setData(await getOrganizationWastageForecast(orgId, days));
    } catch (e) {
      setError(e.message || "Could not load the forecast.");
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => { load(); }, [load]);

  const schools = data?.schools || [];
  const totals = (data?.totals_by_day || []).filter((t) => t.schools_open > 0);
  const sum = (key) => totals.reduce((a, t) => a + (t[key] || 0), 0);
  const first = totals[0];
  const model = data?.model;

  return (
    <OrganizationLayout title="Wastage Forecast" subtitle="Wastage Forecast">
      <main className="fc-page">
        <ForecastTabs />
        <div className="fc-pagehead">
          <div>
            <h1>Wastage Forecast</h1>
            <p>Predicted food waste across your schools, and how many meals to prepare to reduce it.</p>
          </div>
          <div className="fc-controls">
            <div className="fc-seg">
              {[3, 7, 14].map((n) => (
                <button key={n} type="button" className={days === n ? "on" : ""} onClick={() => setDays(n)}>{n} days</button>
              ))}
            </div>
            <button type="button" className="fc-refresh" onClick={load} title="Refresh" aria-label="Refresh forecast">
              <RefreshCw size={14} />
            </button>
          </div>
        </div>

        {loading && <div className="fc-loading">Calculating forecast…</div>}
        {error && <div className="fc-error">{error}</div>}

        {!loading && !error && data && (
          <>
            <div className="fc-badges">
              <span className={`fc-badge ${model?.model_type === "ml" ? "ml" : ""}`}>
                {model?.model_type === "ml"
                  ? modelSummary(model, "ml")
                  : model?.status === "insufficient_data"
                    ? "Learned model not available yet — more wastage reports needed"
                    : "Recent-average estimate"}
              </span>
              {model?.n_samples != null && <span className="fc-badge">Trained on {num(model.n_samples)} daily records</span>}
            </div>

            {schools.length === 0 && (
              <div className="fc-card fc-empty">No active schools are assigned to this organization yet.</div>
            )}

            {schools.length > 0 && (
              <>
                <div className="fc-card">
                  <div className="fc-head">
                    <div className="fc-title">
                      <div className="fc-icon"><TrendingUp size={19} /></div>
                      <div>
                        <h3>All schools combined</h3>
                        <p>{schools.length} active school(s) · next {days} days</p>
                      </div>
                    </div>
                  </div>

                  {!totals.length ? (
                    <div className="fc-empty">No open school days in this period.</div>
                  ) : (
                    <>
                      <div className="fc-stats">
                        <div className="fc-stat">
                          <span>Meals to prepare ({dayLabel(first.date, first.weekday)})</span>
                          <strong>{num(first.recommended_prepared)}</strong>
                          <small>{num(first.expected_present)} students expected · {first.schools_open} school(s) open</small>
                        </div>
                        <div className="fc-stat">
                          <span>Meals to prepare · whole period</span>
                          <strong>{num(sum("recommended_prepared"))}</strong>
                          <small>across all open days</small>
                        </div>
                        <div className="fc-stat">
                          <span>Predicted waste (usual preparation)</span>
                          <strong>{num(sum("predicted_waste_meals"))}</strong>
                          <small>meals</small>
                        </div>
                        <div className="fc-stat good">
                          <span>Meals you could save</span>
                          <strong>{num(sum("potential_savings_meals"))}</strong>
                          <small>by preparing the recommended amount</small>
                        </div>
                      </div>

                      <div className="fc-chart-wrap">
                        <div className="fc-legend">
                          <span><i style={{ background: "#d98b6c" }} />Predicted wasted meals · usual preparation</span>
                          <span><i style={{ background: "#4c8878" }} />After recommended preparation</span>
                        </div>
                        <WasteChart
                          rows={totals.map((t) => ({
                            label: dayLabel(t.date, t.weekday),
                            usual: t.schools_with_waste_forecast ? t.predicted_waste_meals : null,
                            recommended: t.schools_with_waste_forecast
                              ? Math.max(t.predicted_waste_meals - t.potential_savings_meals, 0) : null,
                          }))}
                        />
                      </div>

                      <div className="fc-table-wrap">
                        <table className="fc-table">
                          <thead>
                            <tr>
                              <th>Day</th><th>Schools open</th><th>Students expected</th><th>Recommended to prepare</th>
                              <th>Usual / planned</th><th>Predicted waste (meals)</th><th>Leftover (kg)</th><th>Meals saved</th>
                            </tr>
                          </thead>
                          <tbody>
                            {totals.map((t) => (
                              <tr key={t.date}>
                                <td>{dayLabel(t.date, t.weekday)}</td>
                                <td>{t.schools_open}</td>
                                <td>{num(t.expected_present)}</td>
                                <td className="rec">{num(t.recommended_prepared)}</td>
                                <td>{num(t.planned_prepared)}</td>
                                <td>{t.schools_with_waste_forecast ? num(t.predicted_waste_meals) : "—"}
                                  {t.schools_with_waste_forecast > 0 && t.schools_with_waste_forecast < t.schools_open &&
                                    <small>{t.schools_with_waste_forecast} of {t.schools_open} schools</small>}
                                </td>
                                <td>{t.predicted_leftover_kg == null ? "—" : t.predicted_leftover_kg}</td>
                                <td className="save">{t.schools_with_waste_forecast ? num(t.potential_savings_meals) : "—"}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  )}
                </div>

                <div className="fc-card">
                  <div className="fc-head">
                    <div className="fc-title"><div><h3>By school</h3><p>Select a school to see its day-by-day forecast.</p></div></div>
                  </div>
                  <div className="fc-school-list">
                    {schools.map((s) => <SchoolForecast key={s.school_id} school={s} model={model} />)}
                  </div>
                  <p className="fc-foot">
                    Recommended meals = expected students × the share who normally eat, plus a safety margin covering about 80% of likely demand.
                    Schools with little history get a weaker forecast; this is flagged on each school.
                  </p>
                </div>
              </>
            )}
          </>
        )}
      </main>
    </OrganizationLayout>
  );
}

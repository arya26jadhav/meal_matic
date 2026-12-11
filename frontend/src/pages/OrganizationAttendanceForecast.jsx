import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, ChevronDown, ChevronRight, RefreshCw, Users } from "lucide-react";
import OrganizationLayout from "../components/organization/OrganizationLayout";
import { getOrganizationWastageForecast, resolveOrganizationId } from "../services/organizationApi";
import AttendanceChart from "../components/ml/AttendanceChart";
import ForecastTabs from "../components/ml/ForecastTabs";
import { CONFIDENCE_TEXT, dayLabel, num, pct } from "../components/ml/forecastUtils";
import "../components/ml/forecast.css";

// Short text describing how the attendance numbers were produced.
function basisText(model, basis) {
  if (basis === "ml" && model?.model_type === "ml") {
    const mae = model.metrics?.mae_pct_points;
    return `Learned model${mae != null ? ` · typically off by about ${mae} percentage points` : ""}`;
  }
  if (basis === "school_recent_average") return "Recent-average estimate (not enough data for a learned model yet)";
  if (basis === "org_average") return "Estimated from organization sibling schools (no attendance recorded here yet)";
  if (basis === "all_schools_average") return "Estimated from other schools (no attendance recorded here yet)";
  return "Fallback default attendance rate in use (no attendance history yet)";
}

function SchoolAttendance({ school, model }) {
  const [open, setOpen] = useState(school.attendance_basis === "assumed" || (school.warnings?.length ?? 0) > 0);
  const rows = school.attendance || [];
  const firstOpen = rows.find((r) => r.is_working_day && r.predicted_present != null && r.enrolled);
  const conf = school.attendance_confidence || "low";
  const hasFallbackWarning = (school.warnings || []).some((w) => w.toLowerCase().includes("default"));

  return (
    <div className="fc-school">
      <button type="button" onClick={() => setOpen(!open)}>
        <div>
          <strong>{school.school_name || `School #${school.school_id}`}</strong>
          <span>
            {school.enrolled_total ? `${num(school.enrolled_total)} students enrolled` : "No enrollment data"}
            {firstOpen && ` · about ${num(firstOpen.predicted_present)} expected ${dayLabel(firstOpen.date, firstOpen.weekday)}`}
            {` · ${school.attendance_history_days ?? 0} day(s) of history`}
          </span>
        </div>
        <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {hasFallbackWarning && <span className="fc-badge conf-low">Default in use</span>}
          <span className={`fc-badge conf-${conf}`}>{CONFIDENCE_TEXT[conf]}</span>
          {open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
        </span>
      </button>

      {open && (
        <div className="fc-school-body">
          <div className="fc-badges">
            <span className={`fc-badge ${school.attendance_basis === "ml" ? "ml" : ""}`}>
              {basisText(model, school.attendance_basis)}
            </span>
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
                  <th>Day</th><th>Enrolled</th><th>Students expected</th>
                  <th>Likely range</th><th>Attendance rate</th><th>Recorded</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  r.is_working_day && r.predicted_present != null && r.enrolled ? (
                    <tr key={r.date}>
                      <td>{dayLabel(r.date, r.weekday)}</td>
                      <td>{num(r.enrolled)}</td>
                      <td className="rec">{num(r.predicted_present)}</td>
                      <td>{num(r.lower)} – {num(r.upper)}</td>
                      <td>{pct(r.predicted_rate, 0)}</td>
                      <td>{r.actual_present == null ? "—" : num(r.actual_present)}</td>
                    </tr>
                  ) : (
                    <tr key={r.date} className="closed">
                      <td>{dayLabel(r.date, r.weekday)}</td>
                      <td colSpan={5} style={{ textAlign: "left" }}>
                        {!r.is_working_day
                          ? `School closed (${r.closed_reason})`
                          : "No forecast (enrollment data missing)"}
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

// Presentational part: everything shown once the data has loaded.
export function AttendanceForecastContent({ data, days }) {
  const schools = data?.schools || [];
  const model = data?.attendance_model;

  // Combine every school's day-by-day attendance forecast.
  const totals = useMemo(() => {
    const map = {};
    for (const s of schools) {
      for (const r of s.attendance || []) {
        if (!map[r.date]) {
          map[r.date] = { date: r.date, weekday: r.weekday, schools_open: 0, enrolled: 0, expected: 0, lower: 0, upper: 0 };
        }
        const t = map[r.date];
        if (!r.is_working_day || r.predicted_present == null || !r.enrolled) continue;
        t.schools_open += 1;
        t.enrolled += r.enrolled;
        t.expected += r.predicted_present;
        t.lower += r.lower ?? r.predicted_present;
        t.upper += r.upper ?? r.predicted_present;
      }
    }
    return Object.values(map).sort((a, b) => a.date.localeCompare(b.date));
  }, [schools]);

  const openDays = totals.filter((t) => t.schools_open > 0);
  const first = openDays[0];
  const avg = openDays.length ? Math.round(openDays.reduce((a, t) => a + t.expected, 0) / openDays.length) : null;
  const weakSchools = schools.filter((s) => (s.attendance_confidence || "low") === "low").length;

  return (
    <>
      <div className="fc-badges">
        <span className={`fc-badge ${model?.model_type === "ml" ? "ml" : ""}`}>
          {model?.model_type === "ml"
            ? basisText(model, "ml")
            : model?.status === "insufficient_data"
              ? "Learned model not available yet — more attendance reports needed"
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
                <div className="fc-icon"><Users size={19} /></div>
                <div>
                  <h3>All schools combined</h3>
                  <p>{schools.length} active school(s) · next {days} days</p>
                </div>
              </div>
            </div>

            {!first ? (
              <div className="fc-empty">No forecast available for this period. Schools may be closed, or enrollment data is missing.</div>
            ) : (
              <>
                <div className="fc-stats">
                  <div className="fc-stat">
                    <span>Students expected ({dayLabel(first.date, first.weekday)})</span>
                    <strong>{num(first.expected)}</strong>
                    <small>of {num(first.enrolled)} enrolled · {first.schools_open} school(s) open</small>
                  </div>
                  <div className="fc-stat">
                    <span>Expected attendance rate</span>
                    <strong>{first.enrolled ? pct(first.expected / first.enrolled, 0) : "—"}</strong>
                    <small>{dayLabel(first.date, first.weekday)}</small>
                  </div>
                  <div className="fc-stat">
                    <span>Average per open day</span>
                    <strong>{num(avg)}</strong>
                    <small>students · {openDays.length} open day(s)</small>
                  </div>
                  <div className={`fc-stat ${weakSchools ? "" : "good"}`}>
                    <span>Schools with a weak forecast</span>
                    <strong>{weakSchools}</strong>
                    <small>{weakSchools ? "need more attendance reports" : "all have enough history"}</small>
                  </div>
                </div>

                <div className="fc-chart-wrap">
                  <div className="fc-legend">
                    <span><i style={{ background: "#4c8878" }} />Students expected</span>
                    <span><i style={{ background: "#31524a", height: 2, borderRadius: 0, verticalAlign: 3 }} />Likely range</span>
                  </div>
                  <AttendanceChart
                    rows={totals.map((t) => ({
                      label: dayLabel(t.date, t.weekday),
                      expected: t.schools_open ? t.expected : null,
                      lower: t.schools_open ? t.lower : null,
                      upper: t.schools_open ? t.upper : null,
                    }))}
                  />
                </div>

                <div className="fc-table-wrap">
                  <table className="fc-table">
                    <thead>
                      <tr>
                        <th>Day</th><th>Schools open</th><th>Enrolled</th>
                        <th>Students expected</th><th>Likely range</th><th>Attendance rate</th>
                      </tr>
                    </thead>
                    <tbody>
                      {totals.map((t) => (
                        t.schools_open ? (
                          <tr key={t.date}>
                            <td>{dayLabel(t.date, t.weekday)}</td>
                            <td>{t.schools_open}</td>
                            <td>{num(t.enrolled)}</td>
                            <td className="rec">{num(t.expected)}</td>
                            <td>{num(t.lower)} – {num(t.upper)}</td>
                            <td>{pct(t.expected / t.enrolled, 0)}</td>
                          </tr>
                        ) : (
                          <tr key={t.date} className="closed">
                            <td>{dayLabel(t.date, t.weekday)}</td>
                            <td colSpan={5} style={{ textAlign: "left" }}>All schools closed or no forecast</td>
                          </tr>
                        )
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="fc-foot">
                  The combined range adds up each school's own range, so the real range is usually narrower.
                </p>
              </>
            )}
          </div>

          <div className="fc-card">
            <div className="fc-head">
              <div className="fc-title"><div><h3>By school</h3><p>Select a school to see its day-by-day forecast.</p></div></div>
            </div>
            <div className="fc-school-list">
              {schools.map((s) => <SchoolAttendance key={s.school_id} school={s} model={model} />)}
            </div>
            <p className="fc-foot">
              Forecasts use each school's submitted daily attendance and its enrollment. Schools with little history get a weaker forecast; this is flagged on each school.
            </p>
          </div>
        </>
      )}
    </>
  );
}

export default function OrganizationAttendanceForecast() {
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

  return (
    <OrganizationLayout title="Attendance Forecast" subtitle="Attendance Forecast">
      <main className="fc-page">
        <ForecastTabs />
        <div className="fc-pagehead">
          <div>
            <h1>Attendance Forecast</h1>
            <p>How many students are expected to attend across your schools in the coming days.</p>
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
        {!loading && !error && data && <AttendanceForecastContent data={data} days={days} />}
      </main>
    </OrganizationLayout>
  );
}

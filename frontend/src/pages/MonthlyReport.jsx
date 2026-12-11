import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Users,
  Leaf,
  Utensils,
  BarChart3,
  Recycle,
  Bell,
  ChevronDown,
  CalendarDays,
  Building2,
  RefreshCw,
  Download,
  FileText,
  FileSpreadsheet,
  Printer,
  Check,
  TrendingUp,
  TrendingDown,
  ClipboardList,
  CircleUserRound,
} from "lucide-react";
import AppSidebar from "../components/AppSidebar";
import SchoolTopbar from "../components/SchoolTopbar";
import { useSchoolProfile } from "../components/SchoolGuard";
import { getMonthlyReport, getUserId } from "../services/apiService";

import "../styles/monthlyReport.css";

const fmtInt = (n) => (n == null ? "—" : Number(n).toLocaleString("en-IN"));
const fmtPct = (n) => (n == null ? "—" : `${n}%`);
const fmtNum = (n, unit = "") => (n == null ? "—" : `${n}${unit}`);

// Last 12 months, newest first, as { value: "YYYY-MM", label: "October 2026" }.
function monthOptions() {
  const out = [];
  const now = new Date();
  for (let i = 0; i < 12; i++) {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
    out.push({
      value: `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`,
      label: d.toLocaleDateString("en-GB", { month: "long", year: "numeric" }),
    });
  }
  return out;
}

// "vs. last month" line. `lowerIsBetter` flips the colour for wastage.
function Delta({ now, before, unit = "", lowerIsBetter = false, digits = 1 }) {
  if (now == null || before == null) {
    return <small className="neutral"><em>no data last month</em></small>;
  }
  const diff = Number((now - before).toFixed(digits));
  if (diff === 0) return <small className="neutral"><em>same as last month</em></small>;
  const up = diff > 0;
  const good = lowerIsBetter ? !up : up;
  const Icon = up ? TrendingUp : TrendingDown;
  return (
    <small className={good ? "positive" : "negative"}>
      <Icon size={11} />
      {Math.abs(diff)}{unit}
      <em>vs. last month</em>
    </small>
  );
}

const MonthlyReport = () => {
  const months = useMemo(monthOptions, []);
  const [month, setMonth] = useState(months[0].value);
  const { school: profile } = useSchoolProfile();
  const school = profile?.school_name || "Your School";
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    const userId = getUserId();
    if (!userId) {
      setError("No logged-in user found.");
      setLoading(false);
      return Promise.resolve();
    }
    setLoading(true);
    return getMonthlyReport(userId, month)
      .then((data) => { setReport(data); setError(""); })
      .catch((err) => { setReport(null); setError(err.message); })
      .finally(() => setLoading(false));
  }, [month]);

  useEffect(() => { load(); }, [load]);

  const cur = report?.current;
  const prev = report?.previous;
  const monthLabel = months.find((m) => m.value === month)?.label || month;
  const mealTypes = cur?.meal_plan?.by_type || [];
  const typeTotal = mealTypes.reduce((t, r) => t + r.expected_meals, 0);
  const participation = cur?.participation_pct;
  const generatedOn = report?.generated_on
    ? new Date(`${report.generated_on}T00:00:00`).toLocaleDateString("en-GB", {
        day: "2-digit", month: "short", year: "numeric",
      })
    : "—";
  const trendMax = Math.max(1, ...(report?.wastage_trend || []).map((t) => t.wastage_pct || 0));

  const handleDownloadCsv = () => {
    if (!report) return;
    const w = cur.wastage;
    const rows = [
      ["Monthly Nutrition & Meal Report"], ["School", school], ["Month", monthLabel], [],
      ["Metric", "Value"],
      ["Meals served", cur.meals_served ?? ""],
      ["Meals served source", cur.meals_source ?? ""],
      ["Students enrolled", report.enrolled ?? ""],
      ["Avg students present per day", cur.avg_daily_present ?? ""],
      ["Participation %", cur.participation_pct ?? ""],
      ["Working days", cur.working_days],
      ["Days attendance submitted", cur.days_reported],
      ["Reporting compliance %", cur.reporting_compliance ?? ""],
      ["Meals prepared", w.prepared_meals ?? ""],
      ["Wasted meals", w.wasted_meals ?? ""],
      ["Leftover food (kg)", w.leftover_kg ?? ""],
      ["Wastage %", w.wastage_pct ?? ""],
      ["Avg calories per meal", cur.meal_plan.avg_calories ?? ""],
      ["Avg protein per meal (g)", cur.meal_plan.avg_protein ?? ""],
      [], ["Meal type", "Days planned", "Expected meals"],
      ...mealTypes.map((r) => [r.meal_type, r.days, r.expected_meals]),
    ];
    const csv = rows
      .map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(","))
      .join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `monthly-report-${month}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // PDF = the browser's "Save as PDF" print destination.
  const handlePrint = () => window.print();

  return (
    <div className="monthly-page">

      {/* ==================================================
          SIDEBAR
      ================================================== */}

      <AppSidebar />


      {/* ==================================================
          MAIN
      ================================================== */}

      <main className="monthly-main school-main">

        {/* HEADER */}

        <SchoolTopbar />


        {/* ==================================================
            CONTENT
        ================================================== */}

        <div className="monthly-content school-content">


          {/* ==================================================
              TITLE / HERO
          ================================================== */}

          <section className="monthly-hero">

            <div className="monthly-hero-text">

              <div className="monthly-eyebrow">
                MONTHLY REPORTS
              </div>

              <h1>Monthly Report</h1>

              <p>
                View and download your monthly meal and nutrition
                report. This report provides a summary of meals served,
                student participation, wastage and overall nutrition impact.
              </p>

            </div>


            {/* Decorative report illustration */}

            <div className="monthly-illustration">

              <div className="report-paper">

                <div className="report-paper-title">
                  Monthly Report
                </div>

                <div className="report-paper-lines">
                  <span></span>
                  <span></span>
                  <span></span>
                </div>

                <div className="report-mini-chart">
                  <i></i>
                  <i></i>
                  <i></i>
                </div>

              </div>

              <div className="illustration-leaves">
                ♧
              </div>

              <div className="illustration-heart">
                ♥
              </div>

            </div>

          </section>


          {/* ==================================================
              REPORT FILTER
          ================================================== */}

          <section className="report-filter-card">

            {/* MONTH */}

            <div className="filter-box">

              <div className="filter-icon">
                <CalendarDays size={17} />
              </div>

              <div className="filter-content">

                <label>Month</label>

                <div className="filter-select">

                  <select
                    value={month}
                    onChange={(e) => setMonth(e.target.value)}
                  >
                    {months.map((m) => (
                      <option key={m.value} value={m.value}>{m.label}</option>
                    ))}
                  </select>

                  <ChevronDown size={14} />

                </div>

              </div>

            </div>


            <div className="filter-divider"></div>


            {/* SCHOOL */}

            <div className="filter-box">

              <div className="filter-icon">
                <Building2 size={17} />
              </div>

              <div className="filter-content">

                <label>School</label>

                <div className="filter-select">

                  <select value={school} disabled>
                    <option>{school}</option>
                  </select>

                  <ChevronDown size={14} />

                </div>

              </div>

            </div>


            {/* GENERATE */}

            <button
              className="generate-button"
              onClick={load}
              disabled={loading}
            >
              <RefreshCw size={15} className={loading ? "spin" : ""} />
              {loading ? "Loading..." : "Refresh Report"}
            </button>

          </section>


          {/* ==================================================
              KPI CARDS
          ================================================== */}

          {error && <div className="report-status error">{error}</div>}
          {loading && !report && <div className="report-status">Loading report…</div>}

          <section className="kpi-grid">

            <div className="kpi-card meals">
              <div className="kpi-icon"><Utensils size={18} /></div>
              <div className="kpi-info">
                <span>Total Meals Served</span>
                <strong>{fmtInt(cur?.meals_served)}</strong>
                <Delta now={cur?.meals_served} before={prev?.meals_served} digits={0} />
              </div>
            </div>

            <div className="kpi-card students">
              <div className="kpi-icon"><Users size={18} /></div>
              <div className="kpi-info">
                <span>Avg. Students / Day</span>
                <strong>{fmtInt(cur?.avg_daily_present)}</strong>
                <Delta now={cur?.avg_daily_present} before={prev?.avg_daily_present} digits={0} />
              </div>
            </div>

            <div className="kpi-card wastage">
              <div className="kpi-icon"><Recycle size={18} /></div>
              <div className="kpi-info">
                <span>Food Wastage</span>
                <strong>{fmtPct(cur?.wastage?.wastage_pct)}</strong>
                <Delta now={cur?.wastage?.wastage_pct} before={prev?.wastage?.wastage_pct} unit="%" lowerIsBetter />
              </div>
            </div>

            <div className="kpi-card nutrition">
              <div className="kpi-icon"><Leaf size={18} /></div>
              <div className="kpi-info">
                <span>Avg. Calories / Meal</span>
                <strong>{cur?.meal_plan?.avg_calories == null ? "—" : `${Math.round(cur.meal_plan.avg_calories)} kcal`}</strong>
                <Delta now={cur?.meal_plan?.avg_calories} before={prev?.meal_plan?.avg_calories} digits={0} />
              </div>
            </div>

            <div className="kpi-card compliance">
              <div className="kpi-icon"><CalendarDays size={18} /></div>
              <div className="kpi-info">
                <span>Attendance Reporting</span>
                <strong>{fmtPct(cur?.reporting_compliance)}</strong>
                <Delta now={cur?.reporting_compliance} before={prev?.reporting_compliance} unit="%" />
              </div>
            </div>

          </section>


          <section className="report-layout">

            <div className="report-preview-card">

              <div className="section-title">
                <BarChart3 size={16} />
                <span>Monthly Report Preview</span>
              </div>

              <div className="report-document">

                <div className="document-header">
                  <div className="document-logo">
                    <div><Leaf size={13} /></div>
                    <strong>EDI</strong>
                  </div>
                  <div className="document-title">
                    <h2>Monthly Nutrition & Meal Report</h2>
                    <span>{school}</span>
                  </div>
                  <div className="document-date">{monthLabel}</div>
                </div>

                <div className="document-grid">

                  {/* 1. MEAL SUMMARY */}
                  <div className="document-box">
                    <h3><Utensils size={13} />1. Meal Summary</h3>
                    <table>
                      <thead>
                        <tr><th>Meal Type</th><th>Days Planned</th><th>Expected Meals</th></tr>
                      </thead>
                      <tbody>
                        {mealTypes.length === 0 && (
                          <tr><td colSpan={3}>No meals were planned this month</td></tr>
                        )}
                        {mealTypes.map((r) => (
                          <tr key={r.meal_type}>
                            <td>{r.meal_type}</td>
                            <td>{r.days}</td>
                            <td>{fmtInt(r.expected_meals)} ({typeTotal ? Math.round((r.expected_meals / typeTotal) * 100) : 0}%)</td>
                          </tr>
                        ))}
                        <tr className="total-row">
                          <td>Meals served</td>
                          <td>{cur?.wastage?.days_logged ?? 0} days logged</td>
                          <td>{fmtInt(cur?.meals_served)}</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>

                  {/* 2. PARTICIPATION */}
                  <div className="document-box">
                    <h3><CircleUserRound size={13} />2. Student Participation</h3>
                    <div className="participation-content">
                      <div
                        className="donut-chart"
                        style={{
                          background: `conic-gradient(#13966e 0deg ${((participation || 0) * 3.6).toFixed(0)}deg, #d7e9df ${((participation || 0) * 3.6).toFixed(0)}deg 360deg)`,
                        }}
                      >
                        <div><strong>{fmtPct(participation)}</strong></div>
                      </div>
                      <div className="participation-details">
                        <div><span>Students Enrolled</span><strong>{fmtInt(report?.enrolled)}</strong></div>
                        <div><span>Avg. Present / Day</span><strong>{fmtInt(cur?.avg_daily_present)}</strong></div>
                        <div><span>Days Reported</span><strong>{cur ? `${cur.days_reported} / ${cur.working_days_to_date}` : "—"}</strong></div>
                      </div>
                    </div>
                  </div>

                  {/* 3. NUTRITION */}
                  <div className="document-box">
                    <h3><Leaf size={13} />3. Nutrition (per meal)</h3>
                    <div className="metric-list">
                      <div><span>Avg. Calories</span><strong>{fmtNum(cur?.meal_plan?.avg_calories == null ? null : Math.round(cur.meal_plan.avg_calories), " kcal")}</strong></div>
                      <div><span>Avg. Protein</span><strong>{fmtNum(cur?.meal_plan?.avg_protein, " g")}</strong></div>
                      <div><span>Avg. Carbohydrates</span><strong>{fmtNum(cur?.meal_plan?.avg_carbohydrates, " g")}</strong></div>
                      <div><span>Avg. Fat</span><strong>{fmtNum(cur?.meal_plan?.avg_fat, " g")}</strong></div>
                    </div>
                  </div>

                  {/* 4. WASTAGE */}
                  <div className="document-box">
                    <h3><Recycle size={13} />4. Food Wastage</h3>
                    <div className="wastage-document-content">
                      <div className="wastage-metrics">
                        <div><span>Meals Prepared</span><strong>{fmtInt(cur?.wastage?.prepared_meals)}</strong></div>
                        <div><span>Meals Wasted</span><strong>{fmtInt(cur?.wastage?.wasted_meals)}</strong></div>
                        <div><span>Leftover Food</span><strong>{fmtNum(cur?.wastage?.leftover_kg, " kg")}</strong></div>
                        <div><span>Wastage Percentage</span><strong>{fmtPct(cur?.wastage?.wastage_pct)}</strong></div>
                      </div>
                      <div className="mini-chart">
                        <span className="mini-chart-title">Wastage Trend (6 mo)</span>
                        <div className="bars">
                          {(report?.wastage_trend || []).map((t, i, arr) => (
                            <div className="bar-column" key={t.month}>
                              <div
                                className={`bar ${i === arr.length - 1 ? "current" : ""}`}
                                title={t.wastage_pct == null ? "no data" : `${t.wastage_pct}%`}
                                style={{ height: `${t.wastage_pct == null ? 2 : Math.max(3, (t.wastage_pct / trendMax) * 45)}px` }}
                              ></div>
                              <small>{t.label}</small>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  </div>

                </div>

                <div className="document-footer">
                  <span>♧ Better nutrition today, healthier tomorrow.</span>
                  <span>Generated on: {generatedOn}</span>
                </div>

              </div>

            </div>


            {/* ==================================================
                DOWNLOAD PANEL
            ================================================== */}

            <aside className="download-card">

              <div className="download-title">

                <Download size={16} />

                <span>Download Report</span>

              </div>

              <p>
                Get the monthly report in your preferred
                format.
              </p>


              {/* PDF */}

              <button
                className="download-button primary"
                onClick={handlePrint}
              >

                <FileText size={17} />

                <span>Download PDF</span>

                <Download size={14} />

              </button>


              {/* EXCEL */}

              <button
                className="download-button"
                onClick={handleDownloadCsv}
                disabled={!report}
              >

                <FileSpreadsheet size={17} />

                <span>Download Excel (CSV)</span>

                <Download size={14} />

              </button>


              {/* PRINT */}

              <button
                className="download-button"
                onClick={handlePrint}
              >

                <Printer size={17} />

                <span>Print Report</span>

                <Download size={14} />

              </button>


              {/* INCLUDED */}

              <div className="report-includes">

                <div className="includes-title">
                  <ClipboardList size={14} />
                  Report Includes
                </div>


                <div className="include-item">
                  <Check size={12} />
                  <span>Meal summary & distribution</span>
                </div>

                <div className="include-item">
                  <Check size={12} />
                  <span>Student participation</span>
                </div>

                <div className="include-item">
                  <Check size={12} />
                  <span>Nutrition per meal</span>
                </div>

                <div className="include-item">
                  <Check size={12} />
                  <span>Food wastage analysis</span>
                </div>

                <div className="include-item">
                  <Check size={12} />
                  <span>Overall performance summary</span>
                </div>

              </div>

            </aside>

          </section>

        </div>

      </main>

    </div>
  );
};

export default MonthlyReport;
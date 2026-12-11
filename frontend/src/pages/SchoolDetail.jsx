import { Fragment, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft, MapPin, Users, CalendarCheck, ShieldCheck, Leaf, Utensils, Home,
  FileText, Landmark, CircleCheck, TriangleAlert, Clock, Download, ArrowRight,
  BarChart3, Sprout, Truck, Camera, FileDown,
} from "lucide-react";
import GovernmentLayout from "../components/GovernmentLayout";
import ScoreRing from "../components/ScoreRing";
import { getSchool, washroomImageUrl, washroomReportUrl } from "../services/governmentMonitoringApi";
import { downloadFile } from "../utils/download";
import LoadError from "../components/LoadError";
import { downloadCsv } from "../utils/csv";
import "./SchoolDetail.css";

const TABS = [
  { name: "Overview", icon: Home },
  { name: "Attendance", icon: Users },
  { name: "Meal Delivery", icon: Utensils },
  { name: "Nutrition", icon: Leaf },
  { name: "Compliance", icon: ShieldCheck },
  { name: "Washroom", icon: Camera },
  { name: "Reports", icon: FileText },
];

const ALERT_ICON = { nutrition: Leaf, quality: ShieldCheck, delivery: Truck, attendance: CalendarCheck };

const SERIES = [
  { key: "attendance", label: "Attendance", color: "#0f5c43" },
  { key: "nutrition", label: "Nutrition", color: "#8fd1b0" },
  { key: "compliance", label: "Meal Quality", color: "#2fa874" },
];

// Lines break where a week has no record (null). Nothing is invented.
function PerformanceChart({ data }) {
  const W = 520, H = 230, L = 42, R = 12, T = 14, B = 30;
  const n = data.labels.length;
  const x = (i) => L + (i * (W - L - R)) / Math.max(1, n - 1);
  const y = (v) => T + (1 - v / 100) * (H - T - B);
  const runs = (arr) => {
    const out = [];
    let cur = [];
    arr.forEach((v, i) => {
      if (v == null) { if (cur.length) out.push(cur); cur = []; }
      else cur.push([x(i), y(v)]);
    });
    if (cur.length) out.push(cur);
    return out;
  };
  const hasAny = SERIES.some(({ key }) => data[key].some((v) => v != null));
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="sd-chart" role="img" aria-label="Attendance, nutrition and meal quality by week">
        {[0, 25, 50, 75, 100].map((g) => (
          <g key={g}>
            <line x1={L} x2={W - R} y1={y(g)} y2={y(g)} stroke="#e3ebe7" />
            <text x={L - 8} y={y(g)} textAnchor="end" dominantBaseline="central" fontSize="11" fill="#5f7a6f">{g}%</text>
          </g>
        ))}
        {data.labels.map((l, i) => (
          <text key={`${l}-${i}`} x={x(i)} y={H - 8} textAnchor="middle" fontSize="11" fill="#5f7a6f">{l}</text>
        ))}
        {SERIES.map(({ key, color }) => (
          <g key={key}>
            {runs(data[key]).map((r, k) => (
              <polyline key={k} fill="none" stroke={color} strokeWidth="2.5" strokeLinejoin="round"
                points={r.map(([a, b]) => `${a},${b}`).join(" ")} />
            ))}
            {data[key].map((v, i) => (v == null ? null : <circle key={i} cx={x(i)} cy={y(v)} r="3.5" fill={color} />))}
          </g>
        ))}
      </svg>
      {!hasAny && <p className="sd-note">No weekly records yet for this school.</p>}
    </div>
  );
}

const NONE = (n) => <p className="gx-placeholder">No {n} recorded for this school yet.</p>;

function Table({ head, rows }) {
  return (
    <section className="gx-card">
      <div className="sd-scroll" style={{ overflowX: "auto" }}>
        <table style={{ width: "100%" }}>
          <thead><tr>{head.map((h) => <th key={h} style={{ textAlign: "left", padding: "8px 10px" }}>{h}</th>)}</tr></thead>
          <tbody>
            {rows.map((r, i) => (<tr key={i}>{r.map((c, j) => <td key={j} style={{ padding: "8px 10px" }}>{c ?? "—"}</td>)}</tr>))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

const fmtWhen = (iso) =>
  iso ? new Date(iso).toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "not recorded";

function WashroomTab({ school }) {
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const w = school.washroom;
  if (!w?.summary) return NONE("washroom records");
  const sum = w.summary;

  const report = async () => {
    try { setBusy(true); setErr(""); await downloadFile(washroomReportUrl(school.id), "washroom-report.pdf"); }
    catch (e) { setErr(e.message); } finally { setBusy(false); }
  };

  return (
    <>
      <section className="gx-card" style={{ marginBottom: 14, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div>
          <strong>{sum.requiredCovered} of {sum.requiredTotal}</strong> required areas covered · {sum.total} geotagged photo{sum.total === 1 ? "" : "s"}{" "}
          <span className={`gx-pill ${sum.complete ? "ok" : "warn"}`}>{sum.complete ? "Complete" : "Incomplete"}</span>
          {sum.missing?.length > 0 && <div style={{ marginTop: 6, fontSize: 13, opacity: .75 }}>Missing: {sum.missing.join(", ")}</div>}
          {sum.flagged > 0 && <div style={{ marginTop: 4, fontSize: 13, color: "#a77408" }}>{sum.flagged} photo(s) flagged for review</div>}
        </div>
        <button className="gx-btn" onClick={report} disabled={busy || !sum.total}><FileDown size={16} /> {busy ? "Preparing…" : "Download report (PDF)"}</button>
      </section>
      {err && <p className="gx-state">{err}</p>}
      {!w.photos?.length ? NONE("washroom photos") : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))", gap: 14 }}>
          {w.photos.map((p) => (
            <section key={p.id} className="gx-card" style={{ padding: 0, overflow: "hidden" }}>
              <a href={washroomImageUrl(school.id, p.id)} target="_blank" rel="noreferrer">
                <img src={washroomImageUrl(school.id, p.id)} alt={p.areaLabel} loading="lazy" style={{ display: "block", width: "100%", height: 170, objectFit: "cover" }} />
              </a>
              <div style={{ padding: "10px 12px 12px", fontSize: 12.5, display: "flex", flexDirection: "column", gap: 4 }}>
                <strong style={{ fontSize: 14 }}>{p.areaLabel}</strong>
                <span><MapPin size={12} /> <a href={p.mapUrl} target="_blank" rel="noreferrer">{p.latitude.toFixed(5)}, {p.longitude.toFixed(5)}</a></span>
                <span><Clock size={12} /> Taken {fmtWhen(p.takenAt)}</span>
                {p.distanceM != null && <span>{p.distanceM} m from school</span>}
                {p.note && <em>{p.note}</em>}
                {p.flags.length
                  ? p.flags.map((f) => <span key={f} style={{ color: "#a77408" }}><TriangleAlert size={12} /> {f}</span>)
                  : <span style={{ color: "#1c7a4f" }}><CircleCheck size={12} /> No flags</span>}
              </div>
            </section>
          ))}
        </div>
      )}
    </>
  );
}

function NutritionTab({ school, days, onDaysChange }) {
  const summary = school.nutritionSummary || {};
  const readableDate = (iso) => iso
    ? new Date(`${iso}T12:00:00`).toLocaleDateString("en-IN", {
      weekday: "short", day: "2-digit", month: "short", year: "numeric",
    })
    : "—";
  const qualityText = summary.qualityStatus === "No verification data"
    ? "No verification data"
    : summary.quality == null
      ? "Not enough data"
      : `${summary.quality}%`;
  const weeklyRows = (school.nutritionHistory || []).map((week) => [
    week.period,
    week.nutrition == null ? "No data" : `${week.nutrition}%`,
    week.quality == null ? "No expected meal days" : `${week.quality}%`,
    week.overall == null ? "Not enough data" : `${week.overall}%`,
  ]);

  return (
    <>
      <section className="gx-card" style={{ marginBottom: 14 }}>
        <label htmlFor="nutrition-period" style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <strong>Rolling period</strong>
          <select
            id="nutrition-period"
            value={days}
            onChange={(event) => onDaysChange(Number(event.target.value))}
            style={{ padding: "7px 10px", borderRadius: 8, border: "1px solid #d5e1db", background: "#fff" }}
          >
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
          </select>
          <span>{readableDate(summary.periodStart)} – {readableDate(summary.periodEnd)}</span>
        </label>
        <div style={{ display: "flex", gap: 24, flexWrap: "wrap", marginTop: 16 }}>
          <div><small>Nutrition</small><br /><strong>{summary.nutrition == null ? "No data yet" : `${summary.nutrition}%`}</strong><br /><small>{summary.nutritionStatus || "Not enough data"}</small></div>
          <div><small>Meal Quality</small><br /><strong>{qualityText}</strong><br /><small>{summary.qualityStatus || "Not enough data"}</small></div>
          <div><small>Overall</small><br /><strong>{summary.overall == null ? "Not enough data" : `${summary.overall}%`}</strong></div>
          <div><small>{summary.lastUpdated ? `Last updated ${readableDate(summary.lastUpdated)}` : "Last updated —"}</small></div>
        </div>
      </section>
      {weeklyRows.length
        ? <Table head={["Week", "Nutrition", "Meal Quality", "Overall"]} rows={weeklyRows} />
        : <p className="gx-placeholder">No data yet for this period.</p>}
    </>
  );
}

function TabTable({ tab, school, days, onDaysChange }) {
  if (tab === "Washroom") return <WashroomTab school={school} />;
  if (tab === "Attendance") {
    return school.attendanceLog?.length
      ? <Table head={["Date", "Students present", "Attendance rate"]} rows={school.attendanceLog.map((a) => [a.date, a.present, a.rate == null ? null : `${a.rate}%`])} />
      : NONE("attendance");
  }
  if (tab === "Meal Delivery") {
    return school.deliveries?.length
      ? <Table head={["Date", "Status", "Delay (days)", "Shortage", "Compliance"]} rows={school.deliveries.map((d) => [d.date, d.status, d.delayDays, d.shortage, d.compliance == null ? null : `${d.compliance}%`])} />
      : NONE("deliveries");
  }
  if (tab === "Nutrition") {
    return <NutritionTab school={school} days={days} onDaysChange={onDaysChange} />;
  }
  if (tab === "Compliance") {
    return <Table head={["Check", "Result"]} rows={school.compliance.map((c) => [c.label, c.status || (c.ok ? "Compliant" : "Needs Attention")])} />;
  }
  return <ReportsTab school={school} />;
}

function ReportsTab({ school }) {
  return (
    <section className="gx-card">
      <p className="sd-note" style={{ marginTop: 0 }}>Each report downloads as a CSV built from this school's records.</p>
      <ul className="sd-reports">
        {school.reports.map((r) => (
          <li key={r.title}>
            <FileText size={18} className="gx-ico" />
            <div><strong>{r.title}</strong><small>{r.period}</small></div>
            <button className="gx-btn outline" onClick={() => downloadReport(school, r)}><Download size={14} /> Download CSV</button>
          </li>
        ))}
      </ul>
    </section>
  );
}

// Each report downloads as a CSV built from the school's real data.
function downloadReport(school, report) {
  const name = `${school.code || school.id}-${report.title.toLowerCase().replace(/[^a-z]+/g, "-")}.csv`;
  if (/attendance/i.test(report.title)) {
    return downloadCsv(name, [["Date", "date"], ["Students present", "present"], ["Attendance rate %", "rate"]], school.attendanceLog || []);
  }
  if (/delivery/i.test(report.title)) {
    return downloadCsv(name, [["Date", "date"], ["Status", "status"], ["Delay (days)", "delayDays"], ["Shortage", "shortage"], ["Compliance %", "compliance"]], school.deliveries || []);
  }
  if (/nutrition/i.test(report.title)) {
    return downloadCsv(name, [["Period", "period"], ["Nutrition %", "nutrition"], ["Quality %", "quality"], ["Overall %", "overall"]], school.nutritionHistory || []);
  }
  const p = school.performance;
  return downloadCsv(name, [["Week", "m"], ["Attendance %", "a"], ["Nutrition %", "n"], ["Meal Quality %", "c"]],
    p.labels.map((m, i) => ({ m, a: p.attendance[i], n: p.nutrition[i], c: p.compliance[i] })));
}

export default function SchoolDetail() {
  const { id } = useParams();
  const [school, setSchool] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState("Overview");
  const [days, setDays] = useState(30);

  const load = () => {
    setLoading(true);
    setError(null);
    getSchool(id, days)
      .then((d) => setSchool(d))
      .catch((e) => { setSchool(null); setError(e); })
      .finally(() => setLoading(false));
  };
  useEffect(load, [id, days]);

  const shell = (children) => (
    <GovernmentLayout active="school-monitoring" profileComplete>
      <Link to="/government/schools" className="gx-back"><ArrowLeft size={14} /> Back to School Monitoring</Link>
      {children}
    </GovernmentLayout>
  );

  if (loading) return shell(<p className="gx-state">Loading school…</p>);
  if (error && !/not found/i.test(error.message)) return shell(<LoadError what="this school" error={error} onRetry={load} />);
  if (!school) {
    return shell(
      <div className="gx-state">
        <strong>School not found</strong>
        It may have been removed. Go back to School Monitoring and pick another school.
      </div>
    );
  }

  const overall = school.overall;
  const grade = overall == null ? "Not enough data" : overall >= 90 ? "Excellent" : overall >= 80 ? "Good" : "Needs attention";
  const compliant = school.status === "Compliant";
  const t = school.trends || {};

  const trendLine = [
    ["Attendance", t.attendance], ["Meals", t.meals], ["Nutrition", t.nutrition],
  ].filter(([, v]) => v != null);

  const info = [
    ["School Name", school.name], ["School Code", school.code], ["Location", school.location],
    ["School Type", school.schoolType], ["Affiliated To", school.affiliatedTo],
    ["Principal Name", school.principal], ["Contact Number", school.phone], ["Email", school.email],
  ];

  return shell(
    <>
      <section className="gx-card sd-head">
        {school.photoUrl
          ? <img className="sd-photo" src={school.photoUrl} alt="" />
          : <span className="sd-photo sd-photo-ph"><Landmark size={56} strokeWidth={1.3} /></span>}
        <div className="sd-head-main">
          <h2>{school.name} <span className={`gx-pill ${compliant ? "ok" : school.status === "No Data" ? "wait" : "bad"}`}>{school.status}</span></h2>
          <p className="sd-code">School Code: <strong>{school.code}</strong></p>
          <p className="sd-loc"><MapPin size={14} /> {school.location}</p>
          <div className="sd-head-stats">
            <div><Users size={20} /><small>Total Students</small><strong>{school.students}</strong></div>
            <div><CalendarCheck size={20} /><small>Attendance Rate</small><strong>{school.attendance == null ? "No data yet" : `${school.attendance}%`}</strong></div>
            <div><ShieldCheck size={20} /><small>Meals Delivery</small><strong>{school.meals}</strong></div>
            <div><Leaf size={20} /><small>Nutrition Score</small><strong>{school.nutrition == null ? "No data yet" : `${school.nutrition}%`}</strong></div>
          </div>
        </div>
        <div className="sd-overall">
          <h3>Overall Performance</h3>
          <div className="sd-overall-body">
            {overall == null
              ? <div className="sd-empty">No data yet</div>
              : <ScoreRing value={overall} size={112} stroke={11} label="Overall performance" />}
            <div><strong>{grade}</strong><small>Mean of attendance, nutrition and meal quality</small></div>
          </div>
        </div>
      </section>

      <div className="gx-tabs" role="tablist">
        {TABS.map(({ name, icon: Icon }) => (
          <button key={name} role="tab" aria-selected={tab === name} className={tab === name ? "on" : ""} onClick={() => setTab(name)}>
            <Icon size={16} /> {name}
          </button>
        ))}
      </div>

      {tab !== "Overview" ? (
        <TabTable tab={tab} school={school} days={days} onDaysChange={setDays} />
      ) : (
        <div className="sd-overview">
          <div className="sd-row3">
            <section className="gx-card">
              <h3><Landmark size={18} className="gx-ico" /> School Information</h3>
              <dl className="gx-kv">
                {info.filter(([, v]) => v).map(([k, v]) => (<Fragment key={k}><dt>{k}</dt><dd>{v}</dd></Fragment>))}
              </dl>
            </section>

            <section className="gx-card">
              <div className="gx-card-head">
                <h3><ShieldCheck size={18} className="gx-ico" /> Compliance Status</h3>
                <span className={`gx-pill ${compliant ? "ok" : school.status === "No Data" ? "wait" : "bad"}`}>{school.status}</span>
              </div>
              <ul className="sd-compliance">
                {school.compliance.map(({ label, ok, status }) => (
                  <li key={label}>
                    {ok ? <CircleCheck size={18} className="ok" /> : <TriangleAlert size={18} className={status === "Not enough data" || status === "No verification data" || status === "Pending verification" ? "wait" : "bad"} />}
                    <span>{label}</span>
                    <span className={`gx-pill ${ok ? "ok" : status === "Not enough data" || status === "No verification data" || status === "Pending verification" ? "wait" : "bad"}`}>{status || (ok ? "Compliant" : "Needs Attention")}</span>
                  </li>
                ))}
              </ul>
            </section>

            <section className="gx-card">
              <div className="gx-card-head">
                <h3><TriangleAlert size={18} className="bad-ico" /> Alerts for this school</h3>
              </div>
              {school.alerts.length === 0
                ? <p className="sd-empty">No alerts for this school.</p>
                : (
                  <ul className="sd-alerts-list">
                    {school.alerts.map((a) => {
                      const Icon = ALERT_ICON[a.kind] || TriangleAlert;
                      return (
                        <li key={a.text}>
                          <span><Icon size={16} /></span>
                          <div><strong>{a.text}</strong><small>{a.when}</small></div>
                        </li>
                      );
                    })}
                  </ul>
                )}
            </section>
          </div>

          <section className="gx-card">
            <div className="gx-card-head">
              <h3><BarChart3 size={18} className="gx-ico" /> Performance Overview</h3>
              {trendLine.length > 0 && (
                <small className="sd-note" style={{ margin: 0 }}>
                  week over week: {trendLine.map(([k, v]) => `${k} ${v >= 0 ? "+" : ""}${v}%`).join(" · ")}
                </small>
              )}
            </div>
            <div className="sd-legend">
              {SERIES.map(({ key, label, color }) => (<span key={key}><i style={{ background: color }} />{label}</span>))}
            </div>
            <PerformanceChart data={school.performance} />
          </section>

          <section className="gx-card">
            <div className="gx-card-head">
              <h3><Clock size={18} className="gx-ico" /> Recent Activity</h3>
            </div>
            {school.activity.length === 0
              ? <p className="sd-empty">No activity recorded yet.</p>
              : (
                <ul className="gx-timeline">
                  {school.activity.map((a) => (
                    <li key={a.text + a.when}><strong>{a.text}</strong><small>{a.when}</small></li>
                  ))}
                </ul>
              )}
          </section>
        </div>
      )}
    </>
  );
}

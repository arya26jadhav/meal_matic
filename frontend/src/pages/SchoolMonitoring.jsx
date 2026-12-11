import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Search, Filter, ChevronDown, ChevronLeft, ChevronRight, ArrowRight, RefreshCw,
  Users, CalendarCheck, Utensils, Leaf, TriangleAlert, FileText, Landmark,
  School, Eye, ArrowUp, ArrowDown,
} from "lucide-react";
import GovernmentLayout from "../components/GovernmentLayout";
import { getSchools } from "../services/governmentMonitoringApi";
import LoadError from "../components/LoadError";
import "./SchoolMonitoring.css";

const PAGE_SIZE = 6;
const STATUSES = ["All Status", "Compliant", "Needs Attention", "No Data"];

const level = (v, good, fair) => (v == null ? "wait" : v >= good ? "ok" : v >= fair ? "warn" : "bad");
const pct = (v) => (v == null ? "—" : `${v}%`);
const statusClass = (s) => (s === "Compliant" ? "ok" : s === "No Data" ? "wait" : "bad");
const mealLevel = { Delivered: "ok", Pending: "warn", Delayed: "bad" };

function Trend({ value, goodWhenDown = false }) {
  if (value === null || value === undefined) return null; // not enough history to compare
  const up = value >= 0;
  const good = goodWhenDown ? !up : up;
  return (
    <span className={`sm-trend ${good ? "good" : "bad"}`}>
      {up ? <ArrowUp size={12} /> : <ArrowDown size={12} />}
      {Math.abs(value)}%
    </span>
  );
}

export default function SchoolMonitoring() {
  const [stats, setStats] = useState(null);
  const [schools, setSchools] = useState([]);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("All Status");
  const [location, setLocation] = useState("All Locations");
  const [draft, setDraft] = useState({ status: "All Status", location: "All Locations" });
  const [page, setPage] = useState(1);
  const [selectedId, setSelectedId] = useState(null);

  const load = () => {
    setLoading(true);
    setError(null);
    getSchools()
      .then((d) => { setStats(d.stats); setSchools(d.schools); })
      .catch((e) => { setStats(null); setSchools([]); setError(e); })
      .finally(() => setLoading(false));
  };
  useEffect(load, []);

  const locations = useMemo(
    () => ["All Locations", ...new Set(schools.map((s) => s.location))],
    [schools]
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return schools.filter((s) =>
      (status === "All Status" || s.status === status) &&
      (location === "All Locations" || s.location === location) &&
      (!q || `${s.name} ${s.code} ${s.location}`.toLowerCase().includes(q)));
  }, [schools, query, status, location]);

  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const rows = filtered.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);
  const selected = schools.find((s) => s.id === selectedId) || filtered[0] || null;

  const applyFilters = () => { setStatus(draft.status); setLocation(draft.location); setPage(1); };
  const reset = () => {
    setDraft({ status: "All Status", location: "All Locations" });
    setStatus("All Status"); setLocation("All Locations"); setQuery(""); setPage(1);
  };
  const changeStatus = (v) => { setStatus(v); setDraft((d) => ({ ...d, status: v })); setPage(1); };

  const kpis = stats && [
    { label: "Total Students", value: stats.totalStudents.toLocaleString("en-IN"), note: "Across all schools", trend: stats.studentsTrend, icon: Users, tone: "green" },
    { label: "Attendance Rate", value: pct(stats.attendanceRate), note: "Average across schools", trend: stats.attendanceTrend, icon: CalendarCheck, tone: "blue" },
    { label: "Meals Delivered", value: stats.mealsDelivered.toLocaleString("en-IN"), note: "Last 30 days", trend: stats.mealsTrend, icon: Utensils, tone: "green" },
    { label: "Nutrition Compliance", value: pct(stats.nutritionCompliance), note: "Avg. verified compliance rate", trend: stats.nutritionTrend, icon: Leaf, tone: "green" },
    { label: "Schools Needing Attention", value: stats.needingAttention, note: `Out of ${stats.totalSchools} schools`, trend: stats.attentionTrend, icon: TriangleAlert, tone: "red", goodWhenDown: true },
  ];

  return (
    <GovernmentLayout active="school-monitoring" profileComplete>
      <div className="sm-top">
        <section className="sm-hero">
          <div>
            <small>Government Oversight</small>
            <h2>School Monitoring</h2>
            <p>Monitor school performance, meal delivery, attendance and nutrition compliance.</p>
          </div>
          <Landmark size={96} strokeWidth={1.2} />
        </section>
        <section className="sm-total">
          <span className="sm-total-icon"><FileText size={24} /></span>
          <div>
            <h3>Total Schools Monitored</h3>
            <p>Track and manage the performance of all registered schools under the EDI program.</p>
            <div className="sm-total-row">
              <div><strong>{stats ? stats.totalSchools : "—"}</strong><span>Registered Schools</span></div>
              {stats && stats.schoolsGrowth != null && (
                <div className="sm-total-growth">
                  <Trend value={stats.schoolsGrowth} />
                  <small>vs. last month</small>
                </div>
              )}
            </div>
          </div>
        </section>
      </div>

      {kpis && (
        <div className="sm-kpis">
          {kpis.map(({ label, value, note, trend, icon: Icon, tone, goodWhenDown }) => (
            <div key={label} className="sm-kpi">
              <span className={`sm-kpi-icon tone-${tone}`}><Icon size={22} /></span>
              <div>
                <small>{label}</small>
                <strong>{value}</strong>
                <div className="sm-kpi-foot"><em>{note}</em><Trend value={trend} goodWhenDown={goodWhenDown} /></div>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="sm-main">
        <section className="gx-card sm-list">
          <div className="sm-list-head">
            <div>
              <h3>School List</h3>
              <p>Monitor attendance, photo-verified meal quality, nutrition and delivery status. Scores require current supporting records; no inspection records exist yet.</p>
            </div>
            <div className="sm-list-tools">
              <label className="sm-search">
                <Search size={16} />
                <input value={query} onChange={(e) => { setQuery(e.target.value); setPage(1); }} placeholder="Search by school name, code or location..." />
              </label>
              <label className="sm-select">
                <Filter size={15} />
                <select value={status} onChange={(e) => changeStatus(e.target.value)} aria-label="Filter by status">
                  {STATUSES.map((s) => <option key={s}>{s}</option>)}
                </select>
                <ChevronDown size={15} />
              </label>
            </div>
          </div>

          {loading ? <p className="gx-state">Loading schools…</p> : error ? (
            <LoadError what="schools" error={error} onRetry={load} />
          ) : schools.length === 0 ? (
            <div className="gx-state">
              <strong>No schools in your jurisdiction yet</strong>
              Schools appear here once they are registered under your administrative unit.
            </div>
          ) : rows.length === 0 ? (
            <div className="gx-state">
              <strong>No schools match these filters</strong>
              Reset the filters to see all {schools.length} schools.
            </div>
          ) : (
            <div className="sm-scroll">
              <table>
                <thead>
                  <tr><th>#</th><th>School Name</th><th>School Code</th><th>Location</th><th>Students</th><th>Attendance</th><th>Meals</th><th>Nutrition</th><th>Status</th><th>Actions</th></tr>
                </thead>
                <tbody>
                  {rows.map((s, i) => (
                    <tr key={s.id} className={selected?.id === s.id ? "is-selected" : ""} onClick={() => setSelectedId(s.id)}>
                      <td>{(current - 1) * PAGE_SIZE + i + 1}</td>
                      <td><strong>{s.name}</strong></td>
                      <td>{s.code}</td>
                      <td>{s.location}</td>
                      <td>{s.students}</td>
                      <td><span className={`gx-pill ${level(s.attendance, 90, 80)}`}>{pct(s.attendance)}</span></td>
                      <td><span className={`gx-pill ${mealLevel[s.meals] || "wait"}`}>{s.meals}</span></td>
                      <td><span className={`gx-pill ${level(s.nutrition, 80, 70)}`}>{pct(s.nutrition)}</span></td>
                      <td><span className={`gx-pill ${statusClass(s.status)}`}>{s.status}</span></td>
                      <td>
                        <Link to={`/government/schools/${s.id}`} className="sm-go" aria-label={`Open ${s.name}`} onClick={(e) => e.stopPropagation()}>
                          <ArrowRight size={16} />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="sm-pager">
            <span>Showing {filtered.length ? (current - 1) * PAGE_SIZE + 1 : 0}–{Math.min(current * PAGE_SIZE, filtered.length)} of {filtered.length} schools</span>
            <div>
              <button onClick={() => setPage(Math.max(1, current - 1))} disabled={current === 1} aria-label="Previous page"><ChevronLeft size={16} /></button>
              {Array.from({ length: pages }, (_, n) => n + 1).map((n) => (
                <button key={n} className={n === current ? "on" : ""} onClick={() => setPage(n)}>{n}</button>
              ))}
              <button onClick={() => setPage(Math.min(pages, current + 1))} disabled={current === pages} aria-label="Next page"><ChevronRight size={16} /></button>
            </div>
          </div>
        </section>

        <div className="sm-side">
          <section className="gx-card">
            <h3><Filter size={18} className="gx-ico" /> Filters</h3>
            <div className="sm-filter-grid">
              <label>Status
                <select value={draft.status} onChange={(e) => setDraft({ ...draft, status: e.target.value })}>
                  {STATUSES.map((s) => <option key={s}>{s}</option>)}
                </select>
              </label>
              <label>Location
                <select value={draft.location} onChange={(e) => setDraft({ ...draft, location: e.target.value })}>
                  {locations.map((l) => <option key={l}>{l}</option>)}
                </select>
              </label>
            </div>
            <div className="sm-filter-btns">
              <button className="gx-btn" onClick={applyFilters}><Search size={15} /> Apply Filters</button>
              <button className="gx-btn outline" onClick={reset}><RefreshCw size={15} /> Reset</button>
            </div>
          </section>

          {selected && (
            <section className="gx-card">
              <div className="gx-card-head">
                <h3><Landmark size={18} className="gx-ico" /> Selected School</h3>
                <Link to={`/government/schools/${selected.id}`}>View Details <ArrowRight size={13} /></Link>
              </div>
              <div className="sm-sel">
                {selected.photoUrl
                  ? <img src={selected.photoUrl} alt="" />
                  : <span className="sm-sel-photo"><School size={34} /></span>}
                <div>
                  <strong>{selected.name}</strong>
                  <small>{selected.code}</small>
                  <small>{selected.location}</small>
                  <span className={`gx-pill ${statusClass(selected.status)}`}>{selected.status}</span>
                </div>
              </div>
              <div className="sm-sel-stats">
                <div><Users size={16} /><small>Students</small><strong>{selected.students}</strong></div>
                <div><CalendarCheck size={16} /><small>Attendance</small><strong>{pct(selected.attendance)}</strong></div>
                <div><Utensils size={16} /><small>Meals Delivered</small><strong>{selected.meals === "Delivered" ? "Yes" : selected.meals}</strong></div>
                <div><Leaf size={16} /><small>Nutrition Score</small><strong>{pct(selected.nutrition)}</strong></div>
              </div>
              <Link to={`/government/schools/${selected.id}`} className="gx-btn soft"><Eye size={16} /> View Full Report</Link>
            </section>
          )}
        </div>
      </div>
    </GovernmentLayout>
  );
}

import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowLeft, Building2, CheckCircle2, Clock, ShieldCheck, Search, RefreshCw,
  ChevronLeft, ChevronRight, ArrowRight, Leaf, Truck, Star, Phone, Mail,
  UserRound, MapPin, School, Download, Landmark, Users,
} from "lucide-react";
import GovernmentLayout from "../components/GovernmentLayout";
import LoadError from "../components/LoadError";
import { getOrganizations, getOrganization } from "../services/governmentMonitoringApi";
import { downloadCsv } from "../utils/csv";
import "./OrganizationMonitoring.css";

const PAGE_SIZE = 5;
const STATUS_CLASS = { Active: "ok", "Under Review": "warn", "Pending Verification": "wait" };
const formatPercent = (value) => (value == null ? "—" : `${value}%`);

export default function OrganizationMonitoring() {
  const [orgs, setOrgs] = useState([]);
  const [error, setError] = useState(null);
  const [detailState, setDetailState] = useState({ id: null, data: null, error: null });
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [type, setType] = useState("All Types");
  const [status, setStatus] = useState("All Status");
  const [page, setPage] = useState(1);
  const [selectedId, setSelectedId] = useState(null);
  const [tab, setTab] = useState("Overview");

  const load = () => {
    setLoading(true);
    setError(null);
    getOrganizations()
      .then((data) => setOrgs(data))
      .catch((e) => { setOrgs([]); setError(e); })
      .finally(() => setLoading(false));
  };
  useEffect(load, []);

  const stats = useMemo(() => {
    const measured = orgs.filter((o) => o.compliance != null);
    const avg = measured.length ? Math.round(measured.reduce((s, o) => s + o.compliance, 0) / measured.length) : null;
    const active = orgs.filter((o) => o.status === "Active").length;
    const pending = orgs.filter((o) => o.status === "Pending Verification").length;
    return {
      total: orgs.length,
      active,
      pending,
      other: orgs.length - active - pending,
      avg,
    };
  }, [orgs]);

  const types = useMemo(() => ["All Types", ...new Set(orgs.map((o) => o.type))], [orgs]);
  const statuses = useMemo(() => ["All Status", ...new Set(orgs.map((o) => o.status))], [orgs]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return orgs.filter((o) =>
      (type === "All Types" || o.type === type) &&
      (status === "All Status" || o.status === status) &&
      (!q || `${o.name} ${o.code} ${o.location}`.toLowerCase().includes(q)));
  }, [orgs, query, type, status]);

  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const rows = filtered.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);
  const selected = rows.find((o) => o.id === selectedId) || rows[0] || null;
  useEffect(() => {
    const visibleId = selected?.id ?? null;
    if (selectedId !== visibleId) setSelectedId(visibleId);
  }, [selected?.id, selectedId]);

  // Full record (schools, deliveries, compliance, monthly report) for the selected organization
  const selectedKey = selected?.id;
  useEffect(() => {
    if (selectedKey == null) {
      setDetailState({ id: null, data: null, error: null });
      return;
    }
    let live = true;
    setDetailState({ id: selectedKey, data: null, error: null });
    getOrganization(selectedKey)
      .then((data) => { if (live) setDetailState({ id: selectedKey, data, error: null }); })
      .catch((error) => { if (live) setDetailState({ id: selectedKey, data: null, error }); });
    return () => { live = false; };
  }, [selectedKey]);
  const detail = detailState.id === selectedKey ? detailState.data : null;
  const detailError = detailState.id === selectedKey ? detailState.error : null;
  const panelOrg = detail || selected;
  const panelDistrictCount = panelOrg
    ? panelOrg.districtCount ?? (Array.isArray(panelOrg.districts) ? panelOrg.districts.length : panelOrg.districts)
    : null;

  const downloadReport = () => {
    const d = panelOrg;
    downloadCsv(`${d.code}-report.csv`, [
      ["Organization", () => d.name], ["ID", () => d.code], ["Type", () => d.type], ["Status", () => d.status],
      ["Schools", () => d.schools], ["Students", () => d.students], ["Meal Quality %", () => d.compliance],
      ["Performance %", () => d.performance], ["On-time delivery %", () => d.onTimeDelivery],
      ["Nutrition compliance %", () => d.nutritionCompliance], ["School satisfaction %", () => d.satisfaction],
    ], [d]);
  };

  const clear = () => { setQuery(""); setType("All Types"); setStatus("All Status"); setPage(1); };
  const typeIcon = (t) => (t === "Supplier" ? <Truck size={18} /> : t === "NGO" ? <Leaf size={18} /> : <Building2 size={18} />);

  const statCards = [
    { label: "Total Organizations", value: stats.total, note: stats.other ? `${stats.other} in other statuses` : "Registered organizations", icon: Building2 },
    { label: "Active Organizations", value: stats.active, note: "Currently operational", icon: CheckCircle2 },
    { label: "Pending Verification", value: stats.pending, note: "Awaiting approval", icon: Clock },
    { label: "Average Compliance", value: stats.avg == null ? "No data" : `${stats.avg}%`, note: "Organizations with recorded quality scores", icon: ShieldCheck },
  ];

  return (
    <GovernmentLayout active="organization-monitoring" profileComplete>
      <div className="om-grid">
        <div className="om-left">
          <Link to="/government/dashboard" className="om-back"><ArrowLeft size={14} /> Back to Dashboard</Link>

          <section className="om-hero">
            <div>
              <small>Government Oversight</small>
              <h2>Organization Monitoring</h2>
              <p>Track organization performance, supply chain, compliance and financial utilization.</p>
            </div>
            <Landmark size={96} strokeWidth={1.2} />
          </section>

          <div className="om-stats">
            {statCards.map(({ label, value, note, icon: Icon }) => (
              <div key={label} className="om-stat">
                <span className="om-stat-icon"><Icon size={22} /></span>
                <div>
                  <small>{label}</small>
                  <strong>{value}</strong>
                  <em>{note}</em>
                </div>
              </div>
            ))}
          </div>

          <div className="om-filters">
            <label className="om-search">
              <Search size={18} />
              <input value={query} onChange={(e) => { setQuery(e.target.value); setPage(1); }} placeholder="Search organization name, ID, or location..." />
            </label>
            <select value={type} onChange={(e) => { setType(e.target.value); setPage(1); }}>
              {types.map((t) => <option key={t}>{t}</option>)}
            </select>
            <select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
              {statuses.map((s) => <option key={s}>{s}</option>)}
            </select>
            <button onClick={clear}><RefreshCw size={16} /> Clear Filters</button>
          </div>

          <section className="om-table-card">
            <h3>Organizations List</h3>
            {loading ? <p className="om-empty">Loading organizations…</p> : error ? (
              <LoadError what="organizations" error={error} onRetry={load} />
            ) : orgs.length === 0 ? (
              <p className="om-empty">No organizations are registered in your jurisdiction yet.</p>
            ) : rows.length === 0 ? (
              <p className="om-empty">No organizations match these filters. Clear the filters to see all {orgs.length}.</p>
            ) : (
              <div className="om-scroll">
                <table>
                  <thead>
                    <tr><th>#</th><th>Organization Name</th><th>Type</th><th>Location</th><th>Schools</th><th>Status</th><th>Meal Quality</th><th>Actions</th></tr>
                  </thead>
                  <tbody>
                    {rows.map((o, i) => (
                      <tr key={o.id} className={selected?.id === o.id ? "is-selected" : ""}>
                        <td>{(current - 1) * PAGE_SIZE + i + 1}</td>
                        <td>
                          <div className="om-name">
                            <span className="om-org-icon">{typeIcon(o.type)}</span>
                            <div><strong>{o.name}{o.isDemo && <span className="om-demo-badge">Demo</span>}</strong><small>{o.code}</small></div>
                          </div>
                        </td>
                        <td><span className={`om-type ${o.type === "Supplier" ? "supplier" : "ngo"}`}>{o.type}</span></td>
                        <td>{o.location}</td>
                        <td>{o.schools || "—"}</td>
                        <td><span className={`om-status ${STATUS_CLASS[o.status] || "wait"}`}>{o.status}</span></td>
                        <td>{formatPercent(o.compliance)}</td>
                        <td>
                          <button className="om-view" onClick={() => { setSelectedId(o.id); setTab("Overview"); }}>
                            View <ArrowRight size={14} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <div className="om-pager">
              <span>Showing {filtered.length ? (current - 1) * PAGE_SIZE + 1 : 0}–{Math.min(current * PAGE_SIZE, filtered.length)} of {filtered.length} organizations</span>
              <div>
                <button onClick={() => setPage(Math.max(1, current - 1))} disabled={current === 1} aria-label="Previous page"><ChevronLeft size={16} /></button>
                {Array.from({ length: pages }, (_, n) => n + 1).map((n) => (
                  <button key={n} className={n === current ? "on" : ""} onClick={() => setPage(n)}>{n}</button>
                ))}
                <button onClick={() => setPage(Math.min(pages, current + 1))} disabled={current === pages} aria-label="Next page"><ChevronRight size={16} /></button>
              </div>
            </div>
          </section>
        </div>

        {panelOrg && (
          <aside className="om-detail">
            <header>
              <span className="om-detail-logo"><Leaf size={34} /></span>
              <div className="om-detail-heading">
                <h3>{panelOrg.name}{panelOrg.isDemo && <span className="om-demo-badge">Demo</span>}</h3>
                <p className="om-detail-meta">
                  <span className={`om-type ${panelOrg.type === "Supplier" ? "supplier" : "ngo"}`}>{panelOrg.type}</span>
                  <span>{panelOrg.code}</span>
                </p>
                <p className="om-loc"><MapPin size={14} /> {panelOrg.location || "—"}</p>
                <span className={`om-status ${STATUS_CLASS[panelOrg.status] || "wait"}`}>{panelOrg.status}</span>
              </div>
            </header>

            <div className="om-mini">
              <div><School size={20} /><strong>{panelOrg.schools ?? "—"}</strong><small>Schools</small></div>
              <div><ShieldCheck size={20} /><strong>{panelDistrictCount ?? "—"}</strong><small>Districts</small></div>
              <div><Users size={20} /><strong>{panelOrg.students == null ? "—" : panelOrg.students.toLocaleString("en-IN")}</strong><small>Students</small></div>
            </div>

            <div className="om-tabs" role="tablist">
              {["Overview", "Schools", "Supplies", "Compliance", "Reports"].map((t) => (
                <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>{t}</button>
              ))}
            </div>

            {tab === "Overview" ? (
              <>
                <div className="om-two">
                  <div className="om-box">
                    <h4>Contact Information</h4>
                    <p><Phone size={14} /> {panelOrg.phone || "—"}</p>
                    <p><Mail size={14} /> {panelOrg.email || "—"}</p>
                    <p><MapPin size={14} /> {panelOrg.address || "—"}</p>
                    <p><UserRound size={14} /> {panelOrg.contactPerson || "—"}</p>
                  </div>
                  <div className="om-box om-score">
                    <h4>Overall Performance</h4>
                    <div className="om-donut" style={{ "--p": panelOrg.performance ?? 0 }}>
                      <span><strong>{formatPercent(panelOrg.performance)}</strong><small>Recorded score</small></span>
                    </div>
                    {panelOrg.performance == null ? (
                      <span className="om-status wait">No data</span>
                    ) : (
                      <span className={`om-status ${panelOrg.performance >= 80 ? "ok" : panelOrg.performance >= 60 ? "warn" : "wait"}`}>
                        {panelOrg.performance >= 90 ? "Excellent" : panelOrg.performance >= 80 ? "Good" : "Needs attention"}
                      </span>
                    )}
                  </div>
                </div>

                <h4 className="om-h">Key Metrics</h4>
                <div className="om-metrics">
                  <div><Truck size={20} /><strong>{formatPercent(panelOrg.onTimeDelivery)}</strong><small>On-Time Delivery</small></div>
                  <div><ShieldCheck size={20} /><strong>{formatPercent(panelOrg.nutritionCompliance)}</strong><small>Nutrition Compliance</small></div>
                  <div><Star size={20} /><strong>{formatPercent(panelOrg.satisfaction)}</strong><small>School Satisfaction</small></div>
                </div>

                <h4 className="om-h">Recent Activity</h4>
                <ul className="om-activity">
                  {(panelOrg.activity || []).map((a, i) => (
                    <li key={i}><strong>{a.text}</strong><small>{a.time}</small></li>
                  ))}
                  {!panelOrg.activity?.length && <li><small>No recent activity.</small></li>}
                </ul>
              </>
            ) : detailError ? (
              <LoadError what={`${tab.toLowerCase()} details`} error={detailError} />
            ) : !detail ? (
              <p className="om-empty">Loading {tab.toLowerCase()}…</p>
            ) : tab === "Schools" ? (
              detail.schoolList?.length ? (
                <ul className="om-activity">
                  {detail.schoolList.map((sc) => (
                    <li key={sc.id}>
                      <strong><Link to={`/government/schools/${sc.id}`}>{sc.name}</Link></strong>
                      <small>{sc.location || "—"} · {sc.students ?? "—"} students · attendance {formatPercent(sc.attendance)} · nutrition {formatPercent(sc.nutrition)} · {sc.status}</small>
                    </li>
                  ))}
                </ul>
              ) : <p className="om-empty">No schools are assigned to this organization yet.</p>
            ) : tab === "Supplies" ? (
              detail.deliveries?.length ? (
                <ul className="om-activity">
                  {detail.deliveries.slice(0, 10).map((d, i) => (
                    <li key={i}>
                      <strong>{d.school} — {d.status}</strong>
                      <small>{d.date}{d.district ? ` · ${d.district}` : ""}{d.compliance != null ? ` · compliance ${d.compliance}%` : ""}</small>
                    </li>
                  ))}
                </ul>
              ) : <p className="om-empty">No deliveries recorded yet.</p>
            ) : tab === "Compliance" ? (
              <ul className="om-activity">
                {(detail.complianceChecks || []).map((c) => (
                  <li key={c.label}>
                    <strong>{c.label}{c.value != null ? ` — ${c.value}%` : ""}</strong>
                    <small>{c.value == null ? "No data" : c.ok ? "Compliant" : "Needs attention"}</small>
                  </li>
                ))}
              </ul>
            ) : (
              detail.monthly?.length ? (
                <ul className="om-activity">
                  {detail.monthly.map((m) => (
                    <li key={m.month}>
                      <strong>{m.month}</strong>
                      <small>{m.total} deliveries · {m.delivered} delivered · {m.delayed} delayed · {m.pending} pending{m.onTimeRate != null ? ` · ${m.onTimeRate}% on time` : ""}</small>
                    </li>
                  ))}
                </ul>
              ) : <p className="om-empty">No monthly delivery data yet.</p>
            )}

            <Link to={`/government/organizations/${panelOrg.id}`} className="gx-btn outline" style={{ width: "100%", marginTop: 8 }}>
              View full profile <ArrowRight size={16} />
            </Link>
            <button className="om-download" onClick={downloadReport}><Download size={18} /> Download Full Report</button>
          </aside>
        )}
      </div>
    </GovernmentLayout>
  );
}

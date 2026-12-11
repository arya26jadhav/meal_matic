import { Fragment, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft, Building2, MapPin, Tag, Hash, School, Users, ShieldCheck, Pencil,
  FileText, Clock, Zap, Download, CircleCheck, Truck, Smile, Star,
} from "lucide-react";
import GovernmentLayout from "../components/GovernmentLayout";
import ScoreRing from "../components/ScoreRing";
import ServiceChips from "../components/ServiceChips";
import { getOrganization, organizationDocumentUrl, foodSourceProofUrl } from "../services/governmentMonitoringApi";
import LoadError from "../components/LoadError";
import { downloadCsv } from "../utils/csv";
import "./OrganizationDetail.css";

const TABS = ["Overview", "Schools", "Supplies & Deliveries", "Compliance", "Documents", "Food Sources", "Feedback", "Reports"];
const DELIVERY_PILL = { Delivered: "ok", Pending: "warn", Delayed: "bad" };
const SCHOOL_STATUS_PILL = { Compliant: "ok", "No Data": "wait", "Needs Attention": "warn" };

function Table({ head, rows, empty }) {
  if (!rows.length) return <p className="gx-placeholder">{empty}</p>;
  return (
    <section className="gx-card">
      <div className="od-scroll">
        <table>
          <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
          <tbody>{rows.map((r, i) => (<tr key={i}>{r.map((c, j) => <td key={j}>{c ?? "—"}</td>)}</tr>))}</tbody>
        </table>
      </div>
    </section>
  );
}

const pc = (v) => (v == null ? null : `${v}%`);

const fmtDay = (iso) =>
  iso ? new Date(iso).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : null;

function DocumentsTab({ org }) {
  const sum = org.documentSummary;
  const docs = org.documents || [];
  const today = new Date(new Date().toDateString());
  return (
    <>
      {sum && (
        <section className="gx-card" style={{ marginBottom: 14 }}>
          <strong>{sum.uploaded} of {sum.required}</strong> required documents uploaded{" "}
          <span className={`gx-pill ${sum.percent === 100 ? "ok" : "warn"}`}>{sum.percent === 100 ? "Complete" : "Incomplete"}</span>
          {sum.missing.length > 0 && <p className="gx-placeholder" style={{ marginTop: 10, textAlign: "left", border: "none", padding: 0 }}>Missing: {sum.missing.join(", ")}</p>}
        </section>
      )}
      <Table empty="This organization has not uploaded any documents yet."
        head={["Document", "Number", "Expiry", "Uploaded", "File"]}
        rows={docs.map((d) => [
          d.title,
          d.documentNumber,
          d.expiryDate
            ? <span key="e" className={`gx-pill ${new Date(d.expiryDate) < today ? "bad" : "ok"}`}>{new Date(d.expiryDate) < today ? "Expired " : ""}{fmtDay(d.expiryDate)}</span>
            : null,
          fmtDay(d.uploadedAt),
          <a key="f" href={organizationDocumentUrl(org.id, d.id)} target="_blank" rel="noreferrer">View {d.ext.toUpperCase()} ({d.size})</a>,
        ])} />
    </>
  );
}

function FoodSourcesTab({ org }) {
  const sum = org.foodSourceSummary;
  const sources = org.foodSources || [];
  if (!sources.length) {
    return <p className="gx-placeholder">This organization has not recorded any food sources (kitchens / home businesses) yet.</p>;
  }
  const flags = [
    sum.withoutProof.length > 0 && `No proof uploaded: ${sum.withoutProof.join(", ")}`,
    sum.withoutContract.length > 0 && `Contract missing: ${sum.withoutContract.join(", ")}`,
    sum.contractExpired.length > 0 && `Contract expired: ${sum.contractExpired.join(", ")}`,
  ].filter(Boolean);
  return (
    <>
      <section className="gx-card" style={{ marginBottom: 14 }}>
        <strong>{sum.active} active</strong> food {sum.active === 1 ? "source" : "sources"}
        {sum.inactive > 0 && <> ({sum.inactive} inactive)</>} · combined capacity <strong>{sum.dailyCapacity}</strong>/day ·{" "}
        <strong>{sum.fullyDocumented} of {sum.active}</strong> fully documented{" "}
        <span className={`gx-pill ${flags.length ? "warn" : "ok"}`}>{flags.length ? "Gaps found" : "All documented"}</span>
        {sum.byType.length > 0 && (
          <p style={{ margin: "10px 0 0" }}>{sum.byType.map((t) => `${t.type}: ${t.count}`).join(" · ")}</p>
        )}
        {flags.map((f) => <p key={f} className="gx-placeholder" style={{ marginTop: 8, textAlign: "left", border: "none", padding: 0 }}>{f}</p>)}
      </section>
      <Table empty="" head={["Source", "Type", "Made by", "Items", "Capacity / day", "Contract", "Status", "Proof"]}
        rows={sources.map((s) => [
          <span key="n"><b>{s.name}</b><br /><small>{s.address}</small></span>,
          s.typeLabel,
          <span key="o">{s.ownerName}{s.phone && <><br /><small>{s.phone}</small></>}</span>,
          s.items,
          s.dailyCapacity,
          s.contractStart || s.contractEnd
            ? <span key="c" className={`gx-pill ${s.contractExpired ? "bad" : "ok"}`}>{s.contractExpired ? "Expired " : ""}{fmtDay(s.contractEnd) || "Ongoing"}</span>
            : null,
          <span key="s" className={`gx-pill ${s.status === "active" ? "ok" : "wait"}`}>{s.status === "active" ? "Active" : "Inactive"}</span>,
          s.proofs.length
            ? <span key="p">{s.proofs.map((p) => (
                <a key={p.id} href={foodSourceProofUrl(org.id, s.id, p.id)} target="_blank" rel="noreferrer" style={{ display: "block" }}>{p.typeLabel} ({p.ext.toUpperCase()})</a>
              ))}</span>
            : <span key="p" className="gx-pill warn">None</span>,
        ])} />
    </>
  );
}

function OrgTab({ tab, org }) {
  if (tab === "Schools") {
    return (
      <Table empty="No schools are assigned to this organization yet."
        head={["School", "Serves", "Code", "Location", "Students", "Attendance", "Nutrition", "Status"]}
        rows={(org.schoolList || []).map((s) => [<Link key={s.id} to={`/government/schools/${s.id}`}>{s.name}</Link>, <ServiceChips key="sv" services={s.services} />, s.code, s.location, s.students, pc(s.attendance), pc(s.nutrition), <span key="st" className={`gx-pill ${SCHOOL_STATUS_PILL[s.status] || "warn"}`}>{s.status}</span>])} />
    );
  }
  if (tab === "Supplies & Deliveries") {
    return (
      <Table empty="No deliveries recorded yet."
        head={["Date", "School", "District", "Meals", "Status", "Compliance"]}
        rows={(org.deliveries || []).map((d) => [d.date, d.school, d.district, d.meals, d.status, pc(d.compliance)])} />
    );
  }
  if (tab === "Documents") return <DocumentsTab org={org} />;
  if (tab === "Food Sources") return <FoodSourcesTab org={org} />;
  if (tab === "Compliance") {
    return (
      <Table empty="No compliance data yet." head={["Check", "Score", "Result"]}
        rows={(org.complianceChecks || []).map((c) => [
          c.label,
          pc(c.value),
          <span key="r" className={`gx-pill ${c.value == null ? "wait" : c.ok ? "ok" : "warn"}`}>
            {c.value == null ? "No data" : c.ok ? "Compliant" : "Needs attention"}
          </span>,
        ])} />
    );
  }
  if (tab === "Feedback") {
    return (
      <Table empty="No school feedback has been submitted yet." head={["School", "Satisfaction"]}
        rows={(org.schoolList || []).filter((s) => s.satisfaction != null).map((s) => [s.name, pc(s.satisfaction)])} />
    );
  }
  return (
    <Table empty="No monthly delivery data yet."
      head={["Month", "Deliveries", "Delivered", "Delayed", "Pending", "On-time rate"]}
      rows={(org.monthly || []).map((m) => [m.month, m.total, m.delivered, m.delayed, m.pending, pc(m.onTimeRate)])} />
  );
}

function downloadOrgReport(org) {
  downloadCsv(`${org.code}-report.csv`, [
    ["School", "name"], ["Code", "code"], ["Location", "location"], ["Students", "students"],
    ["Attendance %", "attendance"], ["Nutrition %", "nutrition"], ["Status", "status"], ["Satisfaction %", "satisfaction"],
  ], org.schoolList || []);
}

export default function OrganizationDetail() {
  const { id } = useParams();
  const [org, setOrg] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState("Overview");

  const load = () => {
    setLoading(true);
    setError(null);
    getOrganization(id)
      .then((d) => setOrg(d))
      .catch((e) => { setOrg(null); setError(e); })
      .finally(() => setLoading(false));
  };
  useEffect(load, [id]);

  const shell = (children) => (
    <GovernmentLayout active="organization-monitoring" profileComplete>
      <nav className="od-crumbs" aria-label="Breadcrumb">
        <Link to="/government/organizations">Organization Monitoring</Link>
        <span>/</span>
        <b>{org ? org.name : "Organization"}</b>
      </nav>
      {children}
    </GovernmentLayout>
  );

  if (loading) return shell(<p className="gx-state">Loading organization…</p>);
  if (error && !/not found/i.test(error.message)) return shell(<LoadError what="this organization" error={error} onRetry={load} />);
  if (!org) {
    return shell(
      <div className="gx-state">
        <strong>Organization not found</strong>
        It may have been removed. Go back to Organization Monitoring and pick another one.
      </div>
    );
  }

  const grade = org.performance == null
    ? "No data"
    : org.performance >= 90 ? "Excellent" : org.performance >= 80 ? "Good" : "Needs attention";
  const stats = [
    { label: "Schools Served", value: org.schools, icon: School },
    { label: "Districts", value: org.districtCount ?? org.districts?.length ?? 0, icon: MapPin },
    { label: "Students Covered", value: org.students == null ? "—" : org.students.toLocaleString("en-IN"), icon: Users },
    { label: "Meal Quality", value: pc(org.compliance) || "—", icon: ShieldCheck },
  ];
  const info = [
    ["Organization Name", org.name], ["Organization ID", org.code], ["Organization Type", org.type],
    ["Registration Number", org.registrationNumber], ["State", org.state],
    ["Districts", (org.districts || []).join(", ")], ["Contact Person", org.contactPerson],
    ["Email", org.email], ["Phone", org.phone], ["Address", org.address],
  ];
  const maxSchools = Math.max(1, ...(org.coverage || []).map((c) => c.schools));

  return shell(
    <>
      <header className="od-head">
        <span className="od-logo"><Building2 size={34} /></span>
        <div className="od-title">
          <h2>{org.name} <span className={`gx-pill ${org.status === "Active" ? "ok" : org.status === "Under Review" ? "warn" : "wait"}`}>{org.status}</span></h2>
          <p>Organization Profile &amp; Performance Overview</p>
          <div className="od-chips">
            <span><Hash size={13} /> {org.code}</span>
            <span><Tag size={13} /> {org.type}</span>
            <span><MapPin size={13} /> {org.location}</span>
          </div>
        </div>
        <div className="od-actions">
          <Link to="/government/organizations" className="gx-btn outline"><ArrowLeft size={16} /> Back to Organizations</Link>
          <button className="gx-btn" disabled title="Editing is not available yet"><Pencil size={15} /> Edit Organization</button>
        </div>
      </header>

      <div className="od-stats">
        {stats.map(({ label, value, icon: Icon }) => (
          <div key={label} className="gx-card od-stat">
            <span className="od-stat-icon"><Icon size={22} /></span>
            <div><small>{label}</small><strong>{value}</strong></div>
            <Icon size={34} strokeWidth={1.2} className="od-stat-ghost" />
          </div>
        ))}
      </div>

      <div className="gx-tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>{t}</button>
        ))}
      </div>

      {tab !== "Overview" ? (
        <OrgTab tab={tab} org={org} />
      ) : (
        <div className="od-grid">
          <div className="od-left">
            <div className="od-row">
              <section className="gx-card">
                <h3><FileText size={18} className="gx-ico" /> Organization Information</h3>
                <dl className="gx-kv od-kv">
                  {info.map(([k, v]) => (<Fragment key={k}><dt>{k}</dt><dd>{v || "—"}</dd></Fragment>))}
                </dl>
              </section>

              <section className="gx-card">
                <h3><MapPin size={18} className="gx-ico" /> Service Coverage</h3>
                {org.coverage?.length ? (
                  <ul className="od-coverage">
                    {org.coverage.map((c) => (
                      <li key={c.district}>
                        <span>{c.district}</span>
                        <div><i style={{ width: `${(c.schools / maxSchools) * 100}%` }} /></div>
                        <b>{c.schools} {c.schools === 1 ? "school" : "schools"}</b>
                      </li>
                    ))}
                  </ul>
                ) : <p className="gx-placeholder">No coverage data yet.</p>}
                <div className="od-mini">
                  <div><School size={16} /><strong>{org.schools}</strong><small>Schools</small></div>
                  <div><MapPin size={16} /><strong>{org.districtCount ?? org.districts?.length ?? 0}</strong><small>Districts</small></div>
                  <div><Users size={16} /><strong>{org.students == null ? "—" : org.students.toLocaleString("en-IN")}</strong><small>Students</small></div>
                </div>
              </section>
            </div>

            <section className="gx-card">
              <h3><Truck size={18} className="gx-ico" /> Recent Deliveries &amp; Compliance</h3>
              <div className="od-scroll">
                <table>
                  <thead><tr><th>Date</th><th>School</th><th>District</th><th>Meals Delivered</th><th>Status</th><th>Compliance</th></tr></thead>
                  <tbody>
                    {(org.deliveries || []).slice(0, 8).map((d, i) => (
                      <tr key={`${i}-${d.date}-${d.school}`}>
                        <td>{d.date}</td><td>{d.school}</td><td>{d.district}</td><td>{d.meals ?? "—"}</td>
                        <td><span className={`gx-pill ${DELIVERY_PILL[d.status] || "wait"}`}>{d.status === "Delivered" && <CircleCheck size={12} />} {d.status}</span></td>
                        <td>{d.compliance == null ? "—" : `${d.compliance}%`}</td>
                      </tr>
                    ))}
                    {!org.deliveries?.length && (<tr><td colSpan="6" className="od-none">No deliveries recorded yet.</td></tr>)}
                  </tbody>
                </table>
              </div>
            </section>
          </div>

          <div className="od-right">
            <section className="gx-card">
              <h3><Star size={18} className="gx-ico" /> Overall Performance</h3>
              <div className="od-score">
                {org.performance == null
                  ? <span className="gx-pill wait">No performance data</span>
                  : <><ScoreRing value={org.performance} size={132} stroke={13} label="Overall performance" />
                    <span className={`gx-pill ${org.performance >= 80 ? "ok" : "warn"}`}>{grade}</span></>}
              </div>
              <div className="od-metrics">
                <div><Truck size={16} /><small>On-time Delivery</small><strong>{pc(org.onTimeDelivery) || "—"}</strong></div>
                <div><ShieldCheck size={16} /><small>Nutrition Compliance</small><strong>{pc(org.nutritionCompliance) || "—"}</strong></div>
                <div><Smile size={16} /><small>School Satisfaction</small><strong>{pc(org.satisfaction) || "—"}</strong></div>
              </div>
            </section>

            <section className="gx-card">
              <div className="gx-card-head">
                <h3><Clock size={18} className="gx-ico" /> Recent Activity</h3>
              </div>
              <ul className="gx-timeline">
                {(org.activity || []).map((a) => (<li key={a.text + a.time}><strong>{a.text}</strong><small>{a.time}</small></li>))}
                {!org.activity?.length && <li><small>No recent activity.</small></li>}
              </ul>
            </section>

            <section className="gx-card">
              <h3><Zap size={18} className="gx-ico" /> Quick Actions</h3>
              <div className="od-quick">
                <Link to="/government/schools" className="gx-btn outline"><School size={16} /> View Schools</Link>
                <button className="gx-btn outline" onClick={() => setTab("Compliance")}><ShieldCheck size={16} /> Review Compliance</button>
                <button className="gx-btn outline" onClick={() => downloadOrgReport(org)}><Download size={16} /> Download Full Report</button>
              </div>
            </section>
          </div>
        </div>
      )}
    </>
  );
}

import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  School, Users, BarChart3, Settings, Leaf, LineChart, ShieldCheck,
  HeartHandshake, Lock, ArrowRight, FileText, Building2, Sprout,
  GraduationCap, TriangleAlert, TrendingUp, TrendingDown, CircleAlert,
  Info, ChevronRight, Wallet,
} from "lucide-react";
import GovernmentLayout from "../components/GovernmentLayout";
import { getGovernmentProfile, getSchools, getOrganizations } from "../services/governmentMonitoringApi";
import { getDocuments } from "../services/governmentPortalApi";
import "./GovernmentDashboard.css";

const CARDS = [
  { title: "Schools", text: "View and manage registered schools and their details.", icon: School, tone: "green" },
  { title: "Nutrition & Meals", text: "Track meal plans, nutrition standards and compliance across schools.", icon: Users, tone: "blue" },
  { title: "Reports & Analytics", text: "Access reports, insights and performance metrics once your profile is set.", icon: BarChart3, tone: "purple" },
  { title: "Settings & Management", text: "Manage users, permissions and system settings.", icon: Settings, tone: "red" },
  { title: "Healthy Communities", text: "Build better eating habits and a healthier future for your students.", icon: Leaf, tone: "green" },
  { title: "Data & Insights", text: "Get data-driven insights for better decision making.", icon: LineChart, tone: "teal" },
  { title: "Compliance & Safety", text: "Ensure food safety, quality and compliance standards.", icon: ShieldCheck, tone: "yellow" },
  { title: "Support & Resources", text: "Access guides, help and useful resources.", icon: HeartHandshake, tone: "pink" },
];

function Illustration() {
  return (
    <svg viewBox="0 0 220 170" className="gd-art" aria-hidden="true">
      <ellipse cx="110" cy="100" rx="95" ry="62" fill="#d6ece0" />
      <rect x="62" y="96" width="96" height="10" rx="2" fill="#17694f" />
      <rect x="70" y="106" width="80" height="34" fill="#fff" stroke="#17694f" strokeWidth="3" />
      {[80, 96, 112, 128].map((x) => (
        <rect key={x} x={x} y="76" width="8" height="30" fill="#17694f" />
      ))}
      <path d="M62 76 L110 46 L158 76 Z" fill="#17694f" />
      <rect x="104" y="30" width="3" height="18" fill="#17694f" />
      <path d="M107 30 L124 36 L107 42 Z" fill="#17694f" />
      <rect x="52" y="140" width="116" height="8" rx="2" fill="#17694f" />
      <path d="M32 140 C26 120 34 104 46 96 C48 112 44 128 32 140Z" fill="#2c9a6d" />
      <path d="M190 140 C198 120 190 104 176 96 C174 112 180 128 190 140Z" fill="#2c9a6d" />
    </svg>
  );
}


const nf = new Intl.NumberFormat("en-IN");

// 0..max rounded up to a tidy axis (e.g. 128 -> 140, 24 -> 30)
function niceMax(v) {
  if (v <= 0) return 10;
  const step = v <= 10 ? 2 : v <= 50 ? 10 : v <= 200 ? 20 : 10 ** Math.floor(Math.log10(v));
  return Math.ceil(v / step) * step;
}

function formatDate(v) {
  if (!v) return "—";
  const d = new Date(v);
  return Number.isNaN(d.getTime())
    ? String(v)
    : d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}

function Trend({ value, suffix, goodWhenDown = false }) {
  if (value === undefined || value === null) return <span className="gd-trend flat">{suffix}</span>;
  const up = value >= 0;
  const good = goodWhenDown ? !up : up;
  const Icon = up ? TrendingUp : TrendingDown;
  return (
    <span className={`gd-trend ${good ? "good" : "bad"}`}>
      <Icon size={13} /> {up ? "+" : ""}{value}% {suffix}
    </span>
  );
}

function Overview({ profile, schools, orgs, stats, docs, failed, onRetry }) {
  const [showAllAlerts, setShowAllAlerts] = useState(false);
  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";

  const data = useMemo(() => {
    const compliantSchools = schools.filter((s) => s.status === "Compliant").length;
    const attentionSchools = schools.filter((s) => s.status === "Needs Attention");
    const lowNutrition = schools.filter((s) => s.nutrition > 0 && s.nutrition < 80).length;
    const delayed = schools.filter((s) => s.meals === "Delayed").length;
    const pendingOrgs = orgs.filter((o) => ["Pending Verification", "Under Review"].includes(o.status)).length;
    const noDataSchools = schools.filter((s) => s.status === "No Data").length;

    const alerts = [];
    if (lowNutrition) alerts.push({ level: "high", title: `Nutrition gap in ${lowNutrition} school${lowNutrition > 1 ? "s" : ""}`, text: "Nutrition compliance is below 80%.", to: "/government/schools" });
    if (delayed) alerts.push({ level: "high", title: `Meal delivery delayed in ${delayed} school${delayed > 1 ? "s" : ""}`, text: "Deliveries are behind schedule.", to: "/government/schools" });
    if (noDataSchools) alerts.push({ level: "low", title: `No data yet for ${noDataSchools} school${noDataSchools > 1 ? "s" : ""}`, text: "Attendance or nutrition records are missing, so their status cannot be calculated.", to: "/government/schools" });
    if (pendingOrgs) alerts.push({ level: "medium", title: "Organization review pending", text: `${pendingOrgs} organization${pendingOrgs > 1 ? "s" : ""} awaiting verification or review.`, to: "/government/organizations" });
    // Mix schools and organizations, schools first, like the Recent Activity table
    // Status is calculated from attendance, nutrition and deliveries (no inspection records yet).
    const schoolRows = schools.map((s) => ({
      key: `s${s.id}`, name: s.name, type: "School",
      tone: s.status === "Compliant" ? "ok" : s.status === "No Data" ? "nodata" : "warn",
      status: s.status || "No Data",
      date: s.lastUpdate, to: `/government/schools/${s.id}`,
    }));
    // Meal quality comes from the same recorded score used by Organization Monitoring.
    const orgRows = orgs.map((o) => {
      const hasScore = o.compliance != null;
      const ok = hasScore && Number(o.compliance) >= 80;
      return {
        key: `o${o.id}`, name: o.name, type: "Organization",
        tone: !hasScore ? "nodata" : ok ? "ok" : "warn",
        status: !hasScore ? "No Data" : ok ? "Compliant" : "Needs Attention",
        date: o.lastUpdate, to: `/government/organizations/${o.id}`,
      };
    });
    // Alternate school / organization rows (S, O, S, O, S), then fill from whichever is left
    const recent = [];
    for (let i = 0; i < Math.max(schoolRows.length, orgRows.length) && recent.length < 5; i++) {
      if (schoolRows[i]) recent.push(schoolRows[i]);
      if (orgRows[i] && recent.length < 5) recent.push(orgRows[i]);
    }

    return {
      compliantSchools, needsAttention: attentionSchools.length,
      activeAlerts: alerts.filter((a) => a.level !== "low").length,
      alerts, recent,
    };
  }, [schools, orgs, docs]);

  const totalSchools = stats.totalSchools ?? schools.length;
  const bars = [
    { label: "Schools", value: totalSchools, cls: "b-school" },
    { label: "Organizations", value: orgs.length, cls: "b-org" },
    { label: "Compliant", value: data.compliantSchools, cls: "b-ok" },
    { label: "Needs Attention", value: data.needsAttention, cls: "b-warn" },
  ];
  const top = niceMax(Math.max(...bars.map((b) => b.value)));
  const ticks = Array.from({ length: 6 }, (_, i) => Math.round((top / 5) * (5 - i)));

  const kpis = [
    { label: "Total Schools", value: nf.format(totalSchools), icon: School, tone: "green", trend: <Trend value={stats.schoolsGrowth} suffix="since last month" /> },
    { label: "Total Organizations", value: nf.format(orgs.length), icon: Users, tone: "blue", trend: <span className="gd-trend flat">Registered organizations</span> },
    { label: "Students Covered", value: nf.format(stats.totalStudents ?? schools.reduce((n, s) => n + (s.students || 0), 0)), icon: GraduationCap, tone: "purple", trend: <Trend value={stats.studentsTrend} suffix="since last month" /> },
    { label: "Active Alerts", value: nf.format(data.activeAlerts), icon: TriangleAlert, tone: "red", trend: <Trend value={stats.attentionTrend} suffix="since last week" goodWhenDown /> },
  ];

  const AlertIcon = { high: CircleAlert, medium: TriangleAlert, low: Info };
  const quick = [
    { title: "School Monitoring", text: "View school details, compliance and inspection reports.", to: "/government/schools", icon: School, tone: "green" },
    { title: "Organization Monitoring", text: "Track organization performance and compliance.", to: "/government/organizations", icon: Users, tone: "blue" },
    { title: "Budget Allocation", text: "Allocate and review meal budgets across schools.", to: "/government/budget-allocation", icon: Wallet, tone: "purple" },
  ];

  return (
    <>
      {failed.length > 0 && (
        <div className="gd-warn" role="alert">
          <TriangleAlert size={18} />
          <span>Could not load {failed.join(" and ")} from the server, so those numbers may be incomplete.</span>
          <button onClick={onRetry}>Retry</button>
        </div>
      )}
      <section className="gd-welcome gd-welcome-wide">
        <div>
          <p className="gd-greet">{greeting},</p>
          <h2>Welcome to the MealMatic Government Portal!</h2>
          <p className="gd-welcome-text">
            Here&rsquo;s a quick overview of your schools, organizations, compliance
            status and recent updates{profile.jurisdiction ? ` for ${profile.jurisdiction}` : ""}.
          </p>
        </div>
        <Illustration />
      </section>

      <div className="gd-kpis">
        {kpis.map(({ label, value, icon: Icon, tone, trend }) => (
          <article key={label} className="gd-kpi">
            <span className={`gd-card-icon tone-${tone}`}><Icon size={26} /></span>
            <div>
              <small>{label}</small>
              <strong>{value}</strong>
              {trend}
            </div>
          </article>
        ))}
      </div>

      <div className="gd-mid">
        <section className="gd-panel">
          <h3>School &amp; Organization Overview</h3>
          <div className="gd-chart">
            <div className="gd-yaxis">{ticks.map((t, i) => <span key={`${i}-${t}`}>{t}</span>)}</div>
            <div className="gd-plot">
              {ticks.map((t, i) => <i key={`grid-${i}-${t}`} className="gd-gridline" />)}
              <div className="gd-bars">
                {bars.map((b) => (
                  <div key={b.label} className="gd-barcol">
                    <span className="gd-barval">{nf.format(b.value)}</span>
                    <div className={`gd-bar ${b.cls}`} style={{ height: `${(b.value / top) * 100}%` }} />
                  </div>
                ))}
              </div>
            </div>
          </div>
          <div className="gd-xaxis">{bars.map((b) => <span key={b.label}>{b.label}</span>)}</div>
        </section>

        <section className="gd-panel">
          <div className="gd-panel-head">
            <h3>Alerts &amp; Actions</h3>
            {data.alerts.length > 3 && (
              <button type="button" className="gd-pill-btn" onClick={() => setShowAllAlerts((v) => !v)} aria-expanded={showAllAlerts}>
                {showAllAlerts ? "Show fewer" : `View all alerts (${data.alerts.length})`} <ArrowRight size={14} />
              </button>
            )}
          </div>
          {data.alerts.length === 0 && <p className="gd-empty-note">No active alerts. Everything looks good.</p>}
          <ul className="gd-alerts">
            {(showAllAlerts ? data.alerts : data.alerts.slice(0, 3)).map((a) => {
              const Icon = AlertIcon[a.level];
              return (
                <li key={a.title}>
                  <Link to={a.to}>
                    <span className={`gd-sev ${a.level}`}><Icon size={14} /> {a.level[0].toUpperCase() + a.level.slice(1)}</span>
                    <span className="gd-alert-text"><strong>{a.title}</strong><small>{a.text}</small></span>
                    <ChevronRight size={16} />
                  </Link>
                </li>
              );
            })}
          </ul>
        </section>
      </div>

      <section className="gd-panel gd-recent">
        <h3>Recent Activity</h3>
        <table>
          <thead>
            <tr><th>Name</th><th>Type</th><th>Status</th><th>Last Update</th><th>Action</th></tr>
          </thead>
          <tbody>
            {data.recent.length === 0 && (
              <tr><td colSpan={5} className="gd-empty">No schools or organizations in your jurisdiction yet.</td></tr>
            )}
            {data.recent.map((r) => (
              <tr key={r.key}>
                <td>{r.name}</td>
                <td>{r.type}</td>
                <td>
                  <span className={`gd-status ${r.tone}`}>{r.status}</span>
                  <small className="gd-calc"> calculated</small>
                </td>
                <td>{r.date ? formatDate(r.date) : "No activity yet"}</td>
                <td><Link to={r.to} className="gd-view">View <ArrowRight size={13} /></Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="gd-quick">
        <div className="gd-quick-intro">
          <h3>Quick Access</h3>
          <p>Jump to key sections and tools.</p>
        </div>
        {quick.map(({ title, text, to, icon: Icon, tone }) => (
          <Link key={title} to={to} className="gd-quick-card">
            <span className={`gd-card-icon tone-${tone}`}><Icon size={22} /></span>
            <span><strong>{title}</strong><small>{text}</small></span>
            <ChevronRight size={16} />
          </Link>
        ))}
      </section>
    </>
  );
}

export default function GovernmentDashboard() {
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [overview, setOverview] = useState(null); // { schools, orgs, stats, docs, failed }
  const [loadError, setLoadError] = useState("");
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setLoadError("");
    (async () => {
      let p;
      try {
        p = await getGovernmentProfile();
      } catch (err) {
        if (!alive) return;
        setLoadError(err.message || "Could not reach the server.");
        setLoading(false);
        return;
      }
      if (!alive) return;
      setProfile(p);

      // The overview is only for completed profiles; skip the extra calls otherwise.
      if (p?.completed) {
        const [sch, org, doc] = await Promise.allSettled([getSchools(), getOrganizations(), getDocuments()]);
        if (!alive) return;
        const ok = (r) => r.status === "fulfilled";
        const schools = ok(sch) ? sch.value.schools || [] : [];
        setOverview({
          schools,
          stats: ok(sch) ? sch.value.stats || {} : {},
          orgs: ok(org) ? org.value || [] : [],
          docs: ok(doc) && Array.isArray(doc.value) ? doc.value : [],
          failed: [!ok(sch) && "schools", !ok(org) && "organizations"].filter(Boolean),
        });
      }
      setLoading(false);
    })();
    return () => { alive = false; };
  }, [reload]);

  const complete = Boolean(profile?.completed);
  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";

  return (
    <GovernmentLayout
      active="dashboard"
      profileComplete={complete}
      {...(complete && !loading ? {
        title: "Overview & Monitoring",
        subtitle: "Track schools, organizations, compliance and alerts across your jurisdiction.",
      } : {})}
    >
      {loading ? (
        <p className="gd-loading">Loading your dashboard…</p>
      ) : loadError ? (
        <div className="gx-state">
          <strong>Could not load your dashboard</strong>
          {loadError}
          <div style={{ marginTop: 14 }}>
            <button className="gx-btn" onClick={() => setReload((n) => n + 1)}>Try again</button>
          </div>
        </div>
      ) : complete && overview ? (
        <Overview profile={profile} {...overview} onRetry={() => setReload((n) => n + 1)} />
      ) : (
        <>
          <div className="gd-top">
            <section className="gd-welcome">
              <div>
                <p className="gd-greet">{greeting},</p>
                <h2>Welcome to the<br />MealMatic Government Portal!</h2>
                <p className="gd-welcome-text">
                  {complete
                    ? `Your profile is complete${profile.jurisdiction ? ` for ${profile.jurisdiction}` : ""}. You can now monitor schools and organizations in your jurisdiction.`
                    : "Your account is active, but your government profile has not been completed yet. Please complete your profile to access the full dashboard and manage school nutrition programs efficiently."}
                </p>
              </div>
              <Illustration />
            </section>

            <section className="gd-setup">
              <span className="gd-setup-icon"><FileText size={26} /></span>
              {complete ? (
                <>
                  <h3>Profile complete</h3>
                  <p>Pick up where oversight matters most.</p>
                  <Link to="/government/organizations" className="gd-btn">
                    <Building2 size={18} /> Open Organization Monitoring <ArrowRight size={18} />
                  </Link>
                </>
              ) : (
                <>
                  <h3>Profile Setup Required</h3>
                  <p>Complete your government profile to unlock full access to the portal and start managing school nutrition programs.</p>
                  <div className="gd-progress-row"><span>Profile Completion</span><b>0%</b></div>
                  <div className="gd-progress"><i style={{ width: "0%" }} /></div>
                  <Link to="/government/profile" className="gd-btn">
                    <Building2 size={18} /> Complete Government Profile <ArrowRight size={18} />
                  </Link>
                  <small>It only takes about 5–10 minutes.</small>
                </>
              )}
            </section>
          </div>

          <h2 className="gd-section">Quick Access</h2>
          <p className="gd-section-sub">
            {complete
              ? "Your tools. Pages marked soon are on the way."
              : "Once your profile is complete, you'll be able to access all features below."}
          </p>

          <div className="gd-cards">
            {CARDS.map(({ title, text, icon: Icon, tone }) => (
              <article key={title} className={`gd-card${complete ? "" : " is-locked"}`}>
                <span className={`gd-card-icon tone-${tone}`}><Icon size={26} /></span>
                <h3>{title}</h3>
                <p>{text}</p>
                <div className="gd-card-foot">
                  {complete ? <span>Coming soon</span> : (<><Lock size={14} /> <span>Complete profile to unlock</span></>)}
                  <ArrowRight size={14} />
                </div>
              </article>
            ))}
          </div>

          <section className="gd-footer-note">
            <Sprout size={26} />
            <div>
              <strong>Together for Better Nutrition</strong>
              <p>Complete your profile and help us ensure healthier meals, better learning and a healthier future for every student.</p>
            </div>
          </section>
        </>
      )}
    </GovernmentLayout>
  );
}

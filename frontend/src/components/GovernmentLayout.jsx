import { useEffect, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import {
  LayoutDashboard, School, Building2, ArrowLeftRight, Wallet,
  FileText,
  UserRoundCog, Bell, User, ChevronDown, Leaf, Lock,
} from "lucide-react";
import { getGovernmentProfile, getSchools } from "../services/governmentMonitoringApi";
import { clearSession } from "../utils/logout";
import { LogOut } from "lucide-react";
import "./GovernmentLayout.css";
import "./GovernmentShared.css";

// Notifications are built from the same school data the dashboard uses.
function buildNotifications(schools) {
  const out = [];
  for (const s of schools) {
    const to = `/government/schools/${s.id}`;
    if (s.status === "Needs Attention") out.push({ text: `${s.name}: needs attention`, to });
    else if (s.status === "No Data") out.push({ text: `${s.name}: no data yet`, to });
    if (s.meals === "Delayed") out.push({ text: `${s.name}: meal delivery delayed`, to });
  }
  return out;
}

// `key` matches the `active` prop each page passes in.
export const NAV = [
  { key: "dashboard", to: "/government/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { key: "school-monitoring", to: "/government/schools", label: "School Monitoring", icon: School },
  { key: "organization-monitoring", to: "/government/organizations", label: "Organization Monitoring", icon: Building2 },
  { key: "school-allocation", to: "/government/school-allocation", label: "School Allocation", icon: ArrowLeftRight },
  { key: "budget-allocation", to: "/government/budget-allocation", label: "Budget Allocation", icon: Wallet },
  { key: "documents", to: "/government/documents", label: "Documents & Guidelines", icon: FileText },
];

const PROFILE_ITEM = { key: "profile", to: "/government/profile", label: "Profile Setup", icon: UserRoundCog };

export default function GovernmentLayout({
  active,
  profileComplete = true,
  title = "Government Portal",
  subtitle = "Safe Meals · Healthy Students · Stronger Tomorrow",
  children,
}) {
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const [officer, setOfficer] = useState("");
  const [bellOpen, setBellOpen] = useState(false);
  const [notes, setNotes] = useState([]);

  useEffect(() => {
    getGovernmentProfile().then((p) => setOfficer(p.officerName || "")).catch(() => {});
  }, []);
  useEffect(() => {
    // Fails quietly (no notifications) when the profile is not complete yet.
    getSchools().then((d) => setNotes(buildNotifications(d.schools || []))).catch(() => setNotes([]));
  }, []);
  // Until the profile is saved only "Profile Setup" is reachable.
  const items = profileComplete ? NAV : [...NAV, PROFILE_ITEM];

  const logout = () => {
    clearSession();
    navigate("/login", { replace: true });
  };

  return (
    <div className="gov-shell">
      <aside className="gov-sidebar">
        <div className="gov-brand">
          <span className="gov-logo"><Leaf size={22} /></span>
          <span>
            <strong>MealMatic</strong>
            <small>Eat · Learn · Grow</small>
          </span>
        </div>
        <div className="gov-sidebar-label">GOVERNMENT PORTAL</div>
        <nav className="gov-nav">
          {items.map(({ key, to, label, icon: Icon }) => {
            const locked = !profileComplete && key !== "profile";
            if (locked) {
              return (
                <span key={key} className="gov-nav-item is-disabled" aria-disabled="true">
                  <Icon size={18} /><span>{label}</span><Lock size={13} className="gov-nav-lock" />
                </span>
              );
            }
            return (
              <NavLink key={key} to={to} className={`gov-nav-item${active === key ? " is-active" : ""}`}>
                <Icon size={18} /><span>{label}</span>
              </NavLink>
            );
          })}
        </nav>
        <div className="gov-sidebar-foot">
          <Leaf size={30} opacity={0.7} />
          <p>Better Meals<br />Brighter Futures ♡</p>
          <button type="button" className="gov-sidebar-logout" onClick={logout}><LogOut size={17} /> Logout</button>
        </div>
      </aside>

      <div className="gov-main">
        <header className="gov-topbar">
          <div>
            <h1>{title}</h1>
            <p>{subtitle}</p>
          </div>
          <div className="gov-topbar-right">
            <div className="gov-bell-wrap" style={{ position: "relative" }}>
              <button className="gov-bell" aria-label="Notifications" aria-expanded={bellOpen} onClick={() => setBellOpen((o) => !o)}>
                <Bell size={20} />{notes.length > 0 && <i />}
              </button>
              {bellOpen && (
                <div className="gov-menu" style={{ position: "absolute", right: 0, top: "100%", minWidth: 280, zIndex: 20, padding: "8px 0" }}>
                  {notes.length === 0 && <div style={{ padding: "10px 16px", fontSize: 14 }}>No notifications</div>}
                  {notes.slice(0, 8).map((n) => (
                    <Link key={n.text} to={n.to} onClick={() => setBellOpen(false)}
                      style={{ display: "block", padding: "8px 16px", fontSize: 14, color: "inherit", textDecoration: "none" }}>{n.text}</Link>
                  ))}
                  {notes.length > 8 && <div style={{ padding: "8px 16px", fontSize: 12 }}>+{notes.length - 8} more in School Monitoring</div>}
                </div>
              )}
            </div>
            <div className="gov-user">
              <button className="gov-user-btn" onClick={() => setMenuOpen((o) => !o)} aria-expanded={menuOpen}>
                <span className="gov-avatar"><User size={20} /></span>
                <span className="gov-user-text">
                  <strong>{officer || "Government Admin"}</strong>
                  <small>{profileComplete ? "Administrator" : "Complete Profile"}</small>
                </span>
                <ChevronDown size={16} />
              </button>
              {menuOpen && (
                <div className="gov-menu">
                  <Link to="/government/profile" onClick={() => setMenuOpen(false)} style={{ display: "block", padding: "10px 24px", fontSize: 14, color: "inherit", textDecoration: "none" }}>Profile</Link>
                </div>
              )}
            </div>
          </div>
        </header>
        <main className="gov-content">{children}</main>
      </div>
    </div>
  );
}

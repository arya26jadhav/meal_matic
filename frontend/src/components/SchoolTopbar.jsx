import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bell, ChevronDown, School, UserCog } from "lucide-react";
import { useSchoolProfile } from "./SchoolGuard";
import "../styles/schoolTopbar.css";

// Shared header for every school-portal page.
// The school name / UDISE / location come from the profile saved under the
// logged-in email. The bell lists the live pending actions; the account menu
// holds the profile link only (logout lives in the sidebar).
export default function SchoolTopbar() {
  const navigate = useNavigate();
  const { school, actions } = useSchoolProfile();

  const email = localStorage.getItem("user_email") || "";
  const name = school?.school_name?.trim() || "Your School";
  const meta = [
    school?.udise_code ? `UDISE ${school.udise_code}` : null,
    school?.location || null,
  ].filter(Boolean);
  const pending = actions || [];
  const count = pending.length;

  // Only one dropdown is open at a time: "bell", "account" or null.
  const [menu, setMenu] = useState(null);
  const wrapRef = useRef(null);

  useEffect(() => {
    if (!menu) return undefined;
    const onDown = (e) => { if (wrapRef.current && !wrapRef.current.contains(e.target)) setMenu(null); };
    const onKey = (e) => { if (e.key === "Escape") setMenu(null); };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [menu]);

  const toggle = (which) => setMenu((m) => (m === which ? null : which));

  return (
    <header className="sch-topbar">
      <div className="sch-topbar-school">
        <div className="sch-topbar-icon" aria-hidden="true">
          <School size={26} />
        </div>
        <div className="sch-topbar-text">
          <h2 title={name}>{name}</h2>
          {meta.length > 0 && (
            <div className="sch-topbar-meta">
              {meta.map((m, i) => (
                <React.Fragment key={m}>
                  {i > 0 && <span className="sch-topbar-dot">•</span>}
                  <span>{m}</span>
                </React.Fragment>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="sch-topbar-right" ref={wrapRef}>
        <div className="sch-topbar-notify">
          <button
            type="button"
            className="sch-topbar-bell"
            onClick={() => toggle("bell")}
            aria-haspopup="true"
            aria-expanded={menu === "bell"}
            aria-label={count ? `${count} pending actions` : "No pending actions"}
            title={count ? `${count} pending action${count === 1 ? "" : "s"}` : "Nothing pending"}
          >
            <Bell size={20} />
            {count > 0 && <span className="sch-topbar-badge">{count > 9 ? "9+" : count}</span>}
          </button>

          {menu === "bell" && (
            <div className="sch-topbar-notify-menu" role="menu">
              <div className="sch-topbar-notify-head">Pending actions</div>
              {count === 0 && <p className="sch-topbar-empty">Nothing pending right now.</p>}
              {pending.map((a) => (
                <button
                  key={a.id}
                  type="button"
                  role="menuitem"
                  onClick={() => { setMenu(null); navigate(a.path); }}
                >
                  <strong>{a.title}</strong>
                  {a.text && <small>{a.text}</small>}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="sch-topbar-account">
          <button
            type="button"
            className="sch-topbar-user"
            onClick={() => toggle("account")}
            aria-haspopup="menu"
            aria-expanded={menu === "account"}
            aria-label="Account menu"
          >
            <span className="sch-topbar-avatar">
              {name
                .replace(/[^A-Za-z ]/g, " ")
                .trim()
                .split(/\s+/)
                .map((w) => w[0])
                .join("")
                .slice(0, 2)
                .toUpperCase() || "SA"}
            </span>
            <span className="sch-topbar-user-text">
              <strong>School Admin</strong>
              {email && <small title={email}>{email}</small>}
            </span>
            <ChevronDown size={16} className={menu === "account" ? "sch-topbar-chev open" : "sch-topbar-chev"} />
          </button>

          {menu === "account" && (
            <div className="sch-topbar-menu" role="menu">
              <button type="button" role="menuitem" onClick={() => { setMenu(null); navigate("/school-profile"); }}>
                <UserCog size={16} /> School Profile
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}

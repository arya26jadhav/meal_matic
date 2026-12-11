import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Search, Building2, ChevronRight, RefreshCw, Landmark } from "lucide-react";

import OrganizationLayout from "../components/organization/OrganizationLayout";
import ServiceChips from "../components/ServiceChips";
import { getOrganizationSchools, getOrganizationSchool, resolveOrganizationId } from "../services/organizationApi";

import "./Schools.css";

// Schools are allocated to this organization by the Government portal
// (Government -> School Allocation). This page only shows them - an organization
// cannot add or remove schools itself. The list re-loads every minute and when the
// tab regains focus, so a new allocation appears without a manual refresh.
const REFRESH_MS = 60_000;

const fmtDate = (d) => {
  if (!d) return "—";
  const dt = new Date(`${String(d).slice(0, 10)}T00:00:00`);
  return Number.isNaN(dt.getTime())
    ? String(d)
    : dt.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
};

export default function OrganizationSchools() {
  const [schools, setSchools] = useState([]);
  const [selected, setSelected] = useState(null);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [others, setOthers] = useState([]); // other organizations serving the selected school

  const load = useCallback(async ({ silent = false } = {}) => {
    try {
      if (!silent) setLoading(true);
      setError("");
      const id = await resolveOrganizationId();
      const rows = await getOrganizationSchools(id);
      const list = Array.isArray(rows) ? rows : [];
      setSchools(list);
      setSelected((prev) => (prev && list.find((x) => x.school_id === prev.school_id)) || list[0] || null);
    } catch (e) {
      setError(e.message || "Failed to load schools.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(() => load({ silent: true }), REFRESH_MS);
    const onFocus = () => load({ silent: true });
    window.addEventListener("focus", onFocus);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", onFocus);
    };
  }, [load]);

  // Who else serves the selected school, and what they serve (so you know what is yours and what is not).
  useEffect(() => {
    let live = true;
    setOthers([]);
    if (!selected) return undefined;
    resolveOrganizationId()
      .then((id) => getOrganizationSchool(id, selected.school_id))
      .then((d) => { if (live) setOthers(d.other_providers || []); })
      .catch(() => {});
    return () => { live = false; };
  }, [selected?.school_id]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return schools.filter((s) =>
      `${s.school_name} ${s.location || ""} ${s.udise_code || ""}`.toLowerCase().includes(q)
    );
  }, [schools, search]);

  return (
    <OrganizationLayout title="Schools" subtitle="Allocated Schools">
      <main className="school-page">
        <div className="page-header">
          <div>
            <h1>Schools</h1>
            <p>Schools allocated to your organization by the government, with their service period.</p>
          </div>

          <div className="page-actions">
            <div className="search">
              <Search size={18} />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search schools..."
              />
            </div>
            <button className="secondary-button" onClick={() => load()} disabled={loading}>
              <RefreshCw size={16} /> Refresh
            </button>
          </div>
        </div>

        <div className="alloc-note">
          <Landmark size={18} />
          <span>
            Schools are assigned to you through the government's School Allocation. New allocations
            show up here automatically.
          </span>
        </div>

        {error && <div className="org-error">{error}</div>}

        <div className="schools-layout">
          {/* ---------------- list ---------------- */}
          <div className="school-list card">
            <h2>Schools in active service ({filtered.length})</h2>

            {loading && <div className="empty-state">Loading allocated schools...</div>}

            {!loading &&
              filtered.map((s) => (
                <div
                  key={s.school_id}
                  className={`school-list-item ${selected?.school_id === s.school_id ? "selected" : ""}`}
                  onClick={() => setSelected(s)}
                >
                  <div className="school-icon"><Building2 size={22} /></div>
                  <div>
                    <strong>{s.school_name}</strong>
                    <span>{s.location || "Location not available"}</span>
                    <small>UDISE: {s.udise_code || "—"}</small>
                    <ServiceChips services={s.services} />
                    <em>{s.service_status || "active"}</em>
                  </div>
                  <ChevronRight size={18} />
                </div>
              ))}

            {!loading && !filtered.length && (
              <div className="empty-state">
                {schools.length
                  ? "No schools match your search."
                  : "No schools have been allocated to your organization yet. They will appear here once the government allocates them."}
              </div>
            )}
          </div>

          {/* ---------------- details ---------------- */}
          <div className="school-details">
            {selected ? (
              <>
                <div className="school-profile-header card">
                  <div className="school-heading">
                    <div className="large-school-icon"><Building2 /></div>
                    <div>
                      <h1>{selected.school_name}</h1>
                      <p>{selected.location || "—"} | UDISE: {selected.udise_code || "—"}</p>
                    </div>
                  </div>
                  <span className="active-badge">● {selected.service_status || "active"}</span>
                </div>

                <div className="school-tabs card">
                  <a className="tab-active" href="#profile">Profile</a>
                  <Link to={`/organization/budget?school_id=${selected.school_id}`}>Budget</Link>
                  <a href="#service">Period of Service</a>
                  <Link to="/organization/performance">Performance</Link>
                  <Link to="/organization/meal-planning">Meal Schedule</Link>
                </div>

                <div id="profile" className="detail-grid">
                  <section className="card">
                    <h2>School Profile</h2>
                    <div className="profile-grid">
                      <div><label>School Name</label><strong>{selected.school_name}</strong></div>
                      <div><label>UDISE Code</label><strong>{selected.udise_code || "—"}</strong></div>
                      <div><label>School Type</label><strong>{selected.school_type || "—"}</strong></div>
                      <div><label>Contact</label><strong>{selected.school_contact || "—"}</strong></div>
                      <div><label>Email</label><strong>{selected.school_email || "—"}</strong></div>
                      <div><label>Headmaster</label><strong>{selected.headmaster_name || "—"}</strong></div>
                    </div>
                  </section>

                  <section className="card" style={{ gridColumn: "1 / -1" }}>
                    <h2>What you serve at this school</h2>
                    <ServiceChips services={selected.services} />
                    {others.length > 0 && (
                      <div style={{ marginTop: 14 }}>
                        <label style={{ display: "block", fontSize: 12, color: "#6f8279", marginBottom: 6 }}>Also serving this school</label>
                        {others.map((o) => (
                          <div key={o.organization_id} style={{ marginBottom: 6 }}>
                            <strong style={{ fontSize: 13 }}>{o.organization_name}</strong>
                            <div><ServiceChips services={o.services} /></div>
                          </div>
                        ))}
                      </div>
                    )}
                  </section>

                  <section id="service" className="card">
                    <h2>Period of Service</h2>
                    <div className="quick-stat">📅<span>Start</span><strong>{fmtDate(selected.operation_start_date)}</strong></div>
                    <div className="quick-stat">📅<span>End</span><strong>{selected.operation_end_date ? fmtDate(selected.operation_end_date) : "Ongoing"}</strong></div>
                    <div className="quick-stat">●<span>Status</span><strong>{selected.service_status || "—"}</strong></div>
                  </section>
                </div>
              </>
            ) : (
              !loading && <div className="card empty-state">Select an allocated school.</div>
            )}
          </div>
        </div>
      </main>
    </OrganizationLayout>
  );
}

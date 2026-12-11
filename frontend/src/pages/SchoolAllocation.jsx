import { useCallback, useEffect, useState } from "react";
import { Search, BarChart3, Building2, School, Clock, Trash2, ArrowRight, ChevronRight, ChevronLeft } from "lucide-react";
import GovernmentLayout from "../components/GovernmentLayout";
import { PageHeader, Toast, useLocations, useDebounced } from "../components/GovernmentPageParts";
import ServiceChips from "../components/ServiceChips";
import {
  getOrganizations, getAllocationSchools, allocateSchools, getAllocationSummary, removeAllocation,
  getServiceCategories, updateAssignmentServices,
} from "../services/governmentPortalApi";
import "./AllocationFix.css";

const statusOf = (o) => (o.assigned === 0 ? "Not Assigned" : o.assigned >= o.total ? "Fully Assigned" : "Partially Assigned");
const statusClass = { "Not Assigned": "badge-none", "Partially Assigned": "badge-partial", "Fully Assigned": "badge-full" };
const isNgo = (t) => (t || "").toLowerCase() === "ngo";

// ---- Pagination with ellipsis (1 2 3 4 5 … 18) ----
function getPages(current, total) {
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);
  if (current <= 4) return [1, 2, 3, 4, 5, "…", total];
  if (current >= total - 3) return [1, "…", total - 4, total - 3, total - 2, total - 1, total];
  return [1, "…", current - 1, current, current + 1, "…", total];
}

function useLocalPagination(items, size) {
  const [page, setPage] = useState(1);
  const pages = Math.max(1, Math.ceil(items.length / size));
  useEffect(() => { if (page > pages) setPage(pages); }, [page, pages]);
  const current = Math.min(page, pages);
  const slice = items.slice((current - 1) * size, current * size);
  return { page: current, pages, setPage, slice, size };
}

function AllocPager({ page, pages, setPage, size, total, label }) {
  const from = total ? (page - 1) * size + 1 : 0;
  const to = Math.min(page * size, total);
  return (
    <div className="alloc-pager">
      <span>Showing {from}–{to} of {total} {label}</span>
      {pages > 1 && (
        <div className="alloc-pager-btns">
          <button type="button" aria-label="Previous page" disabled={page === 1} onClick={() => setPage(page - 1)}>
            <ChevronLeft size={14} />
          </button>
          {getPages(page, pages).map((p, i) =>
            p === "…" ? (
              <span key={`dots-${i}`} className="dots">…</span>
            ) : (
              <button key={p} type="button" className={p === page ? "on" : ""} onClick={() => setPage(p)}>{p}</button>
            )
          )}
          <button type="button" aria-label="Next page" disabled={page === pages} onClick={() => setPage(page + 1)}>
            <ChevronRight size={14} />
          </button>
        </div>
      )}
    </div>
  );
}

// Tick what the organization will serve; a short note per item is optional (e.g. "2 per child").
// value = { CATEGORY: "note" }
function ServicePicker({ categories, value, onChange }) {
  const toggle = (key) => {
    const next = { ...value };
    if (key in next) delete next[key]; else next[key] = "";
    onChange(next);
  };
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))", gap: "6px 12px" }}>
      {categories.map((c) => (
        <div key={c.key}>
          <label style={{ display: "flex", gap: 6, alignItems: "center", fontSize: 13 }}>
            <input type="checkbox" className="checkbox" checked={c.key in value} onChange={() => toggle(c.key)} /> {c.label}
          </label>
          {c.key in value && (
            <input className="input" style={{ marginTop: 4, width: "100%" }} placeholder="Note (optional)"
              maxLength={300} value={value[c.key]} onChange={(e) => onChange({ ...value, [c.key]: e.target.value })} />
          )}
        </div>
      ))}
    </div>
  );
}

const toServices = (obj) => Object.entries(obj).map(([category, details]) => ({ category, details }));

export default function SchoolAllocation() {
  const loc = useLocations();

  const [orgs, setOrgs] = useState([]);
  const [schools, setSchools] = useState([]);
  const [selectedOrgId, setSelectedOrgId] = useState(null);
  const [selected, setSelected] = useState([]);
  const [categories, setCategories] = useState([]);
  const [chosen, setChosen] = useState({});            // services for the next allocation
  const [editing, setEditing] = useState(null);        // { assignmentId, value } while editing one organization's services
  const [toast, setToast] = useState("");
  const [loading, setLoading] = useState(true);

  const [orgSearch, setOrgSearch] = useState("");
  const [orgType, setOrgType] = useState("All");
  const [stateId, setStateId] = useState("");
  const [districtId, setDistrictId] = useState("");

  const [schoolSearch, setSchoolSearch] = useState("");
  const [schoolStateId, setSchoolStateId] = useState("");
  const [schoolDistrictId, setSchoolDistrictId] = useState("");
  const todayIso = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const [assignmentStart, setAssignmentStart] = useState(todayIso);
  const [assignmentEnd, setAssignmentEnd] = useState(() => {
    const d = new Date(); d.setMonth(d.getMonth() + 3);
    return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  });

  const debouncedOrgSearch = useDebounced(orgSearch);
  const debouncedSchoolSearch = useDebounced(schoolSearch);

  const loadOrgs = useCallback(async () => {
    try {
      const data = await getOrganizations({ search: debouncedOrgSearch, orgType, stateId, districtId });
      setOrgs(data);
      setSelectedOrgId((prev) => (data.some((o) => o.organization_id === prev) ? prev : data[0]?.organization_id ?? null));
    } catch (e) { setToast(e.message); }
  }, [debouncedOrgSearch, orgType, stateId, districtId]);

  const loadSchools = useCallback(async () => {
    try {
      setSchools(await getAllocationSchools({ search: debouncedSchoolSearch, stateId: schoolStateId, districtId: schoolDistrictId }));
    } catch (e) { setToast(e.message); }
  }, [debouncedSchoolSearch, schoolStateId, schoolDistrictId]);

  useEffect(() => { loadOrgs().finally(() => setLoading(false)); }, [loadOrgs]);
  useEffect(() => { loadSchools(); }, [loadSchools]);
  useEffect(() => { getServiceCategories().then(setCategories).catch((e) => setToast(e.message)); }, []);
  useEffect(() => { if (loc.error) setToast(loc.error); }, [loc.error]);

  const orgPager = useLocalPagination(orgs, 6);
  const active = orgs.find((o) => o.organization_id === selectedOrgId);
  const remaining = active ? active.total - active.assigned : 0;

  const toggle = (id) => setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));

  const handleAllocate = async () => {
    if (!active || selected.length === 0) return;
    if (selected.length > remaining) {
      setToast(`Only ${remaining} school(s) remaining for this organization`);
      return;
    }
    if (!assignmentStart || !assignmentEnd || assignmentEnd < assignmentStart) {
      setToast("Choose a valid assignment start date and end date.");
      return;
    }
    try {
      if (Object.keys(chosen).length === 0) {
        setToast("Tick what this organization will serve (e.g. Roti, Plates). Choose \"Full meal\" if it does everything.");
        return;
      }
      const res = await allocateSchools(active.organization_id, selected, assignmentStart, assignmentEnd, toServices(chosen));
      setToast(res.message);
      setSelected([]);
      await Promise.all([loadOrgs(), loadSchools()]);
    } catch (e) { setToast(e.message); }
  };

  const handleRemove = async (school, entry) => {
    if (!window.confirm(`Remove ${entry.organization_name} from ${school.school_name}?`)) return;
    try {
      const res = await removeAllocation(school.school_id, entry.organization_id);
      setToast(res.message);
      await Promise.all([loadOrgs(), loadSchools()]);
    } catch (e) { setToast(e.message); }
  };

  const saveEdit = async () => {
    if (!editing) return;
    if (Object.keys(editing.value).length === 0) { setToast("Tick at least one service."); return; }
    try {
      await updateAssignmentServices(editing.assignmentId, toServices(editing.value));
      setToast("Services updated.");
      setEditing(null);
      await loadSchools();
    } catch (e) { setToast(e.message); }
  };

  const showSummary = async () => {
    try {
      const s = await getAllocationSummary();
      setToast(`${s.assigned_schools} of ${s.total_schools} schools allocated · ${s.unassigned_schools} unassigned · ${s.organizations} organizations`);
    } catch (e) { setToast(e.message); }
  };

  return (
    <GovernmentLayout active="school-allocation" profileComplete>
      <div className="gp alloc-page">
        <PageHeader icon={School} title="Allocate Schools to Organizations"
          subtitle="Assign schools to registered organizations for meal program implementation." />

        <div className="card filters">
          <div className="search">
            <Search size={15} />
            <input className="input" placeholder="Search organizations..." value={orgSearch} onChange={(e) => setOrgSearch(e.target.value)} />
          </div>
          <label className="field">Organization Type
            <select className="select" value={orgType} onChange={(e) => setOrgType(e.target.value)}>
              <option>All</option><option>NGO</option><option>Supplier</option>
            </select>
          </label>
          <label className="field">State
            <select className="select" value={stateId} onChange={(e) => { setStateId(e.target.value); setDistrictId(""); }}>
              <option value="">All</option>
              {loc.states.map((s) => <option key={s.unit_id} value={s.unit_id}>{s.unit_name}</option>)}
            </select>
          </label>
          <label className="field">District
            <select className="select" value={districtId} onChange={(e) => setDistrictId(e.target.value)}>
              <option value="">All</option>
              {loc.districtsOf(stateId).map((d) => <option key={d.unit_id} value={d.unit_id}>{d.unit_name}</option>)}
            </select>
          </label>
          <button className="btn btn-primary" onClick={showSummary}><BarChart3 size={15} /> View Allocation Summary</button>
        </div>

        <div className="two-col alloc-two-col">
          <div style={{ display: "flex", flexDirection: "column", gap: 14, minWidth: 0 }}>
          {/* Organizations */}
          <div className="card">
            <div className="card-title">
              <div className="ic"><Building2 size={16} /></div>
              <div><h3>Organizations</h3><small>Select an organization to assign schools</small></div>
            </div>
            <div className="alloc-table-scroll">
              <table className="table">
                <thead><tr><th>Organization Name</th><th>Type</th><th>Schools Assigned</th><th>Status</th><th>Actions</th></tr></thead>
                <tbody>
                  {orgPager.slice.map((o) => {
                    const st = statusOf(o);
                    return (
                      <tr key={o.organization_id} className={o.organization_id === selectedOrgId ? "selected" : ""}
                        onClick={() => { setSelectedOrgId(o.organization_id); setSelected([]); }}>
                        <td><div className="cell-main"><div className="avatar"><Building2 size={16} /></div><div><b>{o.name}</b><small>{o.code}</small></div></div></td>
                        <td><span className={`badge ${isNgo(o.type) ? "badge-ngo" : "badge-supplier"}`}>{o.type || "—"}</span></td>
                        <td>{o.assigned} / {o.total}</td>
                        <td><span className={`badge ${statusClass[st]}`}>{st}</span></td>
                        <td><button className="btn btn-primary btn-sm">Assign Schools <ChevronRight size={12} /></button></td>
                      </tr>
                    );
                  })}
                  {!loading && orgs.length === 0 && <tr><td colSpan={5} style={{ textAlign: "center", color: "#5f7a6e" }}>No organizations found. Organizations must register on the platform before schools can be allocated to them.</td></tr>}
                </tbody>
              </table>
            </div>
            <AllocPager {...orgPager} total={orgs.length} label="organizations" />
          </div>

            <div className="card" style={{ padding: 14, marginTop: 14, marginBottom: 0 }}>
              <div style={{ fontWeight: 700, marginBottom: 6 }}>Organization service period</div>
              <div className="filters" style={{ marginBottom: 0 }}>
                <label className="field">Start date
                  <input className="input" type="date" min={todayIso} value={assignmentStart} onChange={(e) => setAssignmentStart(e.target.value)} />
                </label>
                <label className="field">End date
                  <input className="input" type="date" min={assignmentStart || todayIso} value={assignmentEnd} onChange={(e) => setAssignmentEnd(e.target.value)} />
                </label>
              </div>
              <small style={{ display: "block", marginTop: 6, color: "#5f7a6e" }}>The school portal shows this organization only between these dates.</small>
            </div>

          </div>

          {/* Schools */}
          <div className="card">
            <div className="card-title">
              <div className="ic"><School size={16} /></div>
              <div><h3>Allocate Schools</h3><small>Select schools to assign to {active?.name ?? "an organization"}</small></div>
            </div>
            {active && (
              <div className="summary-strip">
                <div className="cell-main">
                  <div className="avatar"><Building2 size={16} /></div>
                  <div><b>{active.name}</b><small>{active.code} | {active.type}</small></div>
                </div>
                <div className="stat"><School size={18} /><div><b>{active.assigned}</b><small>Schools Assigned</small></div></div>
                <div className="stat"><Clock size={18} /><div><b>{remaining}</b><small>Schools Remaining</small></div></div>
              </div>
            )}
            <div className="filters" style={{ marginBottom: 10 }}>
              <div className="search">
                <Search size={15} />
                <input className="input" placeholder="Search schools..." value={schoolSearch} onChange={(e) => setSchoolSearch(e.target.value)} />
              </div>
              <label className="field">State
                <select className="select" style={{ minWidth: 100 }} value={schoolStateId} onChange={(e) => { setSchoolStateId(e.target.value); setSchoolDistrictId(""); }}>
                  <option value="">All</option>
                  {loc.states.map((s) => <option key={s.unit_id} value={s.unit_id}>{s.unit_name}</option>)}
                </select>
              </label>
              <label className="field">District
                <select className="select" style={{ minWidth: 100 }} value={schoolDistrictId} onChange={(e) => setSchoolDistrictId(e.target.value)}>
                  <option value="">All</option>
                  {loc.districtsOf(schoolStateId).map((d) => <option key={d.unit_id} value={d.unit_id}>{d.unit_name}</option>)}
                </select>
              </label>
            </div>
            <div className="sch-list" style={{ maxHeight: 380, overflowY: "auto" }}>
              {schools.map((s) => {
                const entries = s.organizations || [];
                const mine = !!active && entries.some((o) => o.organization_id === active.organization_id);
                return (
                  <div key={s.school_id} className={`sch-row ${mine ? "mine" : ""}`}>
                    <div className="sch-head">
                      <input type="checkbox" className="checkbox" disabled={!active || mine}
                        checked={mine || selected.includes(s.school_id)} onChange={() => toggle(s.school_id)} />
                      <div className="sch-title">
                        <b>{s.school_name}</b>
                        <small>{[s.udise_code, s.district].filter(Boolean).join(" · ") || "—"}</small>
                      </div>
                    </div>
                    {entries.length === 0 ? (
                      <div className="sch-none">Not allocated to any organization yet</div>
                    ) : (
                      <div className="sch-orgs">
                        {entries.map((o) => (
                          <div key={o.assignment_id} className="sch-org">
                            <div className="sch-org-top">
                              <b>{o.organization_name}</b>
                              <span className="sch-org-actions">
                                <button className="btn btn-outline btn-sm"
                                  onClick={() => setEditing({ assignmentId: o.assignment_id, value: Object.fromEntries(o.services.map((x) => [x.category, x.details || ""])) })}>Edit</button>
                                <button className="btn btn-outline btn-sm" onClick={() => handleRemove(s, o)}>Remove</button>
                              </span>
                            </div>
                            {editing?.assignmentId !== o.assignment_id && <ServiceChips services={o.services} />}
                            {editing?.assignmentId === o.assignment_id && (
                              <div className="sch-edit">
                                <ServicePicker categories={categories} value={editing.value} onChange={(v) => setEditing({ ...editing, value: v })} />
                                <div style={{ marginTop: 8 }}>
                                  <button className="btn btn-primary btn-sm" onClick={saveEdit}>Save services</button>
                                  <button className="btn btn-outline btn-sm" style={{ marginLeft: 6 }} onClick={() => setEditing(null)}>Cancel</button>
                                </div>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
              {schools.length === 0 && <div className="sch-none" style={{ textAlign: "center" }}>No schools found</div>}
            </div>
            <div className="card" style={{ padding: 14, marginTop: 10, marginBottom: 0 }}>
              <div style={{ fontWeight: 700, marginBottom: 4 }}>What will {active?.name ?? "this organization"} serve?</div>
              <small style={{ display: "block", marginBottom: 10, color: "#5f7a6e" }}>
                Several organizations can serve one school (e.g. one makes rotis, another supplies plates). The same item cannot be given twice at one school in the same period.
              </small>
              <ServicePicker categories={categories} value={chosen} onChange={setChosen} />
            </div>
            <div className="panel-actions">
              <span>{selected.length} schools selected</span>
              <div className="btns">
                <button className="btn btn-outline" onClick={() => setSelected([])}><Trash2 size={14} /> Clear Selection</button>
                <button className="btn btn-primary" disabled={selected.length === 0 || !active} onClick={handleAllocate}>
                  <ArrowRight size={14} /> Allocate Selected Schools
                </button>
              </div>
            </div>
          </div>
        </div>
        <Toast message={toast} onDone={() => setToast("")} />
      </div>
    </GovernmentLayout>
  );
}

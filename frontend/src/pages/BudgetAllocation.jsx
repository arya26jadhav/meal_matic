import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Coins, Wallet, Building2, Target, School, Download, Copy, FileText, CheckCircle2, Info, Pencil,
} from "lucide-react";
import GovernmentLayout from "../components/GovernmentLayout";
import { PageHeader, Toast, usePagination, Pager, formatINR, useLocations } from "../components/GovernmentPageParts";
import { getBudgetSchools, setDistrictTotal, saveBudget, submitBudget } from "../services/governmentPortalApi";

const fyLabel = (fy) => `FY ${fy}-${String((fy + 1) % 100).padStart(2, "0")}`;

const organizationShareLabels = (school, total) => {
  const orgs = [...(school.organizations?.length ? school.organizations : (school.organization_id ? [{ organization_id: school.organization_id, organization_name: school.organization_name }] : []))]
    .sort((a, b) => a.organization_id - b.organization_id);
  if (!orgs.length) return [];
  const cents = Math.round((Number(total) || 0) * 100);
  const base = Math.floor(cents / orgs.length);
  const remainder = cents % orgs.length;
  return orgs.map((org, index) => ({
    ...org,
    share: (base + (index < remainder ? 1 : 0)) / 100,
  }));
};

export default function BudgetAllocation() {
  const loc = useLocations();

  const [data, setData] = useState(null);           // response of GET /government/budget/{id}/schools
  const [alloc, setAlloc] = useState({});           // school_id -> amount being edited
  const [selected, setSelected] = useState([]);
  const [tab, setTab] = useState("overview");
  const [view, setView] = useState("schools");   // which section is shown: schools | overview | actions
  const [toast, setToast] = useState("");
  const [busy, setBusy] = useState(false);

  const [stateId, setStateId] = useState("");
  const [districtId, setDistrictId] = useState("");
  const [block, setBlock] = useState("All Blocks");
  const [orgId, setOrgId] = useState("");

  const load = useCallback(async (district) => {
    try {
      const res = await getBudgetSchools({ districtId: district || undefined });
      setData(res);
      setDistrictId(String(res.district.unit_id));
      setAlloc(Object.fromEntries(res.schools.map((s) => [s.school_id, s.allocated])));
      setSelected([]);
      setBlock("All Blocks");
      setOrgId("");
    } catch (e) { setToast(e.message); }
  }, []);

  useEffect(() => { load(""); }, [load]);
  useEffect(() => { if (loc.error) setToast(loc.error); }, [loc.error]);

  // keep the State dropdown in step with the district the backend picked
  useEffect(() => {
    if (!districtId || stateId) return;
    const d = loc.districts.find((x) => String(x.unit_id) === String(districtId));
    if (d) setStateId(String(d.parent_unit_id));
  }, [districtId, loc.districts, stateId]);

  const schools = data?.schools ?? [];
  const rules = data?.rules ?? { min_per_school: 0, max_per_school: Infinity, per_student: 0 };
  const totalBudget = data?.district.total_budget ?? 0;

  const orgOptions = useMemo(() => {
    const m = new Map();
    schools.forEach((s) => {
      const orgs = s.organizations?.length ? s.organizations : (s.organization_id ? [{ organization_id: s.organization_id, organization_name: s.organization_name }] : []);
      orgs.forEach((o) => o.organization_id && m.set(o.organization_id, o.organization_name));
    });
    return [...m.entries()];
  }, [schools]);

  const filtered = useMemo(() => schools.filter((s) => {
    const orgs = s.organizations?.length ? s.organizations : (s.organization_id ? [{ organization_id: s.organization_id }] : []);
    return (block === "All Blocks" || s.block === block) &&
      (!orgId || orgs.some((o) => String(o.organization_id) === String(orgId)));
  }), [schools, block, orgId]);

  const pager = usePagination(filtered, 8);

  const allocated = Object.values(alloc).reduce((a, b) => a + (Number(b) || 0), 0);
  const remaining = totalBudget - allocated;
  const pct = totalBudget > 0 ? Math.round((allocated / totalBudget) * 100) : 0;
  const donutPct = Math.min(Math.max(pct, 0), 100);

  const invalid = (v) => v < rules.min_per_school || v > rules.max_per_school;
  const rows = () => schools.map((s) => ({ schoolId: s.school_id, amount: Number(alloc[s.school_id]) || 0 }));

  const setValue = (id, raw) => setAlloc((p) => ({ ...p, [id]: Number(String(raw).replace(/[^0-9]/g, "")) }));

  const allSelectedOnPage = pager.slice.length > 0 && pager.slice.every((s) => selected.includes(s.school_id));
  const toggleAll = () =>
    setSelected((prev) => allSelectedOnPage
      ? prev.filter((id) => !pager.slice.some((s) => s.school_id === id))
      : [...new Set([...prev, ...pager.slice.map((s) => s.school_id)])]);
  const toggle = (id) => setSelected((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  const useRecommended = () => {
    setAlloc(Object.fromEntries(schools.map((s) => [s.school_id, s.recommended])));
    setToast("Recommended allocation applied");
  };

  const bulkAllocate = () => {
    if (selected.length === 0) { setToast("Select schools for bulk allocation first"); return; }
    setAlloc((p) => {
      const next = { ...p };
      schools.filter((s) => selected.includes(s.school_id)).forEach((s) => { next[s.school_id] = s.recommended; });
      return next;
    });
    setToast(`Recommended budget applied to ${selected.length} schools`);
  };

  const downloadReport = () => {
    const lines = [["School", "UDISE", "Students", "Recommended", "Allocated", "Variance"],
      ...schools.map((s) => [s.school_name, s.udise_code, s.students, s.recommended, alloc[s.school_id], (alloc[s.school_id] ?? 0) - s.recommended])];
    const csv = lines.map((r) => r.map((c) => `"${c ?? ""}"`).join(",")).join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = `budget-allocation-${data?.district.name ?? "district"}.csv`;
    a.click();
  };

  const editTotal = async () => {
    const input = window.prompt("Total district budget (₹):", String(totalBudget || ""));
    if (input === null) return;
    const amount = Number(input.replace(/[^0-9.]/g, ""));
    if (!Number.isFinite(amount) || amount < 0) { setToast("Enter a valid amount"); return; }
    try {
      await setDistrictTotal({ districtId: data.district.unit_id, fiscalYear: data.fiscal_year, totalAmount: amount });
      setData((d) => ({ ...d, district: { ...d.district, total_budget: amount } }));
      setToast("District budget updated");
    } catch (e) { setToast(e.message); }
  };

  const save = async () => {
    setBusy(true);
    try {
      await saveBudget({ districtId: data.district.unit_id, fiscalYear: data.fiscal_year, allocations: rows() });
      setToast("Allocation saved");
    } catch (e) { setToast(e.message); }
    finally { setBusy(false); }
  };

  const submit = async () => {
    const bad = schools.filter((s) => invalid(Number(alloc[s.school_id]) || 0));
    if (bad.length) {
      setToast(`Each school must be between ${formatINR(rules.min_per_school)} and ${formatINR(rules.max_per_school)} (${bad.length} outside range)`);
      return;
    }
    if (totalBudget <= 0) { setToast("Set the district total budget first (pencil icon)"); return; }
    if (remaining < 0) { setToast("Allocated amount exceeds total district budget"); return; }
    setBusy(true);
    try {
      const res = await submitBudget({ districtId: data.district.unit_id, fiscalYear: data.fiscal_year, allocations: rows() });
      setToast(res.message);
      await load(String(data.district.unit_id));
    } catch (e) { setToast(e.message); }
    finally { setBusy(false); }
  };

  const variance = (s) => (alloc[s.school_id] ?? 0) - s.recommended;
  const submittedCount = schools.filter((s) => s.status === "submitted").length;

  return (
    <GovernmentLayout active="budget-allocation" profileComplete>
      <div className="gp">
        <div className="budget-top">
          <PageHeader icon={Coins} title="Set Budget for Schools"
            subtitle="Allocate and manage budget for schools within your district. You can set individual school budgets or use the recommended allocation based on student count and meal plans." />
          <div className="kpis">
            <div className="kpi">
              <div className="ic"><Wallet size={18} /></div>
              <div>
                <small>Total District Budget <button title="Edit total" onClick={editTotal} style={{ border: 0, background: "none", color: "#136b4c", padding: 0 }}><Pencil size={11} /></button></small>
                <b>{formatINR(totalBudget)}</b><span>For {schools.length} schools · {data ? fyLabel(data.fiscal_year) : ""}</span>
              </div>
            </div>
            <div className="kpi"><div className="ic"><Building2 size={18} /></div><div><small>Allocated Amount</small><b>{formatINR(allocated)}</b><span>({pct}%)</span></div></div>
            <div className="kpi"><div className="ic"><Target size={18} /></div><div><small>Remaining Amount</small><b style={remaining < 0 ? { color: "#d33b3b" } : {}}>{formatINR(remaining)}</b><span>({totalBudget > 0 ? 100 - pct : 0}%)</span></div></div>
          </div>
        </div>

        <div className="card filters">
          <label className="field">State
            <select className="select" value={stateId} onChange={(e) => { setStateId(e.target.value); }}>
              {loc.states.map((s) => <option key={s.unit_id} value={s.unit_id}>{s.unit_name}</option>)}
            </select>
          </label>
          <label className="field">District
            <select className="select" value={districtId} onChange={(e) => load(e.target.value)}>
              {loc.districtsOf(stateId).map((d) => <option key={d.unit_id} value={d.unit_id}>{d.unit_name}</option>)}
            </select>
          </label>
          <label className="field">Block
            <select className="select" value={block} onChange={(e) => setBlock(e.target.value)}>
              <option>All Blocks</option>
              {loc.blocksOf(districtId).map((b) => <option key={b.unit_id}>{b.unit_name}</option>)}
            </select>
          </label>
          <label className="field">Organization
            <select className="select" value={orgId} onChange={(e) => setOrgId(e.target.value)}>
              <option value="">All Organizations</option>
              {orgOptions.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
          </label>
          <button className="btn btn-primary" onClick={() => load(districtId)}>View Schools</button>
        </div>

        <div className="tabs">
          <button className={view === "schools" ? "active" : ""} onClick={() => setView("schools")}>Schools</button>
          <button className={view === "overview" ? "active" : ""} onClick={() => setView("overview")}>Budget Overview</button>
          <button className={view === "actions" ? "active" : ""} onClick={() => setView("actions")}>Quick Actions</button>
        </div>

        <div className="budget-grid" style={{ gridTemplateColumns: "minmax(0, 1fr)" }}>
          {view === "schools" && (
          <div className="card">
            <div className="card-title" style={{ justifyContent: "space-between" }}>
              <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                <div className="ic"><School size={16} /></div>
                <h3>Schools in {data?.district.name ?? "—"} District ({schools.length})</h3>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button className="btn btn-outline btn-sm" onClick={bulkAllocate}><Copy size={13} /> Bulk Allocate</button>
                <button className="btn btn-outline btn-sm" onClick={downloadReport}><Download size={13} /> Download Report</button>
              </div>
            </div>
            <table className="table">
              <thead>
                <tr>
                  <th><input type="checkbox" className="checkbox" checked={allSelectedOnPage} onChange={toggleAll} /></th>
                  <th>School Name</th><th>UDISE Code</th><th>Students</th>
                  <th>Recommended Budget (₹)</th><th>Allocated Budget (₹)</th><th>Variance (₹)</th>
                </tr>
              </thead>
              <tbody>
                {pager.slice.map((s) => {
                  const v = variance(s);
                  return (
                    <tr key={s.school_id}>
                      <td><input type="checkbox" className="checkbox" checked={selected.includes(s.school_id)} onChange={() => toggle(s.school_id)} /></td>
                      <td><div className="cell-main"><div><b>{s.school_name}</b><small>{s.block ?? "—"}{s.status === "submitted" ? " · submitted" : ""}</small>
                        <small style={{ display: "block", maxWidth: 250, whiteSpace: "normal" }}>
                          {organizationShareLabels(s, alloc[s.school_id] ?? 0).length
                            ? organizationShareLabels(s, alloc[s.school_id] ?? 0).map((o) => `${o.organization_name}: ₹${o.share.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`).join(" · ")
                            : "No active organization"}
                        </small>
                      </div></div></td>
                      <td>{s.udise_code ?? "—"}</td>
                      <td>{s.students}</td>
                      <td>₹ {s.recommended.toLocaleString("en-IN")}</td>
                      <td>
                        <input className={`budget-input ${invalid(alloc[s.school_id] ?? 0) ? "invalid" : ""}`}
                          value={(alloc[s.school_id] ?? 0).toLocaleString("en-IN")} onChange={(e) => setValue(s.school_id, e.target.value)} />
                      </td>
                      <td className={v < 0 ? "neg" : v > 0 ? "pos" : ""}>
                        {v === 0 ? "₹ 0" : `${v > 0 ? "+" : "-"} ₹ ${Math.abs(v).toLocaleString("en-IN")}`}
                      </td>
                    </tr>
                  );
                })}
                {data && filtered.length === 0 && <tr><td colSpan={7} style={{ textAlign: "center", color: "#5f7a6e" }}>No schools found</td></tr>}
              </tbody>
            </table>
            <Pager {...pager} total={filtered.length} shown={8} label="schools" />
          </div>
          )}

          <div className="side-stack">
            {view === "overview" && (
            <div className="card">
              <div className="mini-tabs">
                <button className={tab === "overview" ? "active" : ""} onClick={() => setTab("overview")}>Budget Overview</button>
                <button className={tab === "guidelines" ? "active" : ""} onClick={() => setTab("guidelines")}>Allocation Guidelines</button>
              </div>
              {tab === "overview" ? (
                <>
                  <b style={{ fontSize: 13 }}>District Budget Breakdown</b>
                  <div className="donut-wrap" style={{ marginTop: 12 }}>
                    <div className="donut" style={{ background: `conic-gradient(#136b4c 0 ${donutPct}%, #b8ecd5 ${donutPct}% 100%)` }}>
                      <div className="donut-inner">{pct}%</div>
                    </div>
                    <div className="legend">
                      <div><i style={{ background: "#136b4c" }} />Allocated <b>({pct}%)</b><small>{formatINR(allocated)}</small></div>
                      <div><i style={{ background: "#b8ecd5" }} />Remaining <b>({totalBudget > 0 ? 100 - pct : 0}%)</b><small>{formatINR(remaining)}</small></div>
                      <div style={{ marginTop: 4 }}>Total Budget <b>{formatINR(totalBudget)}</b></div>
                    </div>
                  </div>
                </>
              ) : (
                <p style={{ fontSize: 12, color: "#5f7a6e", lineHeight: 1.6, margin: 0 }}>
                  Recommended budget = {formatINR(rules.per_student)} per enrolled student (latest academic year).
                  Adjust individual amounts where local conditions justify a variance. {submittedCount} of {schools.length} schools already submitted.
                </p>
              )}
              <div className="rules">
                <h4><Info size={13} style={{ verticalAlign: -2 }} /> Allocation Rules</h4>
                <ul>
                  <li>Minimum budget per school: {formatINR(rules.min_per_school)}</li>
                  <li>Maximum budget per school: {formatINR(rules.max_per_school)}</li>
                  <li>Allocation based on student count, meal plan and school type.</li>
                  <li>When multiple organizations serve one school, the submitted school total is split equally among all active organizations; any leftover paise are assigned in a stable order.</li>
                  <li>Each organization's portal shows only its own share, while the school total remains unchanged.</li>
                  <li>You can adjust the recommended amount based on local requirements.</li>
                </ul>
              </div>
            </div>
            )}

            {view === "actions" && (
            <div className="card">
              <div className="card-title"><div className="ic"><CheckCircle2 size={16} /></div><h3>Quick Actions</h3></div>
              <button className="quick-action" onClick={useRecommended}><FileText size={18} color="#136b4c" /><div><b>Use Recommended Allocation</b><small>Auto-fill based on student count</small></div></button>
              <button className="quick-action" onClick={save} disabled={busy}><FileText size={18} color="#136b4c" /><div><b>Save Allocation</b><small>Keep changes and continue later</small></div></button>
              <button className="btn btn-primary btn-wide" onClick={submit} disabled={busy || !data}><CheckCircle2 size={16} /> Confirm & Submit Allocation</button>
            </div>
            )}
          </div>
        </div>
        <Toast message={toast} onDone={() => setToast("")} />
      </div>
    </GovernmentLayout>
  );
}

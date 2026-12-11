import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  FileText, UploadCloud, Utensils, Layers, Search, Download, Trash2, ExternalLink,
} from "lucide-react";
import GovernmentLayout from "../components/GovernmentLayout";
import { PageHeader, Toast, usePagination, Pager, useLocations } from "../components/GovernmentPageParts";
import {
  getDocuments, uploadDocument, deleteDocument, documentDownloadUrl,
  previewNormFile, applyNormFile,
} from "../services/governmentPortalApi";

const INDIA_STATES_AND_UTS = [
  "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
  "Andaman and Nicobar Islands", "Chandigarh", "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry",
];

const TABS = [
  { key: "Nutrition Guideline", label: "Nutrition Guidelines", icon: Utensils },
  { key: "Other", label: "Other Important Documents", icon: FileText },
];
const NORM_TYPE = "Nutrition Guideline";
const badgeClass = { "Nutrition Guideline": "badge-guideline", Other: "badge-other" };
const fmtDate = (d) => (d ? new Date(d).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) : "—");

const QUICK_LINKS = [
  { label: "Ministry of Education – Nutrition Program", url: "https://pmposhan.education.gov.in" },
  { label: "FSSAI Food Safety Guidelines", url: "https://fssai.gov.in" },
  { label: "National Food Security Act (NFSA)", url: "https://dfpd.gov.in" },
  { label: "RTE Act – Key Provisions", url: "https://education.gov.in" },
];

const STAGE_COLUMNS = [
  ["School stage", (r) => r.school_stage],
  ["Calories (kcal)", (r) => r.calories_kcal],
  ["Protein (g)", (r) => r.protein_g],
  ["Grains (g)", (r) => r.food_grains_g],
  ["Pulses (g)", (r) => r.pulses_g],
  ["Vegetables (g)", (r) => r.vegetables_g],
  ["Oil (g)", (r) => r.oil_fat_g],
  ["Iron (mg)", (r) => r.iron_mg ?? "—"],
  ["Calcium (mg)", (r) => r.calcium_mg ?? "—"],
];
const MICRO_COLUMNS = [
  ["Age", (r) => r.age_bracket],
  ["Gender", (r) => r.gender],
  ["Iron RDA (mg)", (r) => r.iron_rda_mg],
  ["Calcium RDA (mg)", (r) => r.calcium_rda_mg],
  ["Iron per meal (mg)", (r) => r.iron_meal_mg],
  ["Calcium per meal (mg)", (r) => r.calcium_meal_mg],
  ["Meal share", (r) => r.meal_share],
];

function NormPreview({ norm, applying, onApply, onCancel }) {
  const { kind, rows = [], errors = [], file } = norm;
  const columns = kind === "stage" ? STAGE_COLUMNS : kind === "micro" ? MICRO_COLUMNS : null;
  const canApply = !!columns && errors.length === 0 && rows.length > 0 && !applying;
  const heading = kind === "stage"
    ? "Stage norms: calories and protein per school stage"
    : kind === "micro"
      ? "Micronutrient norms: iron and calcium per age group"
      : "This file could not be read as norms";

  return (
    <div className="card" style={{ marginTop: 14 }}>
      <div className="card-title">
        <div className="ic"><Utensils size={16} /></div>
        <div>
          <h3>Check norm file: {file.name}</h3>
          <small>{heading}. Norm tables apply across India, so the state field is ignored.</small>
        </div>
      </div>

      {errors.length > 0 && (
        <div style={{ color: "#a33", marginBottom: 10 }}>
          <b>Fix these rows in the CSV and upload it again. Nothing has been saved.</b>
          {errors.map((e) => <div key={e}>{e}</div>)}
        </div>
      )}

      {columns && rows.length > 0 && (
        <div style={{ overflowX: "auto" }}>
          <table className="table">
            <thead><tr>{columns.map(([label]) => <th key={label}>{label}</th>)}</tr></thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>{columns.map(([label, get]) => <td key={label}>{get(r)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div style={{ display: "flex", gap: 8, justifyContent: "flex-end", marginTop: 12 }}>
        <button className="btn btn-outline" onClick={onCancel} disabled={applying}>Cancel</button>
        <button className="btn btn-primary" onClick={onApply} disabled={!canApply}>
          {applying ? "Saving..." : "Approve and apply"}
        </button>
      </div>
    </div>
  );
}

export default function DocumentsGuidelines() {
  const loc = useLocations();
  const [docs, setDocs] = useState([]);
  const [tab, setTab] = useState(TABS[0].key);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("All Types");
  const [stateFilter, setStateFilter] = useState("All States");
  const [toast, setToast] = useState("");
  const [uploading, setUploading] = useState(false);
  const [applying, setApplying] = useState(false);

  const [upType, setUpType] = useState("Nutrition Guideline");
  const [upState, setUpState] = useState("");
  const [upFile, setUpFile] = useState(null);
  const [norm, setNorm] = useState(null); // { file, kind, rows, errors } while a norm CSV is being checked
  const fileRef = useRef(null);

  const isNormFile = upType === NORM_TYPE && !!upFile && upFile.name.toLowerCase().endsWith(".csv");

  const load = useCallback(async () => {
    try {
      setDocs(await getDocuments());
    } catch (e) { setToast(e.message); }
  }, []);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { if (loc.error) setToast(loc.error); }, [loc.error]);

  // every state name we know about: the built-in list + the admin's own units
  const stateNames = useMemo(() => {
    const names = new Set([...INDIA_STATES_AND_UTS, ...loc.states.map((s) => s.unit_name)].filter(Boolean));
    return [...names].sort();
  }, [loc.states]);

  const filtered = useMemo(() => docs.filter((d) =>
    d.type === tab &&
    (d.title.toLowerCase().includes(search.toLowerCase()) || d.desc.toLowerCase().includes(search.toLowerCase())) &&
    (typeFilter === "All Types" || d.type === typeFilter) &&
    (stateFilter === "All States" || d.state === stateFilter)
  ), [docs, tab, search, typeFilter, stateFilter]);

  const pager = usePagination(filtered, 6);

  const clearUpload = () => {
    setNorm(null);
    setUpFile(null);
    if (fileRef.current) fileRef.current.value = "";
  };

  const handleUpload = async () => {
    if (!upFile) { setToast("Please choose a file first"); return; }
    if (upFile.size > 10 * 1024 * 1024) { setToast("File exceeds 10 MB limit"); return; }

    // Norm CSV: check it first, save only after approval
    if (isNormFile) {
      const form = new FormData();
      form.append("file", upFile);
      setUploading(true);
      try {
        const result = await previewNormFile(form);
        setNorm({ file: upFile, ...result });
      } catch (e) { setToast(e.message); }
      finally { setUploading(false); }
      return;
    }

    const form = new FormData();
    form.append("file", upFile);
    form.append("doc_type", upType);
    form.append("state", upState);
    setUploading(true);
    try {
      await uploadDocument(form);
      clearUpload();
      setToast("Document uploaded");
      await load();
    } catch (e) { setToast(e.message); }
    finally { setUploading(false); }
  };

  const handleApplyNorm = async () => {
    if (!norm) return;
    const form = new FormData();
    form.append("file", norm.file);
    setApplying(true);
    try {
      const saved = await applyNormFile(form);
      const what = saved.kind === "stage" ? "stage" : "micronutrient";
      setToast(`Saved ${saved.applied_rows} ${what} norm rows. The next plan will use them.`);
      clearUpload();
      await load();
    } catch (e) { setToast(e.message); }
    finally { setApplying(false); }
  };

  const handleDelete = async (doc) => {
    if (!window.confirm(`Delete "${doc.title}"?`)) return;
    try {
      await deleteDocument(doc.id);
      setToast("Document deleted");
      await load();
    } catch (e) { setToast(e.message); }
  };

  return (
    <GovernmentLayout active="documents" profileComplete>
      <div className="gp">
        <PageHeader icon={FileText} title="Documents & Guidelines"
          subtitle="Access and manage nutrition guidelines and related documents for the school meal program." />

        <div className="tabs">
          {TABS.map(({ key, label, icon: Icon }) => (
            <button key={key} className={tab === key ? "active" : ""} onClick={() => { setTab(key); setTypeFilter("All Types"); }}>
              <Icon size={15} /> {label}
            </button>
          ))}
        </div>

        <div className="two-col" style={{ gridTemplateColumns: "2.1fr 1fr", alignItems: "start" }}>
          <div className="side-stack">
            <div className="card">
              <div className="card-title">
                <div className="ic"><UploadCloud size={16} /></div>
                <div><h3>Upload Document</h3><small>Upload new nutrition guidelines or other relevant documents.</small></div>
              </div>
              <div className="upload-row">
                <label className="field">Document Type
                  <select className="select" value={upType} onChange={(e) => { setUpType(e.target.value); setNorm(null); }}>
                    <option>Nutrition Guideline</option><option>Other</option>
                  </select>
                </label>
                <label className="field">State (if applicable)
                  <select className="select" value={upState} onChange={(e) => setUpState(e.target.value)} disabled={isNormFile}>
                    <option value="">Select State</option>{stateNames.map((s) => <option key={s}>{s}</option>)}
                  </select>
                </label>
                <div className="field">File
                  <div className="file-box" onClick={() => fileRef.current?.click()}>
                    <FileText size={14} /> {upFile ? upFile.name : "Choose file"}
                  </div>
                  <input ref={fileRef} type="file" accept=".pdf,.doc,.docx,.csv" hidden
                    onChange={(e) => { setUpFile(e.target.files[0] ?? null); setNorm(null); }} />
                  <div className="file-hint">PDF, DOC, DOCX, or CSV for norm tables (Max 10 MB)</div>
                </div>
                <button className="btn btn-primary" onClick={handleUpload} disabled={uploading}>
                  <UploadCloud size={15} />
                  {uploading ? (isNormFile ? "Checking..." : "Uploading...") : (isNormFile ? "Check Norm File" : "Upload Document")}
                </button>
              </div>

              {norm && (
                <NormPreview norm={norm} applying={applying} onApply={handleApplyNorm} onCancel={clearUpload} />
              )}
            </div>

            <div className="card">
              <div className="card-title">
                <div className="ic"><Layers size={16} /></div>
                <div><h3>Document Library</h3><small>View and download existing documents and guidelines.</small></div>
              </div>
              <div className="filters" style={{ marginBottom: 8 }}>
                <div className="search">
                  <Search size={15} />
                  <input className="input" placeholder="Search documents..." value={search} onChange={(e) => setSearch(e.target.value)} />
                </div>
                <label className="field" style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>Filter by:
                  <select className="select" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
                    <option>All Types</option>{TABS.map((t) => <option key={t.key}>{t.key}</option>)}
                  </select>
                </label>
                <select className="select" value={stateFilter} onChange={(e) => setStateFilter(e.target.value)}>
                  <option>All States</option><option>All India</option>{stateNames.map((s) => <option key={s}>{s}</option>)}
                </select>
              </div>
              <table className="table">
                <thead><tr><th>Title</th><th>Type</th><th>State</th><th>Uploaded On</th><th>File Size</th><th>Action</th></tr></thead>
                <tbody>
                  {pager.slice.map((d) => (
                    <tr key={d.id}>
                      <td>
                        <div className="cell-main">
                          <div className={`doc-icon ${d.ext}`}>{d.ext.toUpperCase()}</div>
                          <div><b>{d.title}</b><small>{d.desc}</small></div>
                        </div>
                      </td>
                      <td><span className={`badge ${badgeClass[d.type]}`}>{d.type}</span></td>
                      <td>{d.state}</td>
                      <td>{fmtDate(d.date)}</td>
                      <td>{d.size}</td>
                      <td>
                        <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                          <a className="btn btn-outline btn-sm" href={documentDownloadUrl(d.id)} target="_blank" rel="noreferrer"><Download size={12} /> Download</a>
                          <button title="Delete" onClick={() => handleDelete(d)} style={{ border: 0, background: "none", color: "#5f7a6e" }}><Trash2 size={14} /></button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {pager.slice.length === 0 && <tr><td colSpan={6} style={{ textAlign: "center", color: "#5f7a6e" }}>No documents found</td></tr>}
                </tbody>
              </table>
              <Pager {...pager} total={filtered.length} shown={6} label="documents" />
            </div>
          </div>

          <div className="side-stack">
            <div className="card">
              <div className="card-title"><div className="ic"><ExternalLink size={16} /></div><h3>Quick Links</h3></div>
              <div className="link-list">
                {QUICK_LINKS.map((l) => (
                  <a key={l.label} href={l.url} target="_blank" rel="noreferrer">
                    <span>› {l.label}</span><ExternalLink size={12} />
                  </a>
                ))}
              </div>
            </div>
          </div>
        </div>
        <Toast message={toast} onDone={() => setToast("")} />
      </div>
    </GovernmentLayout>
  );
}

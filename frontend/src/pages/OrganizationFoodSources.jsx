import { useCallback, useEffect, useState } from "react";
import {
  Store, Plus, Pencil, Trash2, Upload, Eye, Download, FileText, X,
  CircleCheck, CircleAlert, MapPin, Phone, User, Utensils,
} from "lucide-react";
import OrganizationLayout from "../components/organization/OrganizationLayout";
import {
  getFoodSources, createFoodSource, updateFoodSource, deleteFoodSource,
  uploadFoodSourceProof, deleteFoodSourceProof, foodSourceProofUrl,
} from "../services/organizationApi";
import "./OrganizationDocuments.css"; // shared card / form look
import "./OrganizationFoodSources.css";

const MAX_MB = 10;
const ACCEPT = ".pdf,.jpg,.jpeg,.png";

const EMPTY = {
  source_name: "", source_type: "HOME_BUSINESS", owner_name: "", contact_phone: "", address: "",
  items_supplied: "", daily_capacity: "", fssai_number: "", kitchen_id: "",
  contract_reference: "", contract_start: "", contract_end: "", status: "active", notes: "",
};

const fmtDate = (iso) =>
  iso ? new Date(iso).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "—";

function toPayload(f) {
  return {
    ...f,
    daily_capacity: f.daily_capacity === "" ? null : Number(f.daily_capacity),
    kitchen_id: f.kitchen_id === "" ? null : Number(f.kitchen_id),
    contract_start: f.contract_start || null,
    contract_end: f.contract_end || null,
  };
}

function fromSource(s) {
  return {
    source_name: s.name, source_type: s.type, owner_name: s.ownerName, contact_phone: s.phone,
    address: s.address, items_supplied: s.items, daily_capacity: s.dailyCapacity ?? "",
    fssai_number: s.fssaiNumber, kitchen_id: s.kitchenId ?? "", contract_reference: s.contractReference,
    contract_start: s.contractStart || "", contract_end: s.contractEnd || "", status: s.status, notes: s.notes,
  };
}

function SourceForm({ initial, options, onCancel, onSaved, sourceId }) {
  const [f, setF] = useState(initial);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    if (!f.source_name.trim()) return setError("Enter the business / kitchen name.");
    if (!f.owner_name.trim()) return setError("Enter the name of the person who makes the food.");
    if (!f.items_supplied.trim()) return setError("Enter what they make (e.g. rotis, dal).");
    if (!f.address.trim()) return setError("Enter the address where the food is made.");
    try {
      setSaving(true);
      setError("");
      if (sourceId) await updateFoodSource(sourceId, toPayload(f));
      else await createFoodSource(toPayload(f));
      await onSaved();
    } catch (err) {
      setError(err.message || "Could not save the food source.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <form className="odoc-card ofs-form" onSubmit={submit} noValidate>
      <h3>{sourceId ? "Edit food source" : "Add a food source"}</h3>
      {error && <div className="odoc-error">{error}</div>}
      <div className="odoc-form-grid">
        <label className="odoc-field">
          <span>Business / kitchen name *</span>
          <input value={f.source_name} maxLength={200} onChange={set("source_name")} />
        </label>
        <label className="odoc-field">
          <span>Type *</span>
          <select value={f.source_type} onChange={set("source_type")}>
            {options.sourceTypes.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
          </select>
        </label>
        <label className="odoc-field">
          <span>Person who actually makes the food *</span>
          <input value={f.owner_name} maxLength={150} onChange={set("owner_name")} />
        </label>
        <label className="odoc-field">
          <span>Contact phone</span>
          <input value={f.contact_phone} maxLength={20} onChange={set("contact_phone")} />
        </label>
        <label className="odoc-field odoc-full">
          <span>Address where the food is prepared *</span>
          <input value={f.address} onChange={set("address")} />
        </label>
        <label className="odoc-field">
          <span>What they make *</span>
          <input value={f.items_supplied} maxLength={300} placeholder="e.g. Rotis, dal, sabzi" onChange={set("items_supplied")} />
        </label>
        <label className="odoc-field">
          <span>Daily capacity (meals / units)</span>
          <input type="number" min="0" value={f.daily_capacity} onChange={set("daily_capacity")} />
        </label>
        <label className="odoc-field">
          <span>FSSAI number</span>
          <input value={f.fssai_number} maxLength={50} onChange={set("fssai_number")} />
        </label>
        <label className="odoc-field">
          <span>Linked kitchen (if it is one of yours)</span>
          <select value={f.kitchen_id} onChange={set("kitchen_id")}>
            <option value="">— None —</option>
            {options.kitchens.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}
          </select>
        </label>
        <label className="odoc-field">
          <span>Contract / agreement reference</span>
          <input value={f.contract_reference} maxLength={100} onChange={set("contract_reference")} />
        </label>
        <label className="odoc-field">
          <span>Status</span>
          <select value={f.status} onChange={set("status")}>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
          </select>
        </label>
        <label className="odoc-field">
          <span>Contract start</span>
          <input type="date" value={f.contract_start} onChange={set("contract_start")} />
        </label>
        <label className="odoc-field">
          <span>Contract end</span>
          <input type="date" value={f.contract_end} onChange={set("contract_end")} />
        </label>
        <label className="odoc-field odoc-full">
          <span>Notes</span>
          <input value={f.notes} onChange={set("notes")} />
        </label>
      </div>
      <div className="odoc-form-actions">
        <button type="button" className="secondary-button" onClick={onCancel} disabled={saving}><X size={15} /> Cancel</button>
        <button type="submit" className="primary-button" disabled={saving}>{saving ? "Saving..." : "Save"}</button>
      </div>
    </form>
  );
}

function ProofUpload({ sourceId, proofTypes, onCancel, onDone }) {
  const [type, setType] = useState(proofTypes[0]?.key || "CONTRACT");
  const [title, setTitle] = useState("");
  const [file, setFile] = useState(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const hint = proofTypes.find((t) => t.key === type)?.hint;

  const submit = async (e) => {
    e.preventDefault();
    if (!file) return setError("Choose a file to upload.");
    if (file.size > MAX_MB * 1024 * 1024) return setError(`File is too large. Max size is ${MAX_MB} MB.`);
    if (type === "OTHER" && !title.trim()) return setError("Give the file a title.");
    try {
      setSaving(true);
      setError("");
      await uploadFoodSourceProof(sourceId, { proof_type: type, title: title.trim(), file });
      await onDone();
    } catch (err) {
      setError(err.message || "Could not upload the file.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <form className="odoc-form" onSubmit={submit} noValidate>
      {error && <div className="odoc-error">{error}</div>}
      <div className="odoc-form-grid">
        <label className="odoc-field">
          <span>Proof type *</span>
          <select value={type} onChange={(e) => setType(e.target.value)}>
            {proofTypes.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
          </select>
        </label>
        <label className="odoc-field">
          <span>Title {type === "OTHER" ? "*" : "(optional)"}</span>
          <input value={title} maxLength={255} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label className="odoc-field odoc-full">
          <span>File (PDF, JPG or PNG, up to {MAX_MB} MB) *</span>
          <input type="file" accept={ACCEPT} onChange={(e) => { setFile(e.target.files?.[0] || null); setError(""); }} />
          {hint && <small className="odoc-muted">{hint}</small>}
        </label>
      </div>
      <div className="odoc-form-actions">
        <button type="button" className="secondary-button" onClick={onCancel} disabled={saving}><X size={15} /> Cancel</button>
        <button type="submit" className="primary-button" disabled={saving}><Upload size={15} /> {saving ? "Uploading..." : "Upload"}</button>
      </div>
    </form>
  );
}

function SourceCard({ s, proofTypes, onEdit, onDelete, onChanged, onError }) {
  const [uploading, setUploading] = useState(false);

  const removeProof = async (p) => {
    if (!window.confirm(`Delete "${p.title}"? The government portal will no longer show it.`)) return;
    try {
      await deleteFoodSourceProof(s.id, p.id);
      await onChanged();
    } catch (err) {
      onError(err.message || "Could not delete the file.");
    }
  };

  return (
    <section className="odoc-card ofs-card">
      <div className="odoc-card-head">
        <div>
          <h3>
            {s.name}
            <span className="odoc-tag opt">{s.typeLabel}</span>
            <span className={`odoc-tag ${s.status === "active" ? "ofs-active" : "opt"}`}>{s.status === "active" ? "Active" : "Inactive"}</span>
          </h3>
          <p className="ofs-items"><Utensils size={13} /> {s.items}{s.dailyCapacity ? ` · up to ${s.dailyCapacity}/day` : ""}</p>
        </div>
        <div className="odoc-file-actions">
          <button className="secondary-button" onClick={() => onEdit(s)} title="Edit"><Pencil size={15} /></button>
          <button className="secondary-button odoc-danger" onClick={() => onDelete(s)} title="Delete"><Trash2 size={15} /></button>
        </div>
      </div>

      <ul className="ofs-meta">
        <li><User size={14} /> {s.ownerName}</li>
        {s.phone && <li><Phone size={14} /> {s.phone}</li>}
        <li><MapPin size={14} /> {s.address}</li>
        {s.kitchenName && <li><Store size={14} /> Linked kitchen: {s.kitchenName}</li>}
        {s.fssaiNumber && <li>FSSAI: {s.fssaiNumber}</li>}
        {(s.contractReference || s.contractStart || s.contractEnd) && (
          <li>
            Contract{s.contractReference ? ` ${s.contractReference}` : ""}: {fmtDate(s.contractStart)} – {fmtDate(s.contractEnd)}
            {s.contractExpired && <span className="odoc-expired"> (expired)</span>}
          </li>
        )}
      </ul>

      <div className="ofs-proofs-head">
        <strong>Proof files</strong>
        {s.proofs.length === 0
          ? <span className="odoc-status warn"><CircleAlert size={15} /> No proof uploaded</span>
          : s.type !== "OWN_KITCHEN" && !s.hasContractProof
            ? <span className="odoc-status warn"><CircleAlert size={15} /> Contract missing</span>
            : <span className="odoc-status ok"><CircleCheck size={15} /> {s.proofs.length} uploaded</span>}
      </div>

      {s.proofs.map((p) => {
        const url = foodSourceProofUrl(s.id, p.id);
        return (
          <div className="odoc-file" key={p.id}>
            <FileText size={20} className="odoc-file-icon" />
            <div className="odoc-file-info">
              <strong>{p.title}</strong>
              <small>{p.typeLabel} · {p.fileName} · {p.size} · uploaded {fmtDate(p.uploadedAt)}</small>
            </div>
            <div className="odoc-file-actions">
              <a className="secondary-button" href={url} target="_blank" rel="noreferrer" title="View"><Eye size={15} /> View</a>
              <a className="secondary-button" href={url} download={p.fileName} title="Download"><Download size={15} /></a>
              <button className="secondary-button odoc-danger" onClick={() => removeProof(p)} title="Delete"><Trash2 size={15} /></button>
            </div>
          </div>
        );
      })}

      {uploading ? (
        <ProofUpload sourceId={s.id} proofTypes={proofTypes} onCancel={() => setUploading(false)}
          onDone={async () => { setUploading(false); await onChanged(); }} />
      ) : (
        <button className="secondary-button odoc-upload-btn" onClick={() => setUploading(true)}>
          <Upload size={15} /> Upload proof
        </button>
      )}
    </section>
  );
}

export default function OrganizationFoodSources() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState(null); // { id?, values }

  const load = useCallback(async () => {
    try {
      setError("");
      setData(await getFoodSources());
    } catch (err) {
      setError(err.message || "Could not load food sources.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleSaved = async () => { setForm(null); await load(); };

  const handleDelete = async (s) => {
    if (!window.confirm(`Delete "${s.name}" and all its proof files? The government portal will no longer show it.`)) return;
    try {
      await deleteFoodSource(s.id);
      await load();
    } catch (err) {
      setError(err.message || "Could not delete the food source.");
    }
  };

  const sum = data?.summary;
  const options = { sourceTypes: data?.sourceTypes || [], kitchens: data?.kitchens || [] };

  return (
    <OrganizationLayout title="Food Sources" subtitle="Who makes the food">
      <main className="odoc-page">
        <header className="odoc-head">
          <span className="odoc-head-icon"><Store size={26} /></span>
          <div style={{ flex: 1 }}>
            <h2>Food sources</h2>
            <p>
              Record every kitchen, home business or caterer that makes food for you, and upload proof
              (contract, FSSAI licence, photos). A summary is visible to the government under
              Organization Monitoring.
            </p>
          </div>
          {!form && data && (
            <button className="primary-button ofs-add" onClick={() => setForm({ values: EMPTY })}>
              <Plus size={16} /> Add source
            </button>
          )}
        </header>

        {error && <div className="odoc-error">{error}</div>}
        {loading && <p className="odoc-muted">Loading food sources…</p>}

        {sum && sum.total > 0 && (
          <section className="odoc-summary">
            <div className="ofs-stats">
              <div><strong>{sum.active}</strong><small>Active sources</small></div>
              <div><strong>{sum.dailyCapacity}</strong><small>Daily capacity</small></div>
              <div><strong>{sum.fullyDocumented}/{sum.active}</strong><small>Fully documented</small></div>
            </div>
            {sum.withoutProof.length > 0 && <small>No proof uploaded: {sum.withoutProof.join(", ")}</small>}
            {sum.withoutContract.length > 0 && <small>Contract missing: {sum.withoutContract.join(", ")}</small>}
            {sum.contractExpired.length > 0 && <small>Contract expired: {sum.contractExpired.join(", ")}</small>}
          </section>
        )}

        {form && (
          <SourceForm
            key={form.id || "new"}
            sourceId={form.id}
            initial={form.values}
            options={options}
            onCancel={() => setForm(null)}
            onSaved={handleSaved}
          />
        )}

        {data && data.sources.length === 0 && !form && (
          <div className="odoc-card ofs-empty">
            No food sources added yet. Use <b>Add source</b> to record who makes your food.
          </div>
        )}

        {(data?.sources || []).map((s) => (
          <SourceCard
            key={s.id}
            s={s}
            proofTypes={data.proofTypes}
            onEdit={(src) => setForm({ id: src.id, values: fromSource(src) })}
            onDelete={handleDelete}
            onChanged={load}
            onError={setError}
          />
        ))}
      </main>
    </OrganizationLayout>
  );
}

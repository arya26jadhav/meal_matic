import { useCallback, useEffect, useState } from "react";
import { FileCheck, FileText, Upload, Trash2, Eye, Download, CircleCheck, CircleAlert, X } from "lucide-react";
import OrganizationLayout from "../components/organization/OrganizationLayout";
import {
  getOrganizationDocuments,
  uploadOrganizationDocument,
  deleteOrganizationDocument,
  organizationDocumentUrl,
} from "../services/organizationApi";
import "./OrganizationDocuments.css";

const MAX_MB = 10;
const ACCEPT = ".pdf,.jpg,.jpeg,.png";

const fmtDate = (iso) =>
  iso ? new Date(iso).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "—";

function isExpired(iso) {
  return iso && new Date(iso) < new Date(new Date().toDateString());
}

function UploadForm({ requirement, onCancel, onDone }) {
  const isOther = requirement.doc_type === "OTHER";
  const [file, setFile] = useState(null);
  const [title, setTitle] = useState("");
  const [number, setNumber] = useState("");
  const [expiry, setExpiry] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    if (!file) return setError("Choose a file to upload.");
    if (file.size > MAX_MB * 1024 * 1024) return setError(`File is too large. Max size is ${MAX_MB} MB.`);
    if (isOther && !title.trim()) return setError("Give the document a title.");
    try {
      setSaving(true);
      setError("");
      await uploadOrganizationDocument({
        doc_type: requirement.doc_type,
        title: title.trim(),
        document_number: number.trim(),
        expiry_date: expiry,
        file,
      });
      await onDone();
    } catch (err) {
      setError(err.message || "Could not upload the document.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <form className="odoc-form" onSubmit={submit} noValidate>
      {error && <div className="odoc-error">{error}</div>}
      <div className="odoc-form-grid">
        {isOther && (
          <label className="odoc-field odoc-full">
            <span>Title *</span>
            <input value={title} maxLength={255} onChange={(e) => setTitle(e.target.value)} />
          </label>
        )}
        <label className="odoc-field">
          <span>Document / licence number</span>
          <input value={number} maxLength={100} onChange={(e) => setNumber(e.target.value)} />
        </label>
        <label className="odoc-field">
          <span>Expiry date</span>
          <input type="date" value={expiry} onChange={(e) => setExpiry(e.target.value)} />
        </label>
        <label className="odoc-field odoc-full">
          <span>File (PDF, JPG or PNG, up to {MAX_MB} MB) *</span>
          <input type="file" accept={ACCEPT} onChange={(e) => { setFile(e.target.files?.[0] || null); setError(""); }} />
        </label>
      </div>
      <div className="odoc-form-actions">
        <button type="button" className="secondary-button" onClick={onCancel} disabled={saving}><X size={15} /> Cancel</button>
        <button type="submit" className="primary-button" disabled={saving}><Upload size={15} /> {saving ? "Uploading..." : "Upload"}</button>
      </div>
    </form>
  );
}

function DocRow({ doc, onDelete }) {
  const url = organizationDocumentUrl(doc.id);
  return (
    <div className="odoc-file">
      <FileText size={20} className="odoc-file-icon" />
      <div className="odoc-file-info">
        <strong>{doc.title}</strong>
        <small>
          {doc.fileName} · {doc.size} · uploaded {fmtDate(doc.uploadedAt)}
          {doc.documentNumber && <> · No. {doc.documentNumber}</>}
          {doc.expiryDate && (
            <> · <span className={isExpired(doc.expiryDate) ? "odoc-expired" : ""}>
              {isExpired(doc.expiryDate) ? "expired" : "valid till"} {fmtDate(doc.expiryDate)}
            </span></>
          )}
        </small>
      </div>
      <div className="odoc-file-actions">
        <a className="secondary-button" href={url} target="_blank" rel="noreferrer" title="View"><Eye size={15} /> View</a>
        <a className="secondary-button" href={url} download={doc.fileName} title="Download"><Download size={15} /></a>
        <button className="secondary-button odoc-danger" onClick={() => onDelete(doc)} title="Delete"><Trash2 size={15} /></button>
      </div>
    </div>
  );
}

export default function OrganizationDocuments() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [openForm, setOpenForm] = useState(null); // doc_type with its upload form open

  const load = useCallback(async () => {
    try {
      setError("");
      setData(await getOrganizationDocuments());
    } catch (err) {
      setError(err.message || "Could not load documents.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleDone = async () => {
    setOpenForm(null);
    await load();
  };

  const handleDelete = async (doc) => {
    if (!window.confirm(`Delete "${doc.title}"? The government portal will no longer show it.`)) return;
    try {
      await deleteOrganizationDocument(doc.id);
      await load();
    } catch (err) {
      setError(err.message || "Could not delete the document.");
    }
  };

  const summary = data?.summary;
  const docsFor = (type) => (data?.documents || []).filter((d) => d.docType === type);

  return (
    <OrganizationLayout title="Documents" subtitle="Proof documents & licences">
      <main className="odoc-page">
        <header className="odoc-head">
          <span className="odoc-head-icon"><FileCheck size={26} /></span>
          <div>
            <h2>Proof documents</h2>
            <p>
              Upload the licences and registrations required for a{" "}
              <b>{data?.organization_type || "your"}</b> organization. The government can see
              what you upload here under Organization Monitoring.
            </p>
          </div>
        </header>

        {error && <div className="odoc-error">{error}</div>}
        {loading && <p className="odoc-muted">Loading documents…</p>}

        {summary && (
          <section className="odoc-summary">
            <div>
              <strong>{summary.uploaded} of {summary.required}</strong> required documents uploaded
              {summary.missing.length > 0 && <small>Missing: {summary.missing.join(", ")}</small>}
            </div>
            <div className="odoc-bar" aria-hidden="true"><i style={{ width: `${summary.percent}%` }} /></div>
          </section>
        )}

        {(data?.requirements || []).map((req) => {
          const docs = docsFor(req.doc_type);
          const isOther = req.doc_type === "OTHER";
          const done = docs.length > 0;
          return (
            <section key={req.doc_type} className="odoc-card">
              <div className="odoc-card-head">
                <div>
                  <h3>
                    {req.label}
                    <span className={`odoc-tag ${req.required ? "req" : "opt"}`}>{req.required ? "Required" : "Optional"}</span>
                  </h3>
                  <p>{req.hint}</p>
                </div>
                {!isOther && (
                  done
                    ? <span className="odoc-status ok"><CircleCheck size={15} /> Uploaded</span>
                    : req.required && <span className="odoc-status warn"><CircleAlert size={15} /> Pending</span>
                )}
              </div>

              {docs.map((d) => <DocRow key={d.id} doc={d} onDelete={handleDelete} />)}

              {openForm === req.doc_type ? (
                <UploadForm requirement={req} onCancel={() => setOpenForm(null)} onDone={handleDone} />
              ) : (
                <button className="secondary-button odoc-upload-btn" onClick={() => setOpenForm(req.doc_type)}>
                  <Upload size={15} /> {done && !isOther ? "Replace file" : isOther && done ? "Add another" : "Upload"}
                </button>
              )}
            </section>
          );
        })}
      </main>
    </OrganizationLayout>
  );
}

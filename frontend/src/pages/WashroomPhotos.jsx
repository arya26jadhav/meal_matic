import { useCallback, useEffect, useMemo, useState } from "react";
import { Camera, Upload, Trash2, MapPin, Clock, FileDown, TriangleAlert, CircleCheck, Info } from "lucide-react";
import AppSidebar from "../components/AppSidebar";
import SchoolTopbar from "../components/SchoolTopbar";
import {
  getUserId,
  getWashroomPhotos,
  uploadWashroomPhoto,
  deleteWashroomPhoto,
  washroomImageUrl,
  washroomReportUrl,
} from "../services/apiService";
import { downloadFile } from "../utils/download";
import "./WashroomPhotos.css";

const MAX_MB = 10;
const fmt = (iso) =>
  iso ? new Date(iso).toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "not recorded";

export default function WashroomPhotos() {
  const userId = getUserId();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [area, setArea] = useState("");
  const [file, setFile] = useState(null);
  const [note, setNote] = useState("");
  const [uploading, setUploading] = useState(false);
  const [reporting, setReporting] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await getWashroomPhotos(userId));
      setError("");
    } catch (err) {
      setError(err.message || "Could not load washroom photos.");
    } finally {
      setLoading(false);
    }
  }, [userId]);

  useEffect(() => { load(); }, [load]);

  const preview = useMemo(() => (file ? URL.createObjectURL(file) : ""), [file]);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  const submit = async (e) => {
    e.preventDefault();
    setNotice("");
    if (!area) return setError("Choose which washroom area the photo shows.");
    if (!file) return setError("Choose a photo to upload.");
    if (file.size > MAX_MB * 1024 * 1024) return setError(`Photo is too large. Max size is ${MAX_MB} MB.`);
    try {
      setUploading(true);
      setError("");
      await uploadWashroomPhoto(userId, { file, area, note: note.trim() });
      setFile(null);
      setNote("");
      e.target.reset();
      setNotice("Photo uploaded. Its location was read from the photo.");
      await load();
    } catch (err) {
      setError(err.message || "Could not upload the photo.");
    } finally {
      setUploading(false);
    }
  };

  const remove = async (p) => {
    if (!window.confirm("Delete this photo? The government portal will no longer show it.")) return;
    try {
      await deleteWashroomPhoto(userId, p.id);
      await load();
    } catch (err) {
      setError(err.message || "Could not delete the photo.");
    }
  };

  const report = async () => {
    try {
      setReporting(true);
      setError("");
      await downloadFile(washroomReportUrl(userId), "washroom-report.pdf");
    } catch (err) {
      setError(err.message);
    } finally {
      setReporting(false);
    }
  };

  const summary = data?.summary;
  const photosOf = (a) => (data?.photos || []).filter((p) => p.area === a);

  return (
    <div className="wash-page">
      <AppSidebar />
      <main className="main-content school-main">
        <SchoolTopbar />
        <div className="content school-content">
          <section className="wash-head">
            <span className="wash-head-icon"><Camera size={28} /></span>
            <div>
              <h1>Washroom Photos</h1>
              <p>Upload geotagged photos of your school's washrooms and handwashing area. The government can see them, with a report, under School Monitoring.</p>
            </div>
            <button className="wash-btn" onClick={report} disabled={reporting || !summary?.total}>
              <FileDown size={16} /> {reporting ? "Preparing…" : "Download report (PDF)"}
            </button>
          </section>

          {error && <div className="wash-msg bad">{error}</div>}
          {notice && <div className="wash-msg ok">{notice}</div>}
          {loading && <p className="wash-muted">Loading…</p>}

          {summary && (
            <section className="wash-card wash-summary">
              <div>
                <strong>{summary.requiredCovered} of {summary.requiredTotal}</strong> required areas covered · {summary.total} photo{summary.total === 1 ? "" : "s"}
                {summary.missing.length > 0 && <small>Still needed: {summary.missing.join(", ")}</small>}
                {summary.flagged > 0 && <small className="warn">{summary.flagged} photo{summary.flagged === 1 ? "" : "s"} flagged for review (see below)</small>}
              </div>
              <span className={`wash-pill ${summary.complete ? "ok" : "warn"}`}>{summary.complete ? "Complete" : "Incomplete"}</span>
            </section>
          )}

          <section className="wash-card">
            <h3>Add a photo</h3>
            <div className="wash-tip">
              <Info size={16} />
              <span>
                Only <b>JPG photos with a location</b> are accepted. Turn on <b>Location</b> for your camera app, take the
                photo inside the washroom, and upload that original file. Photos forwarded on WhatsApp or screenshots lose their
                location and will be rejected.
              </span>
            </div>
            <form onSubmit={submit} className="wash-form" noValidate>
              <label className="wash-field">
                <span>Area *</span>
                <select value={area} onChange={(e) => { setArea(e.target.value); setError(""); }}>
                  <option value="">Select area</option>
                  {(data?.areas || []).map((a) => (
                    <option key={a.area} value={a.area}>{a.label}{a.required ? " (required)" : ""}</option>
                  ))}
                </select>
              </label>
              <label className="wash-field">
                <span>Note (optional)</span>
                <input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Block B, ground floor" />
              </label>
              <label className="wash-field wash-full">
                <span>Photo (JPG, up to {MAX_MB} MB) *</span>
                <input type="file" accept="image/jpeg,.jpg,.jpeg" onChange={(e) => { setFile(e.target.files?.[0] || null); setError(""); }} />
              </label>
              {preview && <img className="wash-preview" src={preview} alt="Selected photo preview" />}
              <div className="wash-full wash-actions">
                <button type="submit" className="wash-btn" disabled={uploading}>
                  <Upload size={16} /> {uploading ? "Checking & uploading…" : "Upload photo"}
                </button>
              </div>
            </form>
          </section>

          {(data?.areas || []).map((a) => {
            const photos = photosOf(a.area);
            return (
              <section key={a.area} className="wash-card">
                <div className="wash-area-head">
                  <h3>{a.label} <span className={`wash-tag ${a.required ? "req" : "opt"}`}>{a.required ? "Required" : "Optional"}</span></h3>
                  <small>{photos.length} of {data.maxPerArea} photos</small>
                </div>
                {photos.length === 0 ? (
                  <p className="wash-muted">No photos yet.</p>
                ) : (
                  <div className="wash-grid">
                    {photos.map((p) => (
                      <figure key={p.id} className="wash-photo">
                        <a href={washroomImageUrl(userId, p.id)} target="_blank" rel="noreferrer">
                          <img src={washroomImageUrl(userId, p.id)} alt={p.areaLabel} loading="lazy" />
                        </a>
                        <figcaption>
                          <span><MapPin size={13} /> <a href={p.mapUrl} target="_blank" rel="noreferrer">{p.latitude.toFixed(5)}, {p.longitude.toFixed(5)}</a></span>
                          <span><Clock size={13} /> {fmt(p.takenAt)}</span>
                          {p.distanceM != null && <span>{p.distanceM} m from school</span>}
                          {p.note && <em>{p.note}</em>}
                          {p.flags.length > 0
                            ? p.flags.map((f) => <span key={f} className="wash-flag"><TriangleAlert size={13} /> {f}</span>)
                            : <span className="wash-okline"><CircleCheck size={13} /> Location found</span>}
                          <button type="button" className="wash-del" onClick={() => remove(p)}><Trash2 size={14} /> Delete</button>
                        </figcaption>
                      </figure>
                    ))}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      </main>
    </div>
  );
}

import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Landmark, User, Mail, Phone, Network, MapPin, Lock, ArrowRight,
  ShieldAlert, CircleAlert,
} from "lucide-react";
import GovernmentLayout from "../components/GovernmentLayout";
import { getGovernmentProfile, saveGovernmentProfile, getJurisdictions } from "../services/governmentMonitoringApi";
import "./GovernmentProfile.css";

const DEPARTMENTS = [
  "Education",
  "Women & Child Development",
  "Health & Family Welfare",
  "Food & Civil Supplies",
  "Rural Development",
];
const LEVELS = ["State", "District", "Block", "Monitoring Officer"];
const JURISDICTIONS = {
  State: ["Maharashtra", "Karnataka", "Gujarat", "Madhya Pradesh", "Rajasthan"],
  District: ["Pune", "Mumbai", "Nashik", "Satara", "Kolhapur", "Nagpur"],
  Block: ["Haveli", "Mulshi", "Maval", "Shirur", "Baramati"],
  "Monitoring Officer": ["Pune", "Mumbai", "Nashik", "Satara", "Kolhapur", "Nagpur"],
};

const EMPTY = {
  officerName: "", officialEmail: "", contactNumber: "",
  department: "", administrativeLevel: "", jurisdiction: "",
};

function validate(f) {
  const e = {};
  if (!f.officerName.trim()) e.officerName = "Enter the officer's name.";
  if (!/^\S+@\S+\.\S+$/.test(f.officialEmail)) e.officialEmail = "Enter a valid official email.";
  if (!/^(\+91[\s-]?)?[6-9]\d{9}$/.test(f.contactNumber.replace(/\s/g, "")))
    e.contactNumber = "Enter a 10-digit mobile number.";
  if (!f.department) e.department = "Select a department.";
  if (!f.administrativeLevel) e.administrativeLevel = "Select an administrative level.";
  if (!f.jurisdiction) e.jurisdiction = "Select a jurisdiction.";
  return e;
}

export default function GovernmentProfile() {
  const navigate = useNavigate();
  const [form, setForm] = useState(EMPTY);
  const [errors, setErrors] = useState({});
  const [saving, setSaving] = useState(false);
  const [serverError, setServerError] = useState("");
  const [alreadyComplete, setAlreadyComplete] = useState(false);
  const [places, setPlaces] = useState(null); // real names from administrative_unit

  useEffect(() => {
    getJurisdictions().then(setPlaces).catch(() => {});
  }, []);

  const optionsFor = (level) => {
    const type = level === "Monitoring Officer" ? "District" : level;
    const real = places?.[type];
    return real && real.length ? real : JURISDICTIONS[level] || [];
  };

  // Prefill if the profile was saved before
  useEffect(() => {
    getGovernmentProfile()
      .then((p) => {
        setForm({ ...EMPTY, ...p });
        setAlreadyComplete(Boolean(p.completed));
      })
      .catch(() => {});
  }, []);

  const progress = useMemo(() => {
    const filled = Object.keys(EMPTY).filter((k) => String(form[k] || "").trim()).length;
    return Math.round((filled / Object.keys(EMPTY).length) * 100);
  }, [form]);

  const set = (key) => (e) => {
    const value = e.target.value;
    setForm((f) => ({
      ...f,
      [key]: value,
      ...(key === "administrativeLevel" ? { jurisdiction: "" } : {}),
    }));
    setErrors((er) => ({ ...er, [key]: undefined }));
  };

  const submit = async (e) => {
    e.preventDefault();
    const found = validate(form);
    setErrors(found);
    if (Object.keys(found).length) return;
    setSaving(true);
    setServerError("");
    try {
      await saveGovernmentProfile(form);
      navigate("/government/dashboard");
    } catch (err) {
      setServerError(`Could not save your profile: ${err.message}`);
    } finally {
      setSaving(false);
    }
  };

  const field = (key, label, icon, input) => (
    <div className={`gp-field${errors[key] ? " has-error" : ""}`}>
      <label htmlFor={key}>{label} <b>*</b></label>
      <div className="gp-input">
        {icon}
        {input}
      </div>
      {errors[key] && <span className="gp-error">{errors[key]}</span>}
    </div>
  );

  const select = (key, placeholder, options, disabled = false) => (
    <select id={key} value={form[key]} onChange={set(key)} disabled={disabled}>
      <option value="">{placeholder}</option>
      {options.map((o) => <option key={o} value={o}>{o}</option>)}
    </select>
  );

  return (
    <GovernmentLayout
      active="profile"
      profileComplete={alreadyComplete}
      title="Government Administration Portal"
      subtitle="Better oversight · Better nutrition · Better outcomes"
    >
      <section className="gp-banner">
        <span className="gp-banner-icon"><Landmark size={34} /></span>
        <div>
          <h2>{alreadyComplete ? "Update Your Government Profile" : "Complete Your Government Profile"}</h2>
          <p>Set up your administrative details to access the Government Dashboard.</p>
        </div>
        {!alreadyComplete && (
          <span className="gp-pill"><CircleAlert size={16} /> Profile setup required</span>
        )}
      </section>

      <div className="gp-grid">
        <form className="gp-card" onSubmit={submit} noValidate>
          <ol className="gp-steps">
            <li className="is-current">
              <span className="gp-step-dot">1</span>
              <div>
                <strong>Profile Setup</strong>
                <div className="gp-bar"><i style={{ width: `${progress}%` }} /></div>
              </div>
            </li>
          </ol>

          <h3 className="gp-heading"><User size={26} /> Government / Admin Profile</h3>
          <p className="gp-sub">Fill in your official details to get started.</p>

          <div className="gp-form-grid">
            {field("officerName", "Officer Name", <User size={18} />,
              <input id="officerName" value={form.officerName} onChange={set("officerName")} placeholder="Enter officer name" />)}
            {field("officialEmail", "Official Email", <Mail size={18} />,
              <input id="officialEmail" type="email" value={form.officialEmail} onChange={set("officialEmail")} placeholder="officer@government.gov" />)}
            {field("contactNumber", "Contact Number", <Phone size={18} />,
              <input id="contactNumber" value={form.contactNumber} onChange={set("contactNumber")} placeholder="+91 98765 43210" />)}
            {field("department", "Department", <Landmark size={18} />,
              select("department", "Select department", DEPARTMENTS))}
            {field("administrativeLevel", "Administrative Level", <Network size={18} />,
              select("administrativeLevel", "State / District / Block / Monitoring Officer", LEVELS))}
            {field("jurisdiction", "Jurisdiction", <MapPin size={18} />,
              select("jurisdiction", "Select jurisdiction",
                optionsFor(form.administrativeLevel), !form.administrativeLevel))}
          </div>

          {serverError && <p className="gp-server-error" role="alert">{serverError}</p>}

          <button type="submit" className="gp-submit" disabled={saving}>
            <Lock size={18} />
            {saving ? "Saving…" : "Save & Continue to Dashboard"}
            {!saving && <ArrowRight size={18} />}
          </button>
        </form>

        <aside className="gp-why">
          <div className="gp-why-head">
            <span><ShieldAlert size={26} /></span>
            <h3>Why is this required?</h3>
          </div>
          <p>Your profile determines your permissions and access scope within the portal.</p>
          <hr />
          <small>For example:</small>
          <div className="gp-example">
            <User size={22} />
            <div>
              <strong>District Officer → Pune District</strong>
              <p>Can monitor schools and organizations within Pune district.</p>
            </div>
          </div>
        </aside>
      </div>
    </GovernmentLayout>
  );
}
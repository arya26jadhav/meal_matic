import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  ArrowLeft,
  ArrowRight,
  Building2,
  MapPin,
  Users,
  Mail,
  Phone,
  User,
  Hash,
  Navigation,
  LockKeyhole,
  Leaf,
  Bell,
  ChevronDown,
} from "lucide-react";
import AppSidebar from "../components/AppSidebar";
import SchoolTopbar from "../components/SchoolTopbar";
import { useSchoolProfile } from "../components/SchoolGuard";
import { API_URL } from "../services/apiConfig";

import "../styles/schoolprofile.css";

function SchoolProfile() {
  const navigate = useNavigate();
  const { refresh: refreshSchoolStatus } = useSchoolProfile();

  const [formData, setFormData] = useState({
    school_name: "",
    udise_code: "",
    school_type: "",
    location: "",
    school_contact: "",
    school_email: "",
    headmaster_name: "",
    headmaster_contact: "",
    headmaster_email: "",
    unit_id: "",
    latitude: "",
    longitude: "",
    diet_type: "mixed",
  });

  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [savingDraft, setSavingDraft] = useState(false);
  const [draftStatus, setDraftStatus] = useState(null); // "DRAFT" | "ACTIVE" | null
  const [units, setUnits] = useState([]);

  useEffect(() => {
    (async () => {
      let fetchedUnits = [];
      try {
        const res = await fetch(`${API_URL}/school/administrative-units`);
        const data = await res.json();
        if (res.ok) {
          fetchedUnits = data.units || [];
          setUnits(fetchedUnits);
        }
      } catch {
        // dropdown just stays empty; submit will fail validation instead
      }

      const storedUserId =
        localStorage.getItem("user_id") || localStorage.getItem("userId");
      const userId = Number(storedUserId);
      if (!userId) return;

      try {
        const res = await fetch(`${API_URL}/school/profile/${userId}`);
        const data = await res.json();
        if (res.ok && data.school) {
          setDraftStatus(data.school.status);

          const validIds = new Set(fetchedUnits.map((u) => u.unit_id));
          const loadedUnitId = data.school.unit_id;
          const unitIdIsValid =
            loadedUnitId !== null && validIds.has(loadedUnitId);

          setFormData((prev) => ({
            ...prev,
            ...Object.fromEntries(
              Object.entries(data.school).filter(
                ([key, value]) =>
                  key in prev &&
                  key !== "unit_id" &&
                  value !== null &&
                  value !== undefined
              )
            ),
            unit_id: unitIdIsValid ? String(loadedUnitId) : "",
            latitude:
              data.school.latitude !== null
                ? String(data.school.latitude)
                : "",
            longitude:
              data.school.longitude !== null
                ? String(data.school.longitude)
                : "",
          }));
        }
      } catch {
        // no existing draft/profile, or backend unreachable — start blank
      }
    })();
  }, []);

  const handleChange = (e) => {
    const { name, value } = e.target;

    setFormData((prev) => ({
      ...prev,
      [name]: value,
    }));
  };

  const requiredFields = [
    "school_name",
    "udise_code",
    "school_type",
    "location",
    "school_contact",
    "school_email",
    "headmaster_name",
    "unit_id",
  ];

  const completedRequiredFields = requiredFields.filter(
    (field) => String(formData[field]).trim() !== ""
  ).length;

  const progress = Math.round(
    (completedRequiredFields / requiredFields.length) * 100
  );

  const handleSubmit = async (e) => {
    e.preventDefault();

    setMessage("");
    setError("");

    const storedUserId =
      localStorage.getItem("user_id") ||
      localStorage.getItem("userId");

    const userId = Number(storedUserId);

    if (!userId) {
      setError(
        "User ID not found. Please login again before completing your profile."
      );
      return;
    }

    for (const field of requiredFields) {
      if (!String(formData[field]).trim()) {
        setError("Please fill all required fields marked with *.");
        return;
      }
    }

    if (!units.some((u) => String(u.unit_id) === String(formData.unit_id))) {
      setError("Please select a valid unit from the dropdown.");
      return;
    }

    setLoading(true);

    const payload = {
      user_id: userId,
      school_name: formData.school_name.trim(),
      udise_code: formData.udise_code.trim(),
      school_type: formData.school_type,
      location: formData.location.trim(),
      school_contact: formData.school_contact.trim(),
      school_email: formData.school_email.trim(),
      headmaster_name: formData.headmaster_name.trim(),
      headmaster_contact:
        formData.headmaster_contact.trim() || null,
      headmaster_email:
        formData.headmaster_email.trim() || null,
      unit_id: Number(formData.unit_id),
      latitude:
        formData.latitude.trim() !== ""
          ? Number(formData.latitude)
          : null,
      longitude:
        formData.longitude.trim() !== ""
          ? Number(formData.longitude)
          : null,
      diet_type: formData.diet_type || "mixed",
    };

    try {
      const response = await fetch(
        `${API_URL}/school/complete-profile`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify(payload),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Unable to complete school profile."
        );
      }

      setMessage("School profile completed successfully!");

      // Tell the app the profile is now saved (unlocks the dashboard),
      // then open the main dashboard.
      await refreshSchoolStatus();

      setTimeout(() => {
        navigate("/dashboard");
      }, 800);
    } catch (err) {
      setError(
        err.message || "Something went wrong. Please try again."
      );
    } finally {
      setLoading(false);
    }
  };

  const handleSaveDraft = async () => {
    setMessage("");
    setError("");

    const storedUserId =
      localStorage.getItem("user_id") || localStorage.getItem("userId");
    const userId = Number(storedUserId);

    if (!userId) {
      setError("User ID not found. Please login again before saving.");
      return;
    }

    if (!formData.school_name.trim()) {
      setError("Enter at least a school name before saving a draft.");
      return;
    }

    setSavingDraft(true);

    // Only send fields the user actually filled in.
    const payload = { user_id: userId };
    const validUnitIds = new Set(units.map((u) => String(u.unit_id)));
    for (const key of Object.keys(formData)) {
      const value = formData[key];
      if (typeof value === "string" && value.trim() === "") continue;
      if (key === "unit_id") {
        if (validUnitIds.has(String(value))) {
          payload.unit_id = Number(value);
        }
        // invalid/stale unit_id is silently dropped rather than sent
      } else if (key === "latitude" || key === "longitude") {
        payload[key] = value === "" ? undefined : Number(value);
      } else {
        payload[key] = typeof value === "string" ? value.trim() : value;
      }
    }

    try {
      const response = await fetch(`${API_URL}/school/save-draft`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to save draft.");
      }

      setDraftStatus(data.status);
      setMessage("Your profile draft has been saved.");
    } catch (err) {
      setError(err.message || "Something went wrong. Please try again.");
    } finally {
      setSavingDraft(false);
      setTimeout(() => setMessage(""), 2500);
    }
  };

  return (
    <div className="school-profile-page">

      {/* ================= SIDEBAR ================= */}

      <AppSidebar />


      {/* ================= MAIN AREA ================= */}

      <main className="school-profile-main school-main">
        {/* HEADER */}

        <SchoolTopbar />


        {/* ================= CONTENT ================= */}

        <section className="school-profile-content school-content">

          <button
            className="back-button"
            onClick={() => navigate("/dashboard")}
          >
            <ArrowLeft size={19} />
            Back to Dashboard
          </button>


         <div className="school-profile-card">

            {/* CARD HEADER */}

            <div className="profile-header">

              <div className="title-area">

                <div className="title-icon">
                  <Leaf size={27} />
                </div>

                <div>
                  <h1>Complete your school profile</h1>

                  <p>
                    Tell us a little about your school. This helps us
                    personalize nutrition insights, meal planning and reports.
                  </p>
                </div>

              </div>


              <div className="progress-area">

                <div className="progress-labels">
                  <span>Step 1 of 1</span>
                  <span>
                    Profile completion {progress}%
                  </span>
                </div>

                <div className="progress-track">
                  <div
                    className="progress-fill"
                    style={{ width: `${progress}%` }}
                  ></div>
                </div>

              </div>

            </div>


            <form onSubmit={handleSubmit}>

              {/* ================= SCHOOL INFORMATION ================= */}

              <section className="form-section">

                <div className="section-heading">

                  <div className="section-icon">
                    <Building2 size={22} />
                  </div>

                  <h2>School Information</h2>

                  <div className="heading-line"></div>

                </div>


                <div className="form-grid three-columns">

                  <FormField
                    label="School Name"
                    name="school_name"
                    placeholder="Enter school name"
                    icon={<Building2 size={18} />}
                    value={formData.school_name}
                    onChange={handleChange}
                    required
                  />

                  <FormField
                    label="UDISE Code"
                    name="udise_code"
                    placeholder="Enter UDISE code"
                    icon={<Hash size={18} />}
                    value={formData.udise_code}
                    onChange={handleChange}
                    required
                  />

                  <div className="field">

                    <label>
                      School Type <span>*</span>
                    </label>

                    <div className="input-wrapper">

                      <Building2 size={18} />

                      <select
                        name="school_type"
                        value={formData.school_type}
                        onChange={handleChange}
                        required
                      >
                        <option value="">
                          Select school type
                        </option>

                        <option value="Government">
                          Government
                        </option>

                        <option value="Private">
                          Private
                        </option>

                        <option value="Government Aided">
                          Government Aided
                        </option>

                        <option value="Other">
                          Other
                        </option>
                      </select>

                      <ChevronDown
                        size={17}
                        className="select-arrow"
                      />

                    </div>

                  </div>

                </div>


                <div className="form-grid two-columns">

                  <FormField
                    label="School Email"
                    name="school_email"
                    placeholder="school@example.com"
                    type="email"
                    icon={<Mail size={18} />}
                    value={formData.school_email}
                    onChange={handleChange}
                    required
                  />

                  <FormField
                    label="School Contact Number"
                    name="school_contact"
                    placeholder="+91 98765 43210"
                    type="tel"
                    icon={<Phone size={18} />}
                    value={formData.school_contact}
                    onChange={handleChange}
                    required
                  />

                </div>

              </section>


              {/* ================= MEAL PREFERENCE ================= */}

              <section className="form-section">

                <div className="section-heading">

                  <div className="section-icon">
                    <Leaf size={22} />
                  </div>

                  <h2>Meal Preference</h2>

                  <div className="heading-line"></div>

                </div>

                <div className="form-grid two-columns">

                  <div className="field">

                    <label>Diet type</label>

                    <div className="input-wrapper">

                      <Leaf size={18} />

                      <select
                        name="diet_type"
                        value={formData.diet_type}
                        onChange={handleChange}
                      >
                        <option value="mixed">Mixed (veg and non-veg)</option>
                        <option value="vegetarian_only">Vegetarian only</option>
                      </select>

                      <ChevronDown size={17} className="select-arrow" />

                    </div>

                    <small className="helper">
                      Vegetarian only means the meal planner will not include meat, fish or egg items for this school.
                    </small>

                  </div>

                </div>

              </section>


              {/* ================= SCHOOL LOCATION ================= */}

              <section className="form-section">

                <div className="section-heading">

                  <div className="section-icon">
                    <MapPin size={22} />
                  </div>

                  <h2>School Location</h2>

                  <div className="heading-line"></div>

                </div>


                <div className="location-grid">

                  <div className="field address-field">

                    <label>
                      Location / Address <span>*</span>
                    </label>

                    <div className="textarea-wrapper">

                      <MapPin size={18} />

                      <textarea
                        name="location"
                        value={formData.location}
                        onChange={handleChange}
                        placeholder="Enter full address of the school"
                        rows="4"
                        required
                      />

                    </div>

                  </div>


                  <div className="field">

                    <label>
                      Unit ID <span>*</span>
                    </label>

                    <div className="input-wrapper">

                      <Building2 size={18} />

                      <select
                        name="unit_id"
                        value={formData.unit_id}
                        onChange={handleChange}
                        required
                      >
                        <option value="">
                          {units.length === 0
                            ? "Loading units..."
                            : "Select your unit"}
                        </option>

                        {units.map((u) => (
                          <option key={u.unit_id} value={u.unit_id}>
                            {u.unit_name} ({u.unit_type})
                          </option>
                        ))}
                      </select>

                    </div>

                  </div>


                  <FormField
                    label="Latitude"
                    name="latitude"
                    placeholder="e.g. 17.3850"
                    type="number"
                    step="any"
                    icon={<Navigation size={18} />}
                    value={formData.latitude}
                    onChange={handleChange}
                    helper="Optional — used for location-based insights."
                  />


                  <FormField
                    label="Longitude"
                    name="longitude"
                    placeholder="e.g. 78.4867"
                    type="number"
                    step="any"
                    icon={<Navigation size={18} />}
                    value={formData.longitude}
                    onChange={handleChange}
                    helper="Optional — used for location-based insights."
                  />

                </div>

              </section>


              {/* ================= HEADMASTER DETAILS ================= */}

              <section className="form-section">

                <div className="section-heading">

                  <div className="section-icon">
                    <Users size={22} />
                  </div>

                  <h2>
                    Headmaster / Principal Details
                  </h2>

                  <div className="heading-line"></div>

                </div>


                <div className="form-grid three-columns">

                  <FormField
                    label="Headmaster Name"
                    name="headmaster_name"
                    placeholder="Enter headmaster name"
                    icon={<User size={18} />}
                    value={formData.headmaster_name}
                    onChange={handleChange}
                    required
                  />

                  <FormField
                    label="Headmaster Contact"
                    name="headmaster_contact"
                    placeholder="+91 98765 43210"
                    type="tel"
                    icon={<Phone size={18} />}
                    value={formData.headmaster_contact}
                    onChange={handleChange}
                    helper="Optional"
                  />

                  <FormField
                    label="Headmaster Email"
                    name="headmaster_email"
                    placeholder="headmaster@example.com"
                    type="email"
                    icon={<Mail size={18} />}
                    value={formData.headmaster_email}
                    onChange={handleChange}
                    helper="Optional"
                  />

                </div>

              </section>


              {/* ================= MESSAGES ================= */}

              {error && (
                <div className="error-message">
                  {error}
                </div>
              )}

              {message && (
                <div className="success-message">
                  {message}
                </div>
              )}


              {/* ================= FOOTER ================= */}

              <div className="form-footer">

                <div className="security-message">

                  <LockKeyhole size={19} />

                  <span>
                    Your information is securely stored and used only
                    to personalize your MealMatic school dashboard.
                  </span>

                </div>


                <div className="footer-actions">

                  <button
                    type="button"
                    className="draft-button"
                    onClick={handleSaveDraft}
                    disabled={savingDraft || loading}
                  >
                    {savingDraft ? "Saving..." : "Save as Draft"}
                  </button>


                  <button
                    type="submit"
                    className="complete-button"
                    disabled={loading || savingDraft}
                  >
                    {loading
                      ? "Saving..."
                      : "Complete Profile"}

                    {!loading && (
                      <ArrowRight size={19} />
                    )}

                  </button>

                </div>

              </div>

            </form>

          </div>

        </section>

      </main>

    </div>
  );
}


/* ============================================================
   REUSABLE FORM FIELD
============================================================ */

function FormField({
  label,
  name,
  placeholder,
  type = "text",
  icon,
  value,
  onChange,
  required = false,
  helper,
  step,
}) {
  return (
    <div className="field">

      <label>
        {label}

        {required && (
          <span>*</span>
        )}
      </label>

      <div className="input-wrapper">

        {icon}

        <input
          type={type}
          name={name}
          value={value}
          onChange={onChange}
          placeholder={placeholder}
          required={required}
          step={step}
        />

      </div>

      {helper && (
        <small className="helper">
          {helper}
        </small>
      )}

    </div>
  );
}

export default SchoolProfile;
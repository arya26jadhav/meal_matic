import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Building2, RefreshCw, Tag, Circle, Save } from "lucide-react";
import OrganizationLayout from "../components/organization/OrganizationLayout";
import { useOrganizationProfile } from "../components/organization/OrganizationGuard";
import { completeOrganizationProfile } from "../services/organizationApi";
import { getUserId } from "../services/apiService";
import "./OrganizationProfile.css";

const ORGANIZATION_TYPES = [
  "NGO",
  "Trust / Foundation",
  "Cooperative / Self-help group",
  "Private company",
  "Government agency",
  "Other",
];

const EMPTY_FORM = {
  organization_name: "",
  organization_type: "",
  registration_number: "",
  organization_email: "",
  organization_contact: "",
  address: "",
  contact_person_name: "",
  contact_person_email: "",
  contact_person_contact: "",
};

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function validPhone(value) {
  const digits = value.replace(/\D/g, "");
  return value.length <= 20 && digits.length >= 7 && digits.length <= 15;
}

export default function OrganizationProfile() {
  const navigate = useNavigate();
  const { complete, organization: org, refresh } = useOrganizationProfile();

  const [refreshing, setRefreshing] = useState(false);
  const [form, setForm] = useState(() => ({
    ...EMPTY_FORM,
    organization_email: localStorage.getItem("user_email") || "",
  }));
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const loading = refreshing;

  const loadProfile = async () => {
    setRefreshing(true);
    await refresh();
    setRefreshing(false);
  };

  const handleChange = (e) => {
    setForm((prev) => ({ ...prev, [e.target.name]: e.target.value }));
    setError("");
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    const data = Object.fromEntries(
      Object.entries(form).map(([k, v]) => [k, v.trim()])
    );

    if (
      !data.organization_name || !data.organization_type || !data.registration_number ||
      !data.address || !data.organization_contact || !data.organization_email ||
      !data.contact_person_name
    ) {
      setError("Please fill in all the required fields.");
      return;
    }
    if (!EMAIL_RE.test(data.organization_email)) {
      setError("Enter a valid organization email address.");
      return;
    }
    if (!validPhone(data.organization_contact)) {
      setError("Enter a valid organization contact number (7-15 digits).");
      return;
    }
    if (data.contact_person_email && !EMAIL_RE.test(data.contact_person_email)) {
      setError("Enter a valid contact person email address.");
      return;
    }
    if (data.contact_person_contact && !validPhone(data.contact_person_contact)) {
      setError("Enter a valid contact person number (7-15 digits).");
      return;
    }

    try {
      setSaving(true);
      setError("");

      // 1. Save the organization row in the database
      await completeOrganizationProfile({
        user_id: getUserId(),
        ...data,
        contact_person_contact: data.contact_person_contact || null,
        contact_person_email: data.contact_person_email || null,
      });

      // 2. Re-read the profile so the app knows it is now complete,
      //    then open the main (personalized) dashboard
      await refresh();
      navigate("/organization/dashboard", { replace: true });
    } catch (err) {
      // Profile already saved (double submit / another tab) -> just continue
      if ((err.message || "").toLowerCase().includes("already exists")) {
        await refresh();
        navigate("/organization/dashboard", { replace: true });
        return;
      }
      setError(err.message || "Could not save the organization profile.");
    } finally {
      setSaving(false);
    }
  };

  const isComplete = complete;

  return (
    <OrganizationLayout
      title="Organization Profile"
      subtitle="Organization Profile"
    >
      <main className="organization-profile-page">

        {/* =================================================
            CONTENT
        ================================================= */}

        {loading ? (
          <div className="organization-profile-loading">
            <p>Loading organization profile...</p>
          </div>
        ) : isComplete && org ? (
          <div className="organization-profile-content">

            {/* =============================================
                LEFT — ORGANIZATION SUMMARY
            ============================================= */}

            <section className="organization-summary-card">

              <div className="organization-summary-icon">
                <Building2 size={34} />
              </div>

              <h2>
                {org.organization_name || "Organization"}
              </h2>

              <div className="organization-summary-info">

                <div className="organization-summary-item">
                  <div className="summary-small-icon">
                    <Tag size={15} />
                  </div>

                  <div>
                    <span>Organization Type</span>
                    <strong>
                      {org.organization_type || "—"}
                    </strong>
                  </div>
                </div>

                <div className="organization-summary-item">
                  <div className="summary-small-icon status-icon">
                    <Circle size={10} fill="currentColor" />
                  </div>

                  <div>
                    <span>Status</span>
                    <strong>
                      {org.status || "—"}
                    </strong>
                  </div>
                </div>

              </div>

              <div className="organization-summary-divider" />

              <button
                className="organization-refresh-button"
                onClick={loadProfile}
                disabled={loading}
              >
                <RefreshCw
                  size={18}
                  className={loading ? "refresh-spinning" : ""}
                />

                {loading ? "Loading..." : "Refresh"}
              </button>

            </section>


            {/* =============================================
                RIGHT — PROFILE INFORMATION
            ============================================= */}

            <section className="organization-details-card">

              <div className="organization-details-grid">

                {/* Organization Name */}
                <div className="organization-field">
                  <label>Organization name</label>

                  <input
                    readOnly
                    value={org.organization_name || ""}
                  />
                </div>


                {/* Organization Type */}
                <div className="organization-field">
                  <label>Organization type</label>

                  <input
                    readOnly
                    value={org.organization_type || ""}
                  />
                </div>


                {/* Registration Number */}
                <div className="organization-field">
                  <label>Registration number</label>

                  <input
                    readOnly
                    value={org.registration_number || ""}
                  />
                </div>


                {/* Email */}
                <div className="organization-field">
                  <label>Email</label>

                  <input
                    readOnly
                    value={org.organization_email || ""}
                  />
                </div>


                {/* Contact */}
                <div className="organization-field">
                  <label>Contact</label>

                  <input
                    readOnly
                    value={org.organization_contact || ""}
                  />
                </div>


                {/* Address */}
                <div className="organization-field organization-field-full">
                  <label>Address</label>

                  <textarea
                    readOnly
                    rows="3"
                    value={org.address || ""}
                  />
                </div>


                {/* Contact Person Name */}
                <div className="organization-field">
                  <label>Contact Person Name</label>

                  <input
                    readOnly
                    value={org.contact_person_name || ""}
                  />
                </div>


                {/* Contact Person Email */}
                <div className="organization-field">
                  <label>Contact Person Email</label>

                  <input
                    readOnly
                    value={org.contact_person_email || ""}
                  />
                </div>


                {/* Contact Person Contact */}
                <div className="organization-field organization-field-full">
                  <label>Contact Person Contact</label>

                  <input
                    readOnly
                    value={org.contact_person_contact || ""}
                  />
                </div>

              </div>

            </section>

          </div>
        ) : (

          /* ===============================================
             PROFILE NOT COMPLETED -> FORM
          =============================================== */

          <form
            className="organization-profile-content"
            onSubmit={handleSubmit}
            noValidate
          >

            <section className="organization-summary-card">

              <div className="organization-summary-icon">
                <Building2 size={34} />
              </div>

              <h2>Complete your profile</h2>

              <p className="organization-form-intro">
                Add your organization and contact details.
                Once you save, your personalized dashboard
                opens and all portal sections are unlocked.
              </p>

              <div className="organization-summary-divider" />

              <button
                className="organization-refresh-button"
                type="submit"
                disabled={saving}
              >
                <Save size={18} />

                {saving ? "Saving..." : "Save Profile"}
              </button>

            </section>

            <section className="organization-details-card">

              {error && (
                <div className="organization-profile-error organization-form-error">
                  {error}
                </div>
              )}

              <div className="organization-details-grid">

                <div className="organization-field">
                  <label htmlFor="organization_name">
                    Organization name <span className="required-mark">*</span>
                  </label>
                  <input
                    id="organization_name"
                    name="organization_name"
                    value={form.organization_name}
                    onChange={handleChange}
                    maxLength={200}
                    autoComplete="organization"
                  />
                </div>

                <div className="organization-field">
                  <label htmlFor="organization_type">
                    Organization type <span className="required-mark">*</span>
                  </label>
                  <select
                    id="organization_type"
                    name="organization_type"
                    value={form.organization_type}
                    onChange={handleChange}
                  >
                    <option value="">Select type</option>
                    {ORGANIZATION_TYPES.map((t) => (
                      <option key={t} value={t}>{t}</option>
                    ))}
                  </select>
                </div>

                <div className="organization-field">
                  <label htmlFor="registration_number">
                    Registration number <span className="required-mark">*</span>
                  </label>
                  <input
                    id="registration_number"
                    name="registration_number"
                    value={form.registration_number}
                    onChange={handleChange}
                    maxLength={100}
                  />
                </div>

                <div className="organization-field">
                  <label htmlFor="organization_email">
                    Organization email <span className="required-mark">*</span>
                  </label>
                  <input
                    id="organization_email"
                    name="organization_email"
                    type="email"
                    value={form.organization_email}
                    onChange={handleChange}
                    maxLength={150}
                    autoComplete="email"
                  />
                </div>

                <div className="organization-field organization-field-full">
                  <label htmlFor="organization_contact">
                    Organization contact number <span className="required-mark">*</span>
                  </label>
                  <input
                    id="organization_contact"
                    name="organization_contact"
                    type="tel"
                    value={form.organization_contact}
                    onChange={handleChange}
                    maxLength={20}
                    autoComplete="tel"
                  />
                </div>

                <div className="organization-field organization-field-full">
                  <label htmlFor="address">
                    Address <span className="required-mark">*</span>
                  </label>
                  <textarea
                    id="address"
                    name="address"
                    rows="3"
                    value={form.address}
                    onChange={handleChange}
                  />
                </div>

                <div className="organization-field">
                  <label htmlFor="contact_person_name">
                    Contact person name <span className="required-mark">*</span>
                  </label>
                  <input
                    id="contact_person_name"
                    name="contact_person_name"
                    value={form.contact_person_name}
                    onChange={handleChange}
                    maxLength={150}
                  />
                </div>

                <div className="organization-field">
                  <label htmlFor="contact_person_email">
                    Contact person email
                  </label>
                  <input
                    id="contact_person_email"
                    name="contact_person_email"
                    type="email"
                    value={form.contact_person_email}
                    onChange={handleChange}
                    maxLength={150}
                  />
                </div>

                <div className="organization-field organization-field-full">
                  <label htmlFor="contact_person_contact">
                    Contact person number
                  </label>
                  <input
                    id="contact_person_contact"
                    name="contact_person_contact"
                    type="tel"
                    value={form.contact_person_contact}
                    onChange={handleChange}
                    maxLength={20}
                  />
                </div>

              </div>

            </section>

          </form>
        )}

      </main>
    </OrganizationLayout>
  );
}
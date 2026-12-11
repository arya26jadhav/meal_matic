import React, { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { completeProfile } from "../services/authService";

// Where each role lands right after its account profile is saved.
// SCHOOL goes to the school dashboard, which shows the "complete your
// profile" dashboard until the school profile form is saved.
// ORGANIZATION goes to the organization dashboard, which shows the
// "complete your profile" dashboard until the organization form is saved.
const ROLE_LANDING = {
  SCHOOL: "/dashboard",
  ORGANIZATION: "/organization/dashboard",
  GOVERNMENT: "/government/dashboard",
};

export default function CompleteProfile() {
  const navigate = useNavigate();
  const location = useLocation();
  const userId = location.state?.userId;

  const [form, setForm] = useState({
    name: "",
    contact: "",
    // Pre-selected from the "Choose Your Portal" screen
    role: location.state?.role || "",
  });

  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleChange = (e) =>
    setForm((prev) => ({
      ...prev,
      [e.target.name]: e.target.value,
    }));

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (!form.name || !form.contact || !form.role) {
      setError("Please complete all the fields.");
      return;
    }

    try {
      setLoading(true);
      setError("");

      // 1. Save profile to backend
      const result = await completeProfile(
        userId,
        form.name,
        form.contact,
        form.role
      );

      // 2. Go to the dashboard that belongs to the chosen role
      const role = (result.role || form.role).toUpperCase();

      localStorage.removeItem("organization_id");
      navigate(ROLE_LANDING[role] || "/dashboard", {
        replace: true,
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  if (!userId) return null;

  return (
    <div className="profile-page">
      <div className="profile-card">

        <div className="profile-brand">✦ MealMatic</div>

        <h1>Complete Your Profile</h1>

        <p>
          Tell us a little about yourself so we can
          personalise your MealMatic experience.
        </p>

        <form
          onSubmit={handleSubmit}
          className="profile-form"
        >
          <input
            name="name"
            placeholder="Full name"
            value={form.name}
            onChange={handleChange}
            required
          />

          <input
            name="contact"
            placeholder="Contact number"
            value={form.contact}
            onChange={handleChange}
            required
          />

          <select
            name="role"
            value={form.role}
            onChange={handleChange}
            required
          >
            <option value="">
              Select your role
            </option>

            <option value="school">
              School
            </option>

            <option value="organization">
              Organization
            </option>

            <option value="government">
              Government
            </option>
          </select>

          {error && (
            <div className="form-error">
              {error}
            </div>
          )}

          <button
            className="primary-button"
            type="submit"
            disabled={loading}
          >
            {loading
              ? "Saving..."
              : "Complete Profile →"}
          </button>

        </form>
      </div>
    </div>
  );
}

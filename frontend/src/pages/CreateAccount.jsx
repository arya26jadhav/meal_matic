import { useState } from "react";
import { LockKeyhole, Mail } from "lucide-react";
import { useNavigate } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import AuthInput from "../components/AuthInput";
import BrandLogo from "../components/BrandLogo";
import { authenticate } from "../services/authService";

export default function CreateAccount() {
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", password: "", confirmPassword: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleChange = (e) => {
    setForm((prev) => ({ ...prev, [e.target.name]: e.target.value }));
    setError("");
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (form.password.length < 8) {
      setError("Use at least 8 characters.");
      return;
    }

    if (form.password !== form.confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    try {
      setLoading(true);
      const result = await authenticate(form.email, form.password);

      navigate("/verify-otp", {
        state: {
          email: form.email,
          userId: result.user_id,
          flow: "register",
          message: result.message || "OTP sent to your email.",
        },
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout>
      <div className="auth-card">
        <div className="mobile-brand"><BrandLogo /></div>

        <div className="form-heading">
          <div className="desktop-card-logo"><BrandLogo /></div>
          <h2>Create Your Account</h2>
          <p>
            Start your journey towards
            <br />
            better meals and healthier futures.
          </p>
        </div>

        <form onSubmit={handleSubmit}>
          <AuthInput
            name="email"
            type="email"
            placeholder="Enter your email address"
            value={form.email}
            onChange={handleChange}
            icon={<Mail size={18} />}
            autoComplete="email"
          />

          <AuthInput
            name="password"
            type="password"
            placeholder="Create a password"
            value={form.password}
            onChange={handleChange}
            icon={<LockKeyhole size={18} />}
            autoComplete="new-password"
          />

          <div className="password-hint">ⓘ Use at least 8 characters</div>

          <AuthInput
            name="confirmPassword"
            type="password"
            placeholder="Confirm your password"
            value={form.confirmPassword}
            onChange={handleChange}
            icon={<LockKeyhole size={18} />}
            autoComplete="new-password"
          />

          {error && <div className="form-error">{error}</div>}

          <button className="primary-button" type="submit" disabled={loading}>
            {loading ? "Creating Account..." : "Create Account →"}
          </button>
        </form>

        <div className="switch-auth">
          Already have an account?
          <button type="button" onClick={() => navigate("/login")}>Log in</button>
        </div>
      </div>
    </AuthLayout>
  );
}
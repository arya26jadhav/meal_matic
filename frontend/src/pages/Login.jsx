import { useState } from "react";
import { LockKeyhole, Mail } from "lucide-react";
import { useNavigate } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import AuthInput from "../components/AuthInput";
import { authenticate } from "../services/authService";
import "./login-card.css";

export default function Login() {
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleChange = (e) => {
    setForm((prev) => ({ ...prev, [e.target.name]: e.target.value }));
    setError("");
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    try {
      setLoading(true);
      const result = await authenticate(form.email, form.password);

      navigate("/verify-otp", {
        state: {
          email: form.email,
          userId: result.user_id,
          flow: "login",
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
        <div className="form-heading">
          <h2>Welcome Back</h2>
          <p>
            Continue your journey towards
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
            placeholder="Enter your password"
            value={form.password}
            onChange={handleChange}
            icon={<LockKeyhole size={18} />}
            autoComplete="current-password"
          />

          {error && <div className="form-error">{error}</div>}

          <button className="primary-button" type="submit" disabled={loading}>
            {loading ? "Logging in..." : "Log In →"}
          </button>
        </form>

        <div className="auth-divider">
          <span>OR</span>
        </div>

        <div className="switch-auth">
          Don't have an account?
          <button type="button" onClick={() => navigate("/create-account")}>
            Create one
          </button>
        </div>
      </div>
    </AuthLayout>
  );
}

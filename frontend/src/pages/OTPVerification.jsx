import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Mail } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";
import AuthLayout from "../components/AuthLayout";
import BrandLogo from "../components/BrandLogo";
import { verifyOtp } from "../services/authService";

export default function OTPVerification() {
  const navigate = useNavigate();
  const location = useLocation();
  const email = location.state?.email;
  const userId = location.state?.userId;
  const flow = location.state?.flow || "login";

  const [otp, setOtp] = useState(["", "", "", "", "", ""]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [timer, setTimer] = useState(30);
  const inputRefs = useRef([]);

  useEffect(() => {
    if (!email || !userId) navigate("/login", { replace: true });
    else inputRefs.current[0]?.focus();
  }, [email, userId, navigate]);

  useEffect(() => {
    if (timer <= 0) return;
    const interval = setInterval(() => setTimer((prev) => prev - 1), 1000);
    return () => clearInterval(interval);
  }, [timer]);

  const handleOTPChange = (value, index) => {
    if (!/^\d?$/.test(value)) return;

    const next = [...otp];
    next[index] = value;
    setOtp(next);
    setError("");

    if (value && index < 5) inputRefs.current[index + 1]?.focus();
  };

  const handleKeyDown = (e, index) => {
    if (e.key === "Backspace" && !otp[index] && index > 0) {
      inputRefs.current[index - 1]?.focus();
    }
  };

  const handlePaste = (e) => {
    e.preventDefault();
    const pasted = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, 6);
    if (!pasted) return;

    const next = [...otp];
    pasted.split("").forEach((digit, i) => { next[i] = digit; });
    setOtp(next);
    inputRefs.current[Math.min(pasted.length, 5)]?.focus();
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const otpValue = otp.join("");

    if (otpValue.length !== 6) {
      setError("Please enter the complete 6-digit OTP.");
      return;
    }

    try {
      setLoading(true);
      setError("");
      
      const result = await verifyOtp(userId, otpValue);

      // Start every login from a clean slate so a previous account's
      // cached organization id can never leak into this session.
      localStorage.removeItem("organization_id");
      localStorage.setItem("user_id", String(userId));
      localStorage.setItem("user_email", email);

      if (result.needs_profile) {
        navigate("/choose-role", { state: { userId }, replace: true });
      } else {
        const role = String(result.role || "").toUpperCase();
        const redirectPath =
          result.redirect ||
          (role === "GOVERNMENT" ? "/government/dashboard"
            : role === "ORGANIZATION" ? "/organization/dashboard"
            : "/dashboard");
        navigate(redirectPath, { replace: true });
      }
    } catch (err) {
      console.error("OTP Error:", err);
      
      if (err.message.includes("Incorrect OTP")) {
        setError("Wrong OTP. Please check your email and try again.");
      } else if (err.message.includes("expired")) {
        setError("OTP expired. Please login again to get a new one.");
      } else if (err.message.includes("Too many attempts")) {
        setError("Too many failed attempts. Please login again.");
      } else if (err.message.includes("No OTP found")) {
        setError("No OTP found. Please login again.");
      } else {
        setError(err.message || "Something went wrong. Please try again.");
      }
    } finally {
      setLoading(false);
    }
  };

  if (!email || !userId) return null;

  return (
    <AuthLayout>
      <div className="auth-card otp-card">
        <button
          className="back-button"
          type="button"
          onClick={() => navigate(flow === "register" ? "/create-account" : "/login")}
        >
          <ArrowLeft size={18} /> Back
        </button>

        <div className="form-heading">
          <div className="desktop-card-logo"><BrandLogo /></div>
          <div className="otp-mail-icon"><Mail size={25} /></div>
          <h2>Verify Your Email</h2>
          <p>
            We've sent a 6-digit verification code
            <br />
            to <strong>{email}</strong>
          </p>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="otp-inputs" onPaste={handlePaste}>
            {otp.map((digit, index) => (
              <input
                key={index}
                ref={(el) => (inputRefs.current[index] = el)}
                type="text"
                inputMode="numeric"
                maxLength="1"
                autoComplete={index === 0 ? "one-time-code" : "off"}
                value={digit}
                onChange={(e) => handleOTPChange(e.target.value, index)}
                onKeyDown={(e) => handleKeyDown(e, index)}
                aria-label={`OTP digit ${index + 1}`}
              />
            ))}
          </div>

          {error && <div className="form-error">{error}</div>}

          <button className="primary-button" type="submit" disabled={loading}>
            {loading ? "Verifying..." : "Verify & Continue →"}
          </button>
        </form>

        <div className="resend-section">
          <span>Didn't receive the code? Check your inbox and spam folder. Codes expire after 5 minutes. If it has expired, return to Log In and sign in again to request a fresh code.</span>
        </div>
      </div>
    </AuthLayout>
  );
}

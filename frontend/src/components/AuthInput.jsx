import { Eye, EyeOff } from "lucide-react";
import { useState } from "react";

export default function AuthInput({
  type = "text",
  placeholder,
  value,
  onChange,
  icon,
  name,
  required = true,
  autoComplete,
}) {
  const [showPassword, setShowPassword] = useState(false);
  const isPassword = type === "password";

  return (
    <div className="auth-input-wrapper">
      <div className="input-icon">{icon}</div>
      <input
        name={name}
        type={isPassword && showPassword ? "text" : type}
        placeholder={placeholder}
        value={value}
        onChange={onChange}
        required={required}
        autoComplete={autoComplete}
      />
      {isPassword && (
        <button
          type="button"
          className="password-toggle"
          onClick={() => setShowPassword((v) => !v)}
          aria-label={showPassword ? "Hide password" : "Show password"}
        >
          {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      )}
    </div>
  );
}

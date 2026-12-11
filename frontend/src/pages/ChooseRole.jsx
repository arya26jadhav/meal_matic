import { useLocation, useNavigate } from "react-router-dom";
import { School, Building2, Truck, Landmark } from "lucide-react";
import AuthLayout from "../components/AuthLayout";
import BrandLogo from "../components/BrandLogo";

const ROLES = [
  {
    key: "school",
    label: "School",
    description: "Manage meals, attendance and nutrition for your school.",
    icon: School,
    path: "/complete-profile",
    available: true,
  },
  {
    key: "organization",
    label: "Organization",
    description: "Coordinate meal supply across multiple schools.",
    icon: Building2,
    path: "/complete-profile",
    available: true,
  },
  {
    key: "supplier",
    label: "Supplier",
    description: "Manage deliveries and supply schedules.",
    icon: Truck,
    available: false,
  },
  {
    key: "government",
    label: "Government",
    description: "Oversee schools, organizations and program compliance.",
    icon: Landmark,
    path: "/complete-profile",
    available: true,
  },
];

export default function ChooseRole() {
  const navigate = useNavigate();
  const location = useLocation();
  const userId = location.state?.userId;

  const handleSelect = (role) => {
    if (!role.available) return;
    navigate(role.path, { state: { userId, role: role.key } });
  };

  return (
    <AuthLayout>
      <div className="auth-card role-card">
        <div className="form-heading">
          <div className="desktop-card-logo">
            <BrandLogo />
          </div>
          <h2>Choose Your Portal</h2>
          <p>
            Tell us who you are so we can set up the right
            <br />
            dashboard for you.
          </p>
        </div>

        <div className="role-grid">
          {ROLES.map((role) => {
            const Icon = role.icon;
            return (
              <button
                key={role.key}
                type="button"
                className={`role-option${role.available ? "" : " role-option-disabled"}`}
                onClick={() => handleSelect(role)}
                disabled={!role.available}
              >
                <div className="role-icon">
                  <Icon size={22} />
                </div>
                <div className="role-text">
                  <strong>{role.label}</strong>
                  <span>{role.description}</span>
                </div>
                {!role.available && (
                  <span className="role-badge">Coming soon</span>
                )}
              </button>
            );
          })}
        </div>
      </div>
    </AuthLayout>
  );
}

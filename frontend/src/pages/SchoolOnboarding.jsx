import React from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Bell,
  BarChart3,
  Building2,
  Hash,
  ChevronDown,
  Landmark,
  Leaf,
  Lock,
  MapPin,
  Phone,
  School,
  User,
  Users,
  Utensils,
} from "lucide-react";
import AppSidebar from "../components/AppSidebar";
import SchoolTopbar from "../components/SchoolTopbar";
import { useSchoolProfile } from "../components/SchoolGuard";
import "../styles/schoolprofile.css";
import "./SchoolOnboarding.css";

// Same required fields as the school profile form (schoolprofile.jsx)
const REQUIRED_FIELDS = [
  "school_name",
  "udise_code",
  "school_type",
  "location",
  "school_contact",
  "school_email",
  "headmaster_name",
  "unit_id",
];

const YOULL_NEED = [
  [Building2, "School Name"],
  [Hash, "UDISE Code"],
  [School, "School Type"],
  [MapPin, "Location"],
  [Phone, "Contact Number & Email"],
  [User, "Headmaster Name"],
  [Landmark, "Administrative Unit"],
];

const PREVIEW = [
  {
    icon: Users,
    tone: "rose",
    title: "Student Nutrition",
    text: "Personalized insights about student health and nutrition will appear here.",
  },
  {
    icon: Utensils,
    tone: "green",
    title: "Meal Planning",
    text: "Your school's meal recommendations will appear here.",
  },
  {
    icon: BarChart3,
    tone: "rose",
    title: "Nutrition Reports",
    text: "Reports will be generated after your profile is complete.",
  },
  {
    icon: Leaf,
    tone: "green",
    title: "Healthy Communities",
    text: "Build better eating habits and a healthier future for your students.",
  },
];

function greeting() {
  const h = new Date().getHours();
  if (h < 12) return "Good morning,";
  if (h < 17) return "Good afternoon,";
  return "Good evening,";
}

/**
 * "Complete profile" dashboard — shown to a school account until its
 * school profile is saved (status ACTIVE). The button opens the profile form.
 */
export default function SchoolOnboarding() {
  const navigate = useNavigate();
  const { school } = useSchoolProfile();

  // A saved DRAFT counts towards the progress bar
  const filled = REQUIRED_FIELDS.filter((f) => {
    const v = school?.[f];
    return v !== null && v !== undefined && String(v).trim() !== "";
  }).length;
  const progress = Math.round((filled / REQUIRED_FIELDS.length) * 100);
  const started = filled > 0;

  const email = localStorage.getItem("user_email") || "";
  const initials = (school?.school_name || email || "SA")
    .replace(/[^A-Za-z ]/g, " ")
    .trim()
    .split(/\s+/)
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase() || "SA";

  const goToProfile = () => navigate("/school-profile");

  return (
    <div className="school-profile-page school-onboarding">

      {/* ================= SIDEBAR ================= */}

      <AppSidebar />

      {/* ================= MAIN AREA ================= */}

      <main className="school-profile-main school-main">
        <SchoolTopbar />

        <section className="school-profile-content so-content school-content">
          {/* ---------------- Welcome + completion card ---------------- */}
          <section className="so-top">
            <div className="so-welcome">
              <div className="so-welcome-copy">
                <span className="so-greeting">{greeting()}</span>
                <h2>Welcome to your MealMatic school dashboard!</h2>
                <p>
                  Your account has been created successfully. To get the most out of
                  MealMatic, please complete your school profile. This helps us provide
                  personalized nutrition insights, meal recommendations and tools
                  tailored to your school.
                </p>
              </div>
              <div className="so-art" aria-hidden="true">
                <div className="so-bowl">🥗</div>
                <span className="so-leaf so-leaf-a">🌿</span>
                <span className="so-leaf so-leaf-b">🌱</span>
              </div>
            </div>

            <div className="so-card">
              <div className="so-card-main">
                <div className="so-card-title">
                  <span className="so-card-icon"><Leaf size={18} /></span>
                  <div>
                    <h3>Your personalized dashboard is waiting 🌱</h3>
                    <p>
                      Complete your school profile to unlock nutrition insights,
                      meal planning and school-specific recommendations.
                    </p>
                  </div>
                </div>

                <div className="so-progress">
                  <div className="so-progress-label">
                    <span>Profile completion</span>
                    <strong>{progress}%</strong>
                  </div>
                  <div
                    className="so-progress-track"
                    role="progressbar"
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={progress}
                  >
                    <div className="so-progress-fill" style={{ width: `${progress}%` }} />
                  </div>
                </div>

                <button type="button" className="so-cta" onClick={goToProfile}>
                  {started ? "Continue School Profile" : "Complete School Profile"}
                  <ArrowRight size={16} />
                </button>
                <small className="so-cta-note">It only takes about 2 minutes.</small>
              </div>

              <div className="so-need">
                <h4>You'll need to provide:</h4>
                <ul>
                  {YOULL_NEED.map(([Icon, label]) => (
                    <li key={label}>
                      <span><Icon size={14} /></span>
                      {label}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </section>

          {/* ---------------- Locked preview ---------------- */}
          <section className="so-preview">
            <h2>Your Dashboard</h2>
            <p>Here's a quick preview of what you'll get once your profile is complete.</p>

            <div className="so-preview-grid">
              {PREVIEW.map(({ icon: Icon, tone, title, text }) => (
                <button
                  type="button"
                  key={title}
                  className="so-locked-card"
                  onClick={goToProfile}
                >
                  <span className={`so-locked-icon ${tone}`}><Icon size={20} /></span>
                  <strong>{title}</strong>
                  <span className="so-locked-text">{text}</span>
                  <span className="so-locked-footer">
                    <Lock size={14} /> Complete profile to unlock
                    <ArrowRight size={14} className="so-locked-arrow" />
                  </span>
                </button>
              ))}
            </div>
          </section>
        </section>
      </main>
    </div>
  );
}

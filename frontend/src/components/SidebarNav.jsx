import React from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  LayoutDashboard,
  School,
  Users,
  CalendarDays,
  Utensils,
  ClipboardList,
  ShieldCheck,
  MessageCircle,
  FileText,
  Trash2,
  BarChart3,
  Camera,
  Lock,
  LogOut,
} from "lucide-react";
import { clearSession } from "../utils/logout";
import { useOptionalSchoolProfile } from "./SchoolGuard";

// Single source of truth for the app's navigation.
// Every page's sidebar renders this exact list, in this exact order,
// so the nav is identical everywhere and every item links to a real page.
export const NAV_ITEMS = [
  { key: "dashboard", label: "Dashboard", icon: LayoutDashboard, path: "/dashboard" },
  { key: "enrollment", label: "Enrollment", icon: Users, path: "/enrollment" },
  { key: "calendar", label: "Calendar", icon: CalendarDays, path: "/calendar" },
  { key: "meal-plan", label: "Meal Plan", icon: Utensils, path: "/meal-plan" },
  { key: "attendance", label: "Attendance", icon: ClipboardList, path: "/attendance" },
  { key: "meal-verification", label: "Meal Verification", icon: ShieldCheck, path: "/meal-verification" },
  { key: "feedback", label: "Meal Feedback", icon: MessageCircle, path: "/feedback" },
  { key: "organizational-feedback", label: "Organization Feedback", icon: FileText, path: "/organizational-feedback" },
  { key: "wastage", label: "Wastage", icon: Trash2, path: "/wastage" },
  { key: "washroom", label: "Washroom Photos", icon: Camera, path: "/washroom" },
  { key: "reports", label: "Monthly Reports", icon: BarChart3, path: "/reports" },
];

const SETUP_PATHS = ["/dashboard", "/school-profile"];

/**
 * Renders the shared nav item links. Drop this inside any page's
 * <nav className="...-nav"> element — it inherits that page's existing
 * nav-item CSS class so every sidebar keeps its own look, but every
 * sidebar now shows the same items in the same order, and every item
 * is a real, working link (with automatic active-state highlighting).
 *
 * Props:
 *  - itemClassName: the CSS class each page already uses for a nav row
 *    (e.g. "nav-item", "calendar-nav-item", "feedback-nav-item")
 *  - iconSize: icon pixel size to match the page's existing icons
 */
export default function SidebarNav({ itemClassName = "nav-item", iconSize = 18 }) {
  const navigate = useNavigate();
  const schoolProfile = useOptionalSchoolProfile();
  // Until the school profile is saved, only "Dashboard" (complete-profile view)
  // and "School Profile" (the form) can be opened.
  const profileIncomplete = schoolProfile ? !schoolProfile.complete : false;

  return (
    <>
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;

        if (profileIncomplete && !SETUP_PATHS.includes(item.path)) {
          return (
            <div
              key={item.key}
              className={itemClassName}
              aria-disabled="true"
              title="Complete your school profile to unlock"
              style={{ opacity: 0.5, cursor: "not-allowed" }}
            >
              <Icon size={iconSize} strokeWidth={2} />
              <span>{item.label}</span>
              <Lock size={12} style={{ marginLeft: "auto" }} />
            </div>
          );
        }

        return (
          <NavLink
            key={item.key}
            to={item.path}
            style={{ textDecoration: "none" }}
            className={({ isActive }) =>
              isActive ? `${itemClassName} active` : itemClassName
            }
          >
            <Icon size={iconSize} strokeWidth={2} />
            <span>{item.label}</span>
          </NavLink>
        );
      })}
      <button
        type="button"
        className={itemClassName}
        onClick={() => {
          clearSession();
          navigate("/login", { replace: true });
        }}
        style={{ width: "100%", background: "transparent", border: 0, font: "inherit", textAlign: "left", cursor: "pointer", marginTop: 6 }}
      >
        <LogOut size={iconSize} strokeWidth={2} />
        <span>Logout</span>
      </button>
    </>
  );
}

import React from "react";
import Dashboard from "./schooldashboard";
import SchoolOnboarding from "./SchoolOnboarding";
import { useSchoolProfile } from "../components/SchoolGuard";

// /dashboard
//   school profile NOT saved yet -> "complete profile" dashboard
//   school profile saved         -> main (personalized) school dashboard
export default function SchoolHome() {
  const { complete } = useSchoolProfile();
  return complete ? <Dashboard /> : <SchoolOnboarding />;
}

import React from "react";
import { NavLink } from "react-router-dom";

// Switches between the two organization forecast pages.
export default function ForecastTabs() {
  return (
    <nav className="fc-tabs" aria-label="Forecast type">
      <NavLink to="/organization/attendance-forecast" className={({ isActive }) => (isActive ? "on" : "")}>
        Attendance forecast
      </NavLink>
      <NavLink to="/organization/wastage-forecast" className={({ isActive }) => (isActive ? "on" : "")}>
        Waste forecast
      </NavLink>
    </nav>
  );
}

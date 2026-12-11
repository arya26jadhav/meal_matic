import React, { useEffect, useState } from "react";
import AppSidebar from "../components/AppSidebar";
import SchoolTopbar from "../components/SchoolTopbar";
import { getMealPlan, getUserId } from "../services/apiService";

import {
  Utensils,
  Bell,
  ChevronLeft,
  ChevronRight,
  Leaf,
  Flame,
  Wheat,
  Droplets,
  Info,
} from "lucide-react";

import "../styles/mealPlan.css";
import "./mealPlanFill.css";

/* ============================================================
   HELPERS
   Meals come from the meal optimization engine via
   GET /school/meal-plan/{user_id}
============================================================ */

const fmtDate = (iso) => {
  const d = new Date(`${iso}T00:00:00`);
  if (!iso || Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
};

const shiftDate = (iso, days) => {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() + days);
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
};

const val = (v, unit = "") => (v == null ? "—" : `${Math.round(v)}${unit}`);

const rangeText = (r, unit) =>
  !r ? "—" : r[0] === r[1] ? `${Math.round(r[0])}${unit}` : `${Math.round(r[0])} – ${Math.round(r[1])}${unit}`;

function toCard(day) {
  const n = day.nutrition || {};
  return {
    day: day.weekday,
    date: fmtDate(day.date),
    meal: day.meal_name,
    calories: n.calories == null ? "— kcal" : `${Math.round(n.calories)} kcal`,
    protein: val(n.protein, "g"),
    carbs: val(n.carbohydrates, "g"),
    fats: val(n.fat, "g"),
  };
}

/* ============================================================
   MEAL CARD
============================================================ */

function MealCard({ item }) {
  return (
    <div className="meal-card">

      {/* DAY HEADER */}
      <div className="meal-card-header">
        <h2>{item.day}</h2>
        <p>{item.date}</p>
      </div>

      {/* MEAL CONTENT */}
      <div className="meal-content">

        <div className="lunch-row">

          <div className="lunch-icon">
            <Utensils size={24} />
          </div>

          <div className="lunch-details">
            <h3>Lunch</h3>

            <p>{item.meal || "No meal planned"}</p>
          </div>

        </div>

        {/* NUTRITION INFORMATION */}
        <div className="nutrition-box">

          <div className="nutrition-title">

            <Leaf size={14} />

            <span>
              Nutrition Info
              <br />
              (approx.)
            </span>

          </div>

          <div className="nutrition-values">

            <span>
              <strong>{item.calories}</strong>
            </span>

            <span>|</span>

            <span>P: {item.protein}</span>

            <span>|</span>

            <span>C: {item.carbs}</span>

            <span>|</span>

            <span>F: {item.fats}</span>

          </div>

        </div>

      </div>

    </div>
  );
}

/* ============================================================
   MEAL PLAN
============================================================ */

function MealPlan() {
  const [plan, setPlan] = useState(null);
  const [start, setStart] = useState(null); // null = let the server pick the week
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const userId = getUserId();
    if (!userId) {
      setError("Please log in again.");
      setLoading(false);
      return;
    }
    setLoading(true);
    getMealPlan(userId, start)
      .then((data) => {
        setPlan(data);
        setError("");
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [start]);

  const days = plan?.days || [];
  const summary = plan?.summary;
  const canGoPrev =
    !!plan?.first_plan_date && plan.start_date > plan.first_plan_date;
  const canGoNext =
    !!plan?.last_plan_date && plan.end_date < plan.last_plan_date;
  const isDraft = (plan?.statuses || []).includes("DRAFT");

  return (
    <div className="mealplan-page">

      {/* ======================================================
          SIDEBAR
      ====================================================== */}

      <AppSidebar />


      {/* ======================================================
          MAIN CONTENT
      ====================================================== */}

      <main className="main-content school-main">

        {/* ====================================================
            TOP HEADER
        ==================================================== */}

        <SchoolTopbar />


        {/* ====================================================
            PAGE CONTENT
        ==================================================== */}

        <section className="page-container school-content">


          {/* ==================================================
              PAGE BANNER
          ================================================== */}

          <div className="page-banner">

            <div className="banner-left">

              <div className="meal-title-icon">
                <Utensils size={27} />
              </div>

              <div>

                <h1>Meal Plan</h1>

                <p>
                  Nutritious meals for healthy students and a
                  stronger tomorrow.
                </p>

              </div>

            </div>


            <div className="banner-badge">

              <Leaf size={17} />

              <span>
                7 Day Meal Plan
              </span>

            </div>

          </div>


          {/* ==================================================
              WEEK SELECTOR
          ================================================== */}

          <div className="week-row">

            <button
              className="week-arrow"
              type="button"
              aria-label="Previous week"
              onClick={() => setStart(shiftDate(plan.start_date, -7))}
              disabled={!canGoPrev}
            >
              <ChevronLeft size={21} />
            </button>


            <div className="week-selector">

              <strong>{plan ? "Meal Plan" : "Week"}</strong>
              <span>
                {plan ? `(${fmtDate(plan.start_date)} – ${fmtDate(plan.end_date)})` : ""}
              </span>

            </div>


            <button
              className="week-arrow"
              type="button"
              aria-label="Next week"
              onClick={() => setStart(shiftDate(plan.start_date, 7))}
              disabled={!canGoNext}
            >
              <ChevronRight size={21} />
            </button>

          </div>


          {/* ==================================================
              MEALS + NUTRITION
          ================================================== */}

          <div className="meal-layout">


            {/* 7 DAY MEALS */}

            <div className="meal-grid">

              {loading && <p style={{ padding: "16px" }}>Loading meal plan…</p>}
              {!loading && error && (
                <p style={{ padding: "16px", color: "#b3261e" }}>{error}</p>
              )}
              {!loading && !error && plan && !plan.has_plan && (
                <p style={{ padding: "24px 20px", margin: 0, lineHeight: 1.6, color: "#4d7a6d" }}>
                  No meals have been planned for your school yet. Once the
                  organization runs the meal optimizer, the suggested menu will
                  appear here.
                </p>
              )}
              {!loading &&
                !error &&
                plan?.has_plan &&
                days.map((d) => (
                  <MealCard key={d.date} item={toCard(d)} />
                ))}

            </div>


            {/* =================================================
                WEEKLY NUTRITION SUMMARY
            ================================================= */}

            <aside className="weekly-summary">

              <div className="summary-heading">

                <Leaf size={25} />

                <div>
                  <h2>Weekly Nutrition</h2>
                  <h2>Summary</h2>
                </div>

              </div>


              {/* CALORIES */}

              <div className="summary-item">

                <div className="summary-icon">
                  <Flame size={16} />
                </div>

                <div>

                  <span>
                    Average Calories
                  </span>

                  <strong>
                    {summary?.avg_calories == null ? "—" : `~ ${Math.round(summary.avg_calories)} kcal / meal`}
                  </strong>

                </div>

              </div>


              {/* PROTEIN */}

              <div className="summary-item">

                <div className="summary-icon">
                  <Leaf size={16} />
                </div>

                <div>

                  <span>Protein</span>

                  <strong>
                    {rangeText(summary?.protein_range, " g")} / meal
                  </strong>

                </div>

              </div>


              {/* CARBOHYDRATES */}

              <div className="summary-item">

                <div className="summary-icon">
                  <Wheat size={16} />
                </div>

                <div>

                  <span>
                    Carbohydrates
                  </span>

                  <strong>
                    {rangeText(summary?.carbs_range, " g")} / meal
                  </strong>

                </div>

              </div>


              {/* FATS */}

              <div className="summary-item">

                <div className="summary-icon">
                  <Droplets size={16} />
                </div>

                <div>

                  <span>Fats</span>

                  <strong>
                    {rangeText(summary?.fat_range, " g")} / meal
                  </strong>

                </div>

              </div>


              {/* MESSAGE */}

              <div className="summary-message">

                <Leaf size={23} />

                <span>
                  Good food fuels
                  <br />
                  healthy minds!
                </span>

              </div>

            </aside>

          </div>


          {/* ==================================================
              NOTE
          ================================================== */}

          <div className="nutrition-note">

            <Info size={14} />

            <span>
              Nutrition values are approximate and may vary
              based on portion size and ingredients.
              {isDraft && " This menu is suggested by the meal optimization engine and is still a draft."}
            </span>

          </div>

        </section>

      </main>

    </div>
  );
}

export default MealPlan;

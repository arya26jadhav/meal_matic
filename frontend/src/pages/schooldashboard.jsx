import ServiceChips from "../components/ServiceChips";
import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import AppSidebar from "../components/AppSidebar";
import SchoolTopbar from "../components/SchoolTopbar";
import { useSchoolProfile } from "../components/SchoolGuard";
import { getUserId, markDeliveryReceived } from "../services/apiService";
import "./schooldashboard.css";
import "./orgProgramsCard.css";

// Photos live in frontend/public/images. If a file is missing, a soft green
// panel is shown instead of a broken image.
const MEAL_PHOTO = "/images/healthy-meal.png";
const STUDENTS_PHOTO = "/images/students-meal.png";

function Arrow() {
  return <span className="arrow">→</span>;
}

function MealPhoto({ className = "", src, alt }) {
  const [failed, setFailed] = useState(false);
  if (failed) {
    return (
      <div className={`meal-photo fallback ${className}`} aria-hidden="true">
        <span>Healthy meals, happy students</span>
      </div>
    );
  }
  return (
    <img
      className={`meal-photo ${className}`}
      src={src}
      alt={alt}
      onError={() => setFailed(true)}
    />
  );
}

function AlertRow({ type, title, text, action, positive, disabled, onAction }) {
  return (
    <div className={`alert-row ${positive ? "positive" : ""}`}>
      <div className="alert-icon">{positive ? "✓" : type}</div>
      <div className="alert-copy">
        <div className="alert-title">{title}</div>
        <div className="alert-text">{text}</div>
      </div>
      <button className="outline-action" disabled={disabled} onClick={onAction}>{action}</button>
    </div>
  );
}

function greeting() {
  const h = new Date().getHours();
  if (h < 12) return "Good Morning,";
  if (h < 17) return "Good Afternoon,";
  return "Good Evening,";
}

export default function Dashboard() {
  const navigate = useNavigate();
  const { dashboard, actions, liveLoading, liveError: error, reloadLive } = useSchoolProfile();
  const [receivingDeliveryId, setReceivingDeliveryId] = useState(null);
  const [receiptError, setReceiptError] = useState("");
  const loading = liveLoading || (!dashboard && !error);

  const handleAction = async (action) => {
    if (action.type !== "delivery-receipt") {
      navigate(action.path);
      return;
    }

    const userId = getUserId();
    if (!userId) {
      setReceiptError("Please log in again to mark this delivery received.");
      return;
    }

    setReceiptError("");
    setReceivingDeliveryId(action.delivery_id);
    try {
      await markDeliveryReceived(userId, action.delivery_id);
      await reloadLive();
    } catch (actionError) {
      setReceiptError(actionError.message || "Could not mark delivery received.");
    } finally {
      setReceivingDeliveryId(null);
    }
  };

  const expectedMeals = dashboard?.expected_meals ?? 0;
  const currentMeal = dashboard?.current_meal || null;
  const mealDateLabel = currentMeal
    ? new Date(`${currentMeal.date}T00:00:00`).toLocaleDateString("en-GB", {
        day: "2-digit", month: "short", year: "numeric",
      })
    : "";
  const mealNutrition = currentMeal?.nutrition;
  const attendance = dashboard?.attendance;
  const orgs = dashboard?.assigned_organizations || (dashboard?.assigned_organization ? [dashboard.assigned_organization] : []);

  return (
    <div className="school-dashboard">
      <AppSidebar />

      <main className="main-content school-main">
        <SchoolTopbar />

        <div className="school-content">
          <section className="welcome-banner">
            <div className="welcome-copy">
              <div className="eyebrow">{greeting()}</div>
              <h2>Welcome to your School Portal</h2>
              <p>Here’s a quick overview of your meals and important updates for today.</p>
            </div>
            <div className="welcome-art">
              <MealPhoto className="welcome-photo" src={STUDENTS_PHOTO} alt="Students receiving their meals at school" />
              <div className="welcome-note">Healthy Meals<br />Happy Students <span>♡</span></div>
            </div>
          </section>

          <section className="card org-programs-card">
            <div className="org-programs-label">
              Meal Program Organizations
            </div>
            {loading ? (
              <p className="org-program-empty">Loading…</p>
            ) : orgs.length ? (
              orgs.map((org) => (
                <div key={org.organization_id} className="org-program-item">
                  <h3>{org.name}{org.type ? ` · ${org.type}` : ""}</h3>
                  <div className="org-program-chips"><ServiceChips services={org.services} /></div>
                  <p className="org-program-meta">
                    {[org.contact_person, org.phone, org.email].filter(Boolean).join(" · ") || "No contact details on file"}
                    {org.since ? ` · Assigned from ${new Date(`${org.since}T00:00:00`).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" })}` : ""}
                    {org.until ? ` until ${new Date(`${org.until}T00:00:00`).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" })}` : ""}
                  </p>
                </div>
              ))
            ) : (
              <p className="org-program-empty">
                No organization has been allocated to your school yet. The government will assign one.
              </p>
            )}
          </section>

          <section className="dashboard-grid">
            <article className="card meal-card">
              <div className="meal-card-top">
                <div className="card-heading">
                  <div className="heading-icon">♨</div>
                  <h3>{currentMeal && !currentMeal.is_today ? "Next Meal" : "Today’s Meal"}</h3>
                </div>
                {currentMeal && <span className="meal-day-pill">{mealDateLabel}</span>}
              </div>

              <MealPhoto className="meal-card-photo" src={MEAL_PHOTO} alt="A balanced thali meal" />

              <div className="meal-body">
                <h4>{currentMeal ? currentMeal.meal_name : "No meal planned yet"}</h4>
                <p className="meal-sub">
                  {currentMeal
                    ? `${currentMeal.weekday}${currentMeal.is_today ? "" : " · upcoming"}`
                    : "Run the meal optimizer to get a menu"}
                </p>

                {mealNutrition && mealNutrition.calories != null && (
                  <div className="meal-chips">
                    <span>≈ {Math.round(mealNutrition.calories)} kcal</span>
                    {mealNutrition.protein != null && <span>Protein {mealNutrition.protein} g</span>}
                  </div>
                )}

                <div className="meal-stats">
                  <div className="meal-stat">
                    <small>Expected students</small>
                    <strong>{expectedMeals}</strong>
                  </div>
                  <div className="meal-stat">
                    <small>Present today</small>
                    <strong>{attendance?.is_today ? attendance.total_present : "—"}</strong>
                  </div>
                  <div className="meal-stat shortage">
                    <small>Delivery status</small>
                    <strong>{dashboard?.delivery_status || "—"}</strong>
                  </div>
                </div>

                <button className="green-pill" onClick={() => navigate("/meal-plan")}>
                  View 7-Day Meal Plan <Arrow />
                </button>
              </div>
            </article>

            <article className="card action-card">
              <div className="action-heading">
                <div className="action-title">
                  <span className="bell">♧</span>
                  <h3>Action Required{actions.length > 0 && <span className="action-count">{actions.length}</span>}</h3>
                </div>
                {actions.length > 0 && (
                  <button className="view-all" onClick={() => navigate(actions[0].path)}>Start <Arrow /></button>
                )}
              </div>

              <div className="alerts">
                {loading && <p className="alert-text">Loading…</p>}
                {!loading && error && <p className="alert-text">{error}</p>}
                {receiptError && <p className="alert-text">{receiptError}</p>}
                {!loading && !error && actions.length === 0 && (
                  <AlertRow
                    positive
                    title="All caught up"
                    text="Nothing pending right now"
                    action="View Feedback"
                    onAction={() => navigate("/feedback")}
                  />
                )}
                {!loading &&
                  actions.map((a) => (
                    <AlertRow
                      key={a.id}
                      type="!"
                      title={a.title}
                      text={a.text}
                      action={receivingDeliveryId === a.delivery_id ? "Updating…" : a.cta}
                      disabled={a.disabled || receivingDeliveryId !== null}
                      onAction={() => handleAction(a)}
                    />
                  ))}
              </div>
            </article>
          </section>

          <section className="bottom-card">
            <div className="bottom-illustration">
              <div className="tiny-sun">☼</div>
              <div className="school-icon">⌂</div>
            </div>

            <div className="bottom-message">
              <h3>Keep up the great work!</h3>
              <p>Your timely updates and meal management<br />help ensure healthy meals for every student.</p>
            </div>

            <div className="bottom-links">
              <button onClick={() => navigate("/calendar")}>▣ <span>View Calendar</span> <Arrow /></button>
              <button onClick={() => navigate("/reports")}>▤ <span>View Monthly Reports</span> <Arrow /></button>
              <button onClick={() => navigate("/wastage")}>⌁ <span>Wastage Report</span> <Arrow /></button>
            </div>

            <div className="bottom-leaves">⌁</div>
          </section>
        </div>
      </main>
    </div>
  );
}

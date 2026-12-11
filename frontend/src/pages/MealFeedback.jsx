import React, { useEffect, useState } from "react";

import {
  Leaf,
  Utensils,
  MessageSquare,
  Bell,
  ChevronDown,
  Star,
  CalendarDays,
  Send,
  Info,
  ClipboardList,
  Package,
  Award,
} from "lucide-react";
import AppSidebar from "../components/AppSidebar";
import SchoolTopbar from "../components/SchoolTopbar";
import {
  getMealPlanItems,
  submitMealFeedback,
  getUserId,
} from "../services/apiService";

import "../styles/mealFeedback.css";

const MealFeedback = () => {
  const [mealPlanItemId, setMealPlanItemId] = useState("");
  const [tasteRating, setTasteRating] = useState(0);
  const [qualityRating, setQualityRating] = useState(0);
  const [quantityRating, setQuantityRating] = useState(0);
  const [comments, setComments] = useState("");
  const [meals, setMeals] = useState([]);
  const [loadError, setLoadError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const userId = getUserId();

  useEffect(() => {
    if (!userId) {
      setLoadError("No logged-in user found.");
      return;
    }
    getMealPlanItems(userId)
      .then((data) => setMeals(data.meal_plan_items || []))
      .catch((err) => setLoadError(err.message));
  }, [userId]);

  // Match by id, not name — the meal-plan-items endpoint only
  // returns date + expected_students, no name/organization/type.
  const selectedMeal = meals.find(
    (item) => String(item.meal_plan_item_id) === String(mealPlanItemId)
  );

  const renderStars = (rating, setRating) => {
    return (
      <div className="star-rating">

        {[1, 2, 3, 4, 5].map((star) => (
          <button
            key={star}
            type="button"
            className={`star-button ${
              star <= rating ? "selected" : ""
            }`}
            onClick={() => setRating(star)}
            aria-label={`Rate ${star} out of 5`}
          >
            <Star
              size={24}
              fill={star <= rating ? "currentColor" : "none"}
            />
          </button>
        ))}

      </div>
    );
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (!userId) {
      alert("No logged-in user found.");
      return;
    }

    if (!mealPlanItemId) {
      alert("Please select a meal or delivery.");
      return;
    }

    if (!tasteRating || !qualityRating || !quantityRating) {
      alert("Please provide all three ratings.");
      return;
    }

    setSubmitting(true);
    try {
      await submitMealFeedback(userId, {
        meal_plan_item_id: Number(mealPlanItemId),
        taste_rating: tasteRating,
        quality_rating: qualityRating,
        quantity_rating: quantityRating,
        issues: comments || null,
      });

      alert("Feedback submitted successfully!");

      setMealPlanItemId("");
      setTasteRating(0);
      setQualityRating(0);
      setQuantityRating(0);
      setComments("");
    } catch (err) {
      alert(err.message || "Failed to submit feedback.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="feedback-page">

      {/* ================= SIDEBAR ================= */}

      <AppSidebar />


      {/* ================= MAIN ================= */}

      <main className="feedback-main school-main">

        {/* HEADER */}

        <SchoolTopbar />


        {/* ================= CONTENT ================= */}

        <div className="feedback-content school-content">

          {/* HERO */}

          <section className="feedback-hero">

            <div className="hero-text">

              <div className="hero-small-title">
                MEAL FEEDBACK FORM
              </div>

              <h1>
                Share Your Feedback
                <span>·</span>
                <Leaf size={27} />
              </h1>

              <p>
                Your feedback helps us improve the quality of meals
                and ensure better nutrition for our students. Please
                take a moment to share your thoughts.
              </p>

            </div>

            <div className="hero-illustration">

              <div className="food-bowl-large">
                🍲
              </div>

              <div className="clipboard">
                <div className="clip-top"></div>

                <div className="clipboard-stars">
                  ★★★★★
                </div>

                <div className="clipboard-line"></div>
                <div className="clipboard-line short"></div>
                <div className="clipboard-line"></div>
              </div>

              <div className="hero-heart">
                ♥
              </div>

            </div>

          </section>


          {/* TWO COLUMN AREA */}

          <form
            className="feedback-layout"
            onSubmit={handleSubmit}
          >

            {/* ================= LEFT ================= */}

            <div className="feedback-left">

              {/* MEAL SELECT */}

              <section className="feedback-card meal-card">

                <div className="section-heading">

                  <div className="section-heading-icon">
                    <Utensils size={20} />
                  </div>

                  <div>
                    <h2>Select Meal / Delivery</h2>

                    <p>
                      Choose the meal or delivery you want to
                      provide feedback for.
                    </p>
                  </div>

                </div>


                <div className="feedback-select-wrapper">

                  <select
                    value={mealPlanItemId}
                    onChange={(e) =>
                      setMealPlanItemId(e.target.value)
                    }
                  >

                    <option value="">
                      Select Meal / Delivery
                    </option>

                    {meals.map((item) => (
                      <option
                        key={item.meal_plan_item_id}
                        value={item.meal_plan_item_id}
                      >
                        {item.date} — {item.expected_students} students
                      </option>
                    ))}

                  </select>

                  <ChevronDown size={18} />

                </div>

              </section>


              {/* RATINGS */}

              <section className="feedback-card ratings-card">

                <div className="section-heading">

                  <div className="section-heading-icon">
                    <Star size={20} />
                  </div>

                  <div>
                    <h2>Ratings</h2>

                    <p>
                      Rate your experience from 1 to 5 stars.
                    </p>
                  </div>

                </div>


                <div className="ratings-grid">

                  {/* TASTE */}

                  <div className="rating-box">

                    <div className="rating-icon">
                      <Star size={20} />
                    </div>

                    <div className="rating-content">

                      <h3>Taste Rating</h3>

                      {renderStars(
                        tasteRating,
                        setTasteRating
                      )}

                    </div>

                  </div>


                  {/* QUALITY */}

                  <div className="rating-box">

                    <div className="rating-icon">
                      <Award size={20} />
                    </div>

                    <div className="rating-content">

                      <h3>Quality Rating</h3>

                      {renderStars(
                        qualityRating,
                        setQualityRating
                      )}

                    </div>

                  </div>


                  {/* QUANTITY */}

                  <div className="rating-box">

                    <div className="rating-icon">
                      <Package size={20} />
                    </div>

                    <div className="rating-content">

                      <h3>Quantity Rating</h3>

                      {renderStars(
                        quantityRating,
                        setQuantityRating
                      )}

                    </div>

                  </div>

                </div>

              </section>

            </div>


            {/* ================= RIGHT ================= */}

            <div className="feedback-right">

              {/* MEAL DETAILS */}

              <section className="feedback-card details-card">

                <div className="details-header">

                  <div className="details-title">

                    <Info size={18} />

                    <h2>
                      Meal / Delivery Details
                    </h2>

                  </div>

                  <span className="active-partner">
                    <span></span>
                    Active Partner
                  </span>

                </div>


                {loadError && (
                  <p style={{ color: "#c0392b", fontSize: 13 }}>{loadError}</p>
                )}

                {selectedMeal ? (
                  <div className="details-list">

                    <div className="detail-row">

                      <CalendarDays size={18} />

                      <div>
                        <label>
                          Date
                        </label>

                        <strong>
                          {selectedMeal.date}
                        </strong>
                      </div>

                    </div>


                    <div className="detail-row">

                      <Utensils size={18} />

                      <div>
                        <label>
                          Expected Students
                        </label>

                        <strong>
                          {selectedMeal.expected_students}
                        </strong>
                      </div>

                    </div>

                  </div>
                ) : (

                  <div className="empty-details">

                    <ClipboardList size={28} />

                    <p>
                      Select a meal to view its delivery
                      details.
                    </p>

                  </div>

                )}

              </section>


              {/* COMMENTS */}

              <section className="feedback-card comments-card">

                <div className="comments-heading">

                  <div className="comments-icon">
                    <MessageSquare size={17} />
                  </div>

                  <div>

                    <h2>
                      Issues or Comments
                      <span>(Optional)</span>
                    </h2>

                    <p>
                      Let us know if you faced any issues or
                      have suggestions for improvement.
                    </p>

                  </div>

                </div>


                <textarea
                  value={comments}
                  onChange={(e) =>
                    setComments(e.target.value)
                  }
                  maxLength={500}
                  placeholder="Write your comments or suggestions here..."
                />

                <div className="comment-count">
                  {comments.length}/500
                </div>

              </section>


              {/* SUBMIT */}

              <div className="submit-area">

                <button
                  type="submit"
                  className="feedback-submit"
                  disabled={submitting}
                >

                  <Send size={17} />

                  {submitting ? "Submitting…" : "Submit Feedback"}

                  <span>→</span>

                </button>

              </div>

            </div>

          </form>

        </div>

      </main>

    </div>
  );
};

export default MealFeedback;
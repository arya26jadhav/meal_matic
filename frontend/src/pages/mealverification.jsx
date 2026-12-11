import React, { useEffect, useRef, useState } from "react";

import {
  Camera,
  Upload,
  X,
  CheckCircle,
  AlertTriangle,
  XCircle,
  CalendarCheck,
  CalendarDays,
  ShieldCheck,
  Utensils,
  Leaf,
} from "lucide-react";
import AppSidebar from "../components/AppSidebar";
import SchoolTopbar from "../components/SchoolTopbar";
import MealAnalysisPanel, { PlannedMealCard } from "../components/MealAnalysisPanel";
import {
  getMealPlanItems,
  getVerifications,
  getExpectedMeal,
  getVerificationDetail,
  submitMealVerification,
  getUserId,
} from "../services/apiService";
import { API_URL } from "../services/apiConfig";

import "./mealverification.css";
import "./mealVerificationFill.css";

function statusFromVerification(v) {
  if (v.received_status === "YES" && v.served_status === "YES") return "Good";
  if (v.received_status === "NO") return "Bad/Flagged";
  return "Moderate";
}

/* Turns the stored photo path into a URL the browser can load.
   Windows backslashes become slashes, and a leading slash is removed
   so the path always joins cleanly onto the API address. */
function photoUrl(path) {
  if (!path) return null;
  const clean = String(path).replace(/\\/g, "/").replace(/^\/+/, "");
  return `${API_URL}/${clean}`;
}

/* Shows the photo, or a readable message if the file cannot be loaded.
   Hover over the message to see the URL that was tried. */
function PhotoThumb({ src }) {
  const [failed, setFailed] = useState(false);
  if (!src) {
    return <span className="photo-none">No photo</span>;
  }
  if (failed) {
    return (
      <span className="photo-missing" title={src}>
        Photo file not found on server
      </span>
    );
  }
  return (
    <img
      className="history-meal-image"
      src={src}
      alt="Meal"
      onError={() => setFailed(true)}
    />
  );
}


// ======================================================
// COMPONENT
// ======================================================

export default function MealVerification() {

  const fileInputRef = useRef(null);

  const [selectedImage, setSelectedImage] = useState(null);

  const [imagePreview, setImagePreview] = useState(null);

  const [mealScore, setMealScore] = useState("—");

  const [expectedMealInfo, setExpectedMealInfo] = useState(null);

  const [latestAi, setLatestAi] = useState(null);

  const [selectedHistoryAi, setSelectedHistoryAi] = useState(null);

  const [history, setHistory] = useState([]);

  const [mealPlanItems, setMealPlanItems] = useState([]);

  const [selectedMealPlanItemId, setSelectedMealPlanItemId] = useState("");

  const [receivedStatus, setReceivedStatus] = useState("YES");

  const [servedStatus, setServedStatus] = useState("YES");

  const [remarks, setRemarks] = useState("");

  const [dragActive, setDragActive] = useState(false);

  const [isSubmitting, setIsSubmitting] = useState(false);

  const [loadError, setLoadError] = useState("");

  const userId = getUserId();

  const loadData = () => {
    if (!userId) {
      setLoadError("No logged-in user found.");
      return;
    }
    Promise.all([getMealPlanItems(userId), getVerifications(userId)])
      .then(([mealData, verificationData]) => {
        setMealPlanItems(mealData.meal_plan_items || []);
        setHistory(
          (verificationData.verifications || []).map((v) => ({
            id: v.verification_id,
            date: v.date,
            meal: v.meal_name || (mealData.meal_plan_items || []).find((m) => m.meal_plan_item_id === v.meal_plan_item_id)?.meal_name || (v.meal_plan_item_id ? `Meal plan item #${v.meal_plan_item_id}` : `Legacy delivery #${v.delivery_id}`),
            image: photoUrl(v.photo),
            rating: `${v.received_status} / ${v.served_status}`,
            status: v.ai_status || statusFromVerification(v),
            aiScore: v.ai_score,
            ai: v.ai || null,
            remarks: v.remarks,
            mapUrl: v.map_url,
            latitude: v.latitude,
            longitude: v.longitude,
            distanceM: v.distance_m,
            flags: v.flags || [],
          }))
        );
      })
      .catch((err) => setLoadError(err.message));
  };

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!userId || !selectedMealPlanItemId) {
      setExpectedMealInfo(null);
      return;
    }
    getExpectedMeal(userId, { mealPlanItemId: selectedMealPlanItemId })
      .then((info) => setExpectedMealInfo(info))
      .catch(() => setExpectedMealInfo(null));
  }, [userId, selectedMealPlanItemId]);


  // ====================================================
  // NAVIGATION
  // ====================================================

  const navigate = (path) => {
    window.location.href = path;
  };


  // ====================================================
  // IMAGE UPLOAD
  // ====================================================

  const handleFile = (file) => {

    if (!file) return;

    if (!file.type.startsWith("image/")) {
      alert("Please upload a JPEG or PNG image.");
      return;
    }

    setSelectedImage(file);

    const preview = URL.createObjectURL(file);

    setImagePreview(preview);
    setMealScore("Pending analysis");
    setLatestAi(null);
  };


  const handleFileInput = (event) => {

    const file = event.target.files?.[0];

    handleFile(file);
  };


  const handleDrop = (event) => {

    event.preventDefault();

    setDragActive(false);

    const file = event.dataTransfer.files?.[0];

    handleFile(file);
  };


  const removeImage = (event) => {

    event.stopPropagation();

    if (imagePreview) {
      URL.revokeObjectURL(imagePreview);
    }

    setSelectedImage(null);

    setImagePreview(null);

    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };


  // ====================================================
  // SUBMIT
  // ====================================================

  const handleSubmit = async () => {

    if (!userId) {
      alert("No logged-in user found.");
      return;
    }

    if (!selectedMealPlanItemId) {
      alert("Please select a planned meal to verify.");
      return;
    }

    if (!selectedImage) {
      alert("Please upload a meal photo first.");
      return;
    }

    setIsSubmitting(true);

    try {
      const res = await submitMealVerification(userId, {
        mealPlanItemId: selectedMealPlanItemId,
        receivedStatus,
        servedStatus,
        remarks,
        photo: selectedImage,
      });

      if (res?.ai) {
        setLatestAi(res.ai);
        const total = res.ai?.score?.total;
        setMealScore(total != null ? `${Math.round(total)}/100` : (res.ai?.score?.status || "Saved"));
      }

      loadData();

      setSelectedImage(null);
      setImagePreview(null);
      setRemarks("");

      if (res?.ai?.available === false) {
        alert(`Saved, but the AI analysis could not run: ${res.ai.reason}`);
      } else {
        alert("Meal verification submitted successfully!");
      }
    } catch (err) {
      alert(err.message || "Failed to submit meal verification.");
    } finally {
      setIsSubmitting(false);
    }
  };


  // ====================================================
  // RENDER
  // ====================================================

  return (
    <div className="meal-page">


      {/* ==================================================
          SIDEBAR
      ================================================== */}

      <AppSidebar />


      {/* ==================================================
          MAIN
      ================================================== */}

      <main className="meal-main school-main">


        {/* ==================================================
            HEADER
        ================================================== */}

        <SchoolTopbar />


        {/* ==================================================
            CONTENT
        ================================================== */}

        <section className="meal-content school-content">


          {/* ==================================================
              TWO COLUMNS
          ================================================== */}

          <div className="meal-layout">


            {/* ==================================================
                LEFT CARD
            ================================================== */}

            <div className="meal-upload-card">

              <h2>
                Upload Daily Meal Photo
              </h2>

              <p className="meal-description">

                Upload the daily meal photo
                for AI-powered verification
                and nutrition analysis.

              </p>


              {/* UPLOAD BOX */}

              <div
                className={`meal-drop-zone ${
                  dragActive
                    ? "drag-active"
                    : ""
                } ${
                  imagePreview
                    ? "has-image"
                    : ""
                }`}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() =>
                  setDragActive(false)
                }
                onDrop={handleDrop}
                onClick={() =>
                  fileInputRef.current?.click()
                }
              >

                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/jpeg,image/png"
                  hidden
                  onChange={handleFileInput}
                />


                {imagePreview ? (

                  <div className="meal-image-preview">

                    <img
                      src={imagePreview}
                      alt="Uploaded meal"
                    />

                    <button
                      type="button"
                      className="meal-remove-image"
                      onClick={removeImage}
                    >
                      <X size={17} />
                    </button>

                    <div className="meal-change-overlay">

                      <Upload size={17} />

                      Click to change photo

                    </div>

                  </div>

                ) : (

                  <>

                    <Camera
                      className="meal-camera"
                      size={37}
                    />

                    <strong>
                      Drag & drop or click to
                      upload meal photo
                    </strong>

                    <span>
                      Photo must have location (geotag) — turn on
                      Location in your camera app. Screenshots and
                      WhatsApp-forwarded photos are rejected.
                    </span>

                  </>

                )}

              </div>


              {/* ==================================================
                  DELIVERY SELECTION
              ================================================== */}

              <div className="meal-score-section">

                <label>
                  Meal to Verify
                </label>

                <div className="meal-score-input">

                  <select
                    value={selectedMealPlanItemId}
                    onChange={(e) => setSelectedMealPlanItemId(e.target.value)}
                    style={{ border: "none", outline: "none", width: "100%", background: "transparent" }}
                  >
                    <option value="">Select a planned meal…</option>
                    {mealPlanItems.map((meal) => (
                      <option key={meal.meal_plan_item_id} value={meal.meal_plan_item_id}>
                        {(meal.meal_name || "Planned meal")}{meal.meal_type ? ` (${meal.meal_type})` : ""} — {meal.date || "Date not set"}
                      </option>
                    ))}
                  </select>

                </div>

                {loadError && (
                  <p style={{ color: "#c0392b", fontSize: 12, marginTop: 6 }}>{loadError}</p>
                )}

                {expectedMealInfo && <PlannedMealCard info={expectedMealInfo} />}

              </div>

              <div className="meal-score-section">

                <label>Received?</label>

                <div className="meal-score-input" style={{ gap: 12 }}>
                  <label>
                    <input
                      type="radio"
                      name="receivedStatus"
                      checked={receivedStatus === "YES"}
                      onChange={() => setReceivedStatus("YES")}
                    /> Yes
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="receivedStatus"
                      checked={receivedStatus === "NO"}
                      onChange={() => setReceivedStatus("NO")}
                    /> No
                  </label>
                </div>

              </div>

              <div className="meal-score-section">

                <label>Served?</label>

                <div className="meal-score-input" style={{ gap: 12 }}>
                  <label>
                    <input
                      type="radio"
                      name="servedStatus"
                      checked={servedStatus === "YES"}
                      onChange={() => setServedStatus("YES")}
                    /> Yes
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="servedStatus"
                      checked={servedStatus === "NO"}
                      onChange={() => setServedStatus("NO")}
                    /> No
                  </label>
                </div>

              </div>

              <div className="meal-score-section">

                <label>Remarks (optional)</label>

                <textarea
                  value={remarks}
                  onChange={(e) => setRemarks(e.target.value)}
                  placeholder="Any notes about this meal…"
                  style={{ width: "100%", minHeight: 60 }}
                />

              </div>


              {/* ==================================================
                  MEAL SCORE
              ================================================== */}

              <div className="meal-score-section">

                <label>
                  Meal Score (AI Generated)
                </label>

                <div className="meal-score-input">

                  <ShieldCheck size={17} />

                  <input
                    value={mealScore}
                    readOnly
                  />

                </div>

              </div>


              {/* ==================================================
                  NUTRITION & AI COMPARISON
              ================================================== */}

              {(latestAi?.nutrition_estimate || expectedMealInfo?.expected?.nutrition) && (
                <div className="nutrition-section">
                  <label>
                    {latestAi?.nutrition_estimate ? "Estimated Photo Nutrition" : "Planned Meal Nutrition (per student)"}
                  </label>
                  {(() => {
                    const nut = latestAi?.nutrition_estimate || expectedMealInfo?.expected?.nutrition || {};
                    return (
                      <div className="nutrition-grid">
                        <div className="nutrition-box">
                          <span>Calories</span>
                          <strong>{nut.calories != null ? `${Math.round(nut.calories)} kcal` : "—"}</strong>
                        </div>
                        <div className="nutrition-box">
                          <span>Protein</span>
                          <strong>{nut.protein != null ? `${nut.protein} g` : "—"}</strong>
                        </div>
                        <div className="nutrition-box">
                          <span>Iron</span>
                          <strong>{nut.iron != null ? `${nut.iron} mg` : "—"}</strong>
                        </div>
                        <div className="nutrition-box">
                          <span>Calcium</span>
                          <strong>{nut.calcium != null ? `${Math.round(nut.calcium)} mg` : "—"}</strong>
                        </div>
                      </div>
                    );
                  })()}
                </div>
              )}

              {latestAi && <MealAnalysisPanel ai={latestAi} />}


              {/* SUBMIT */}

              <button
                className="meal-submit"
                onClick={handleSubmit}
                disabled={isSubmitting}
              >

                {isSubmitting ? (
                  "Analyzing Meal..."
                ) : (
                  <>
                    <ShieldCheck size={16} />
                    Submit Meal Verification
                  </>
                )}

              </button>

            </div>


            {/* ==================================================
                RIGHT HISTORY
            ================================================== */}

            <div className="meal-history-card">

              <div className="meal-history-title">

                <div>

                  <h2>
                    Past Meal Verification History
                  </h2>

                  <p>
                    Previous meal verification records
                  </p>

                </div>

                <span className="meal-record-count">
                  {history.length}
                  <small>Records</small>
                </span>

              </div>


              <div className="meal-table-scroll">
                <div className="meal-table-inner">

                  {/* TABLE HEADER */}

                  <div className="meal-table-header">

                    <div>
                      <CalendarDays size={14} />
                      Date
                    </div>

                    <div>
                      Meal Name
                    </div>

                    <div>
                      Photo
                    </div>

                    <div>
                      Nutrition
                    </div>

                    <div>
                      Verification
                    </div>

                    <div />

                  </div>


                  {/* TABLE ROWS */}

                  <div className="meal-history-list">

                    {history.map((record) => (

                      <div
                        className="meal-history-row"
                        key={record.id}
                      >

                        <div>
                          {record.date}
                        </div>


                        <div className="meal-name">
                          {record.meal}
                        </div>


                        <div>

                          <PhotoThumb src={record.image} />

                          {record.mapUrl && record.latitude != null && record.longitude != null && (
                            <div className="meal-geo">
                              <a href={record.mapUrl} target="_blank" rel="noreferrer">
                                {Number(record.latitude).toFixed(5)}, {Number(record.longitude).toFixed(5)}
                              </a>
                              {record.distanceM != null && <> · {record.distanceM} m from school</>}
                              {record.flags.map((f) => (
                                <div key={f} className="meal-flag">{f}</div>
                              ))}
                            </div>
                          )}

                        </div>


                        <div className="nutrition-rating">
                          {record.rating}
                        </div>


                        <div>

                          {record.status === "Good" && (
                            <span className="status good">
                              <CheckCircle size={14} />
                              Good{record.aiScore != null ? ` (${Math.round(record.aiScore)})` : ""}
                            </span>
                          )}

                          {record.status === "Moderate" && (
                            <span className="status moderate">
                              <AlertTriangle size={14} />
                              Moderate{record.aiScore != null ? ` (${Math.round(record.aiScore)})` : ""}
                            </span>
                          )}

                          {(record.status === "Bad/Flagged" || record.status === "Flagged") && (
                            <span className="status bad">
                              <XCircle size={14} />
                              {record.status}{record.aiScore != null ? ` (${Math.round(record.aiScore)})` : ""}
                            </span>
                          )}

                          {!["Good", "Moderate", "Bad/Flagged", "Flagged"].includes(record.status) && (
                            <span className="status moderate">{record.status}</span>
                          )}

                        </div>

                        <div>
                          <button
                            type="button"
                            className="secondary-button analysis-btn"
                            onClick={async () => {
                              if (record.ai) {
                                setSelectedHistoryAi(record.ai);
                                return;
                              }
                              if (!record.image) {
                                setSelectedHistoryAi({
                                  available: false,
                                  reason: "This record has no photo, so it was never analysed.",
                                });
                                return;
                              }
                              try {
                                const detail = await getVerificationDetail(userId, record.id);
                                setSelectedHistoryAi(detail.ai || { available: false, reason: "No AI analysis stored for this verification." });
                              } catch (err) {
                                setSelectedHistoryAi({ available: false, reason: err.message });
                              }
                            }}
                          >
                            Analysis
                          </button>
                        </div>


                      </div>

                    ))}

                  </div>

                </div>
              </div>

              {selectedHistoryAi && (
                <div className="history-analysis">
                  <div className="history-analysis-head">
                    <strong>Selected Verification Analysis</strong>
                    <button type="button" onClick={() => setSelectedHistoryAi(null)}>Close</button>
                  </div>
                  <MealAnalysisPanel ai={selectedHistoryAi} />
                </div>
              )}

            </div>

          </div>


          {/* ==================================================
              FOOTER
          ================================================== */}

          <div className="meal-footer">

            <CalendarCheck size={18} />

            <span>
              Working Day
            </span>

            <strong>
              →
            </strong>

            <Utensils size={19} />

            <span>
              Meal Service
            </span>

          </div>

        </section>

      </main>

    </div>
  );
}

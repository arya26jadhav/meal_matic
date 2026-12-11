import { API_URL } from "./apiConfig";

// ============================================================
// Shared helpers
// ============================================================

export function getUserId() {
  const id = localStorage.getItem("user_id") || localStorage.getItem("userId");
  return id ? Number(id) : null;
}

// yyyy-mm-dd, in local time (not UTC, so it matches the user's "today")
export function formatDate(d = new Date()) {
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

async function requestJson(endpoint, options = {}) {
  const response = await fetch(`${API_URL}${endpoint}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  let result = {};
  try {
    result = await response.json();
  } catch {
    result = {};
  }

  if (!response.ok) {
    throw new Error(result.detail || "Something went wrong.");
  }

  return result;
}

// For endpoints that take multipart/form-data (file uploads) —
// never set Content-Type manually, the browser sets the boundary.
async function requestForm(endpoint, formData, method = "POST") {
  const response = await fetch(`${API_URL}${endpoint}`, {
    method,
    body: formData,
  });

  let result = {};
  try {
    result = await response.json();
  } catch {
    result = {};
  }

  if (!response.ok) {
    throw new Error(result.detail || "Something went wrong.");
  }

  return result;
}

// ============================================================
// Dashboard
// ============================================================

export function getDashboard(userId) {
  return requestJson(`/school/dashboard/${userId}`);
}

export function getSchoolProfile(userId) {
  return requestJson(`/school/profile/${userId}`);
}

// ============================================================
// Attendance
// ============================================================

export function getAttendance(userId) {
  return requestJson(`/school/attendance/${userId}`);
}

export function submitAttendance(userId, { date, classGrade, presentCount, photo }) {
  const formData = new FormData();
  formData.append("date", date);
  formData.append("class_grade", classGrade);
  formData.append("present_count", presentCount);
  if (photo) formData.append("photo", photo);
  return requestForm(`/school/attendance/${userId}`, formData);
}

export function extractAttendanceFromPhoto(userId, { date, classGrade, photo }) {
  const formData = new FormData();
  formData.append("date", date);
  if (classGrade) formData.append("class_grade", classGrade);
  formData.append("photo", photo);
  return requestForm(`/school/attendance/${userId}/extract`, formData);
}

// ============================================================
// Wastage
// ============================================================

export function getWastage(userId) {
  return requestJson(`/school/wastage/${userId}`);
}

export function submitWastage(userId, { date, prepared_quantity, served_quantity, leftover_quantity, reason }) {
  return requestJson(`/school/wastage/${userId}`, {
    method: "POST",
    body: JSON.stringify({ date, prepared_quantity, served_quantity, leftover_quantity, reason }),
  });
}

// ============================================================
// Calendar
// ============================================================

export function getCalendar(userId) {
  return requestJson(`/school/calendar/${userId}`);
}

export function saveCalendar(userId, days) {
  // days: [{ date: "yyyy-mm-dd", day_type: "WORKING" | "HOLIDAY" }]
  return requestJson(`/school/upload-calendar/${userId}`, {
    method: "POST",
    body: JSON.stringify({ days }),
  });
}

// ============================================================
// Enrollment
// ============================================================

export function getEnrollment(userId) {
  return requestJson(`/school/enrollment/${userId}`);
}

export function saveEnrollment(userId, rows) {
  // rows: [{ academic_year, class_grade, age_group, boys_count, girls_count }]
  return requestJson(`/school/enrollment/${userId}`, {
    method: "POST",
    body: JSON.stringify({ rows }),
  });
}

export function uploadEnrollmentExcel(userId, file) {
  const formData = new FormData();
  formData.append("file", file);
  return requestForm(`/school/upload-enrollment/${userId}`, formData);
}

// ============================================================
// Meal verification
// ============================================================

export function getExpectedMeal(userId, { mealPlanItemId, deliveryId } = {}) {
  const qs = new URLSearchParams();
  if (mealPlanItemId) qs.set("meal_plan_item_id", mealPlanItemId);
  if (deliveryId) qs.set("delivery_id", deliveryId);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson(`/school/expected-meal/${userId}${query}`);
}

export function getDeliveries(userId) {
  return requestJson(`/school/deliveries/${userId}`);
}

export function markDeliveryReceived(userId, deliveryId) {
  return requestJson(`/school/deliveries/${userId}/${deliveryId}/receive`, {
    method: "POST",
  });
}

export function getVerifications(userId) {
  return requestJson(`/school/verifications/${userId}`);
}

export function getVerificationDetail(userId, verificationId) {
  return requestJson(`/school/verification/${userId}/${verificationId}`);
}

export function submitMealVerification(userId, { mealPlanItemId, receivedStatus, servedStatus, remarks, photo }) {
  const formData = new FormData();
  formData.append("meal_plan_item_id", mealPlanItemId);
  formData.append("received_status", receivedStatus);
  formData.append("served_status", servedStatus);
  if (remarks) formData.append("remarks", remarks);
  formData.append("photo", photo);
  return requestForm(`/school/verify-meal/${userId}`, formData);
}

// ============================================================
// Meal feedback
// ============================================================

export function getMealPlanItems(userId) {
  return requestJson(`/school/meal-plan-items/${userId}`);
}

export function getMealFeedback(userId) {
  return requestJson(`/school/meal-feedback/${userId}`);
}

export function submitMealFeedback(userId, { meal_plan_item_id, taste_rating, quality_rating, quantity_rating, issues }) {
  return requestJson(`/school/meal-feedback/${userId}`, {
    method: "POST",
    body: JSON.stringify({ meal_plan_item_id, taste_rating, quality_rating, quantity_rating, issues }),
  });
}

// ============================================================
// Meal plan (suggested by the meal optimization engine)
// ============================================================

export function getMealPlan(userId, start, days = 7) {
  const qs = new URLSearchParams({ days: String(days) });
  if (start) qs.set("start", start);
  return requestJson(`/school/meal-plan/${userId}?${qs.toString()}`);
}

// ============================================================
// Wastage forecast (ML)
// ============================================================

export function getWastageForecast(userId, days = 7) {
  return requestJson(`/school/wastage-forecast/${userId}?days=${days}`);
}

// ============================================================
// Monthly report
// ============================================================

export function getMonthlyReport(userId, month) {
  // month: "YYYY-MM" (defaults to the current month on the server)
  const qs = month ? `?month=${encodeURIComponent(month)}` : "";
  return requestJson(`/school/monthly-report/${userId}${qs}`);
}


// Organization feedback: only organizations currently allocated to this school are returned.
export function getAllocatedOrganizationsForSchool(userId) {
  return requestJson(`/organization/school-user/${userId}/allocated-organizations`);
}

export function submitOrganizationFeedback(userId, payload) {
  return requestJson(`/organization/school-user/${userId}/organization-feedback`, {
    method: "POST", body: JSON.stringify(payload),
  });
}

// ============================================================
// Washroom photos (geotagged JPEGs only - the server rejects photos without GPS)
// ============================================================

export function getWashroomPhotos(userId) {
  return requestJson(`/school/washroom/${userId}`);
}

export function uploadWashroomPhoto(userId, { file, area, note }) {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("area", area);
  if (note) formData.append("note", note);
  return requestForm(`/school/washroom/${userId}`, formData);
}

export function deleteWashroomPhoto(userId, photoId) {
  return requestJson(`/school/washroom/${userId}/${photoId}`, { method: "DELETE" });
}

export const washroomImageUrl = (userId, photoId) => `${API_URL}/school/washroom/${userId}/${photoId}/image`;
export const washroomReportUrl = (userId) => `${API_URL}/school/washroom/${userId}/report`;

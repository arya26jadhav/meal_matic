import { API_URL } from "./apiConfig";
const BASE = `${API_URL}/government`;

const userId = () => localStorage.getItem("user_id") || localStorage.getItem("userId") || "";

const headers = () => {
  const token = localStorage.getItem("token");
  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    "X-User-Id": userId(),
  };
};

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, { headers: headers(), ...options });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed (${res.status})`);
  }
  return res.json();
}

// Expected: { completed: boolean, officerName, officialEmail, contactNumber,
//             department, administrativeLevel, jurisdiction }
export const getGovernmentProfile = () => request(`/profile/${userId()}`);

export const saveGovernmentProfile = (data) =>
  request(`/profile/${userId()}`, { method: "POST", body: JSON.stringify({ ...data, user_id: Number(userId()) }) });

// Expected: array of { id, code, name, type, location, schools, districts,
//   students, status, compliance, performance, onTimeDelivery,
//   nutritionCompliance, satisfaction, isDemo, phone, email, website, contactPerson,
//   activity: [{ text, time }] }
export const getOrganizations = () => request(`/organizations/${userId()}`);

// Expected: { stats: { totalSchools, schoolsGrowth, totalStudents, studentsTrend,
//   attendanceRate, attendanceTrend, mealsDelivered, mealsTrend,
//   nutritionCompliance, nutritionTrend, needingAttention, attentionTrend },
//   schools: [{ id, name, code, location, students, attendance, meals, nutrition, status, photoUrl? }] }
// meals is "Delivered" | "Pending" | "Delayed"; status is "Compliant" | "Needs Attention"
export const getSchools = () => request(`/schools/${userId()}`);

// Expected: one school row plus { schoolType, affiliatedTo, principal, phone, email,
//   mealsDeliveredCount, nutritionSummary, trends, compliance: [{ label, ok, status }],
//   alerts, activity, nutritionHistory, reports, performance }.
// `days` is one of 7, 30, or 90 and defaults to 30.
export const getSchool = (id, days = 30) =>
  request(`/schools/${userId()}/${id}?days=${days}`);

// Expected: the organization row plus { registrationNumber, state, districts: [],
//   address, coverage: [{ district, schools }], deliveries: [{ date, school, district,
//   meals, status, compliance }], activity: [{ text, time }] }
export const getOrganization = (id) => request(`/organizations/${userId()}/${id}`);

// { State: [names], District: [names], Block: [names] } from administrative_unit
export const getJurisdictions = () => request("/jurisdictions");

// Link to a proof document an organization uploaded (opens/downloads the file).
export const organizationDocumentUrl = (orgId, documentId) =>
  `${BASE}/organizations/${userId()}/${orgId}/documents/${documentId}/download`;

// Washroom photos a school uploaded (shown on the school detail page).
export const washroomImageUrl = (schoolId, photoId) => `${BASE}/schools/${userId()}/${schoolId}/washroom/${photoId}/image`;
export const washroomReportUrl = (schoolId) => `${BASE}/schools/${userId()}/${schoolId}/washroom/report`;

// Proof file (contract, FSSAI, photo ...) of one of an organization's food sources.
export const foodSourceProofUrl = (orgId, sourceId, proofId) =>
  `${BASE}/organizations/${userId()}/${orgId}/food-sources/${sourceId}/proofs/${proofId}/download`;

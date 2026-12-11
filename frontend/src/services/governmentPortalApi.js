// API client for the Government portal pages: School Allocation,
// Documents & Guidelines, Budget Allocation.
// Uses the same API_URL / user_id convention as apiService.js.
import { getUserId } from "./apiService";
import { API_URL } from "./apiConfig";

function uid() {
  const id = getUserId();
  if (!id) throw new Error("You are not logged in. Please log in again.");
  return id;
}

function qs(params = {}) {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "" && v !== "All") sp.append(k, v);
  });
  const s = sp.toString();
  return s ? `?${s}` : "";
}

async function request(path, { method = "GET", json, form } = {}) {
  const options = { method };
  if (json !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(json);
  } else if (form) {
    options.body = form; // browser sets the multipart boundary
  }

  let response;
  try {
    response = await fetch(`${API_URL}${path}`, options);
  } catch {
    throw new Error("Cannot reach the server. Please check your connection and try again.");
  }

  let result = {};
  try {
    result = await response.json();
  } catch {
    result = {};
  }

  if (!response.ok) {
    const detail = result.detail;
    if (Array.isArray(detail)) throw new Error(detail.map((d) => d.msg).join(", ") || "Invalid input.");
    throw new Error(detail || "Something went wrong.");
  }
  return result;
}

// ---------- shared ----------
export const getLocations = () => request(`/government/locations/${uid()}`);

// ---------- school allocation ----------
export const getOrganizations = ({ search, orgType, stateId, districtId } = {}) =>
  request(`/government/allocation/${uid()}/organizations${qs({ search, org_type: orgType, state_id: stateId, district_id: districtId })}`);

export const getAllocationSchools = ({ search, stateId, districtId } = {}) =>
  request(`/government/allocation/${uid()}/schools${qs({ search, state_id: stateId, district_id: districtId })}`);

// services: [{ category, details }] - what this organization serves at the schools
// (several organizations can share one school). Empty = full meal service.
export const allocateSchools = (organizationId, schoolIds, startDate, endDate, services = []) =>
  request(`/government/allocation/${uid()}/organizations/${organizationId}/allocate`, {
    method: "POST",
    json: { school_ids: schoolIds, start_date: startDate, end_date: endDate, services },
  });

// organizationId given -> remove only that organization from the school
export const removeAllocation = (schoolId, organizationId) =>
  request(`/government/allocation/${uid()}/schools/${schoolId}${qs({ organization_id: organizationId })}`, { method: "DELETE" });

export const getServiceCategories = () => request(`/government/allocation/${uid()}/service-categories`);

export const updateAssignmentServices = (assignmentId, services) =>
  request(`/government/allocation/${uid()}/assignments/${assignmentId}/services`, {
    method: "PUT",
    json: { services },
  });

export const getAllocationSummary = () => request(`/government/allocation/${uid()}/summary`);

// ---------- documents ----------
export const getDocuments = () => request(`/government/documents/${uid()}`);
export const uploadDocument = (formData) =>
  request(`/government/documents/${uid()}`, { method: "POST", form: formData });
export const deleteDocument = (id) =>
  request(`/government/documents/${uid()}/${id}`, { method: "DELETE" });
export const documentDownloadUrl = (id) => `${API_URL}/government/documents/${uid()}/${id}/download`;

// Nutrition norm CSVs: check first (saves nothing), then apply after approval
export const previewNormFile = (formData) =>
  request(`/government/documents/${uid()}/norms/preview`, { method: "POST", form: formData });
export const applyNormFile = (formData) =>
  request(`/government/documents/${uid()}/norms/apply`, { method: "POST", form: formData });

// ---------- budget ----------
export const getBudgetSchools = ({ districtId, fiscalYear } = {}) =>
  request(`/government/budget/${uid()}/schools${qs({ district_id: districtId, fiscal_year: fiscalYear })}`);

export const setDistrictTotal = ({ districtId, fiscalYear, totalAmount }) =>
  request(`/government/budget/${uid()}/district-total`, {
    method: "PUT",
    json: { district_id: districtId, fiscal_year: fiscalYear, total_amount: totalAmount },
  });

const budgetBody = ({ districtId, fiscalYear, allocations }) => ({
  district_id: districtId,
  fiscal_year: fiscalYear,
  allocations: allocations.map((a) => ({ school_id: a.schoolId, amount: a.amount })),
});

export const saveBudget = (args) =>
  request(`/government/budget/${uid()}/save`, { method: "POST", json: budgetBody(args) });

export const submitBudget = (args) =>
  request(`/government/budget/${uid()}/submit`, { method: "POST", json: budgetBody(args) });

import { getUserId } from "./apiService";
import { API_URL } from "./apiConfig";

async function request(endpoint, options = {}) {
  const response = await fetch(`${API_URL}${endpoint}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const text = await response.text();

  let data = {};

  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = {};
  }

  if (!response.ok) {
    throw new Error(
      data.detail || "Organization API request failed"
    );
  }

  return data;
}


// ============================================================
// ORGANIZATION ID / PROFILE
// ============================================================

export async function resolveOrganizationId() {
  const cached = localStorage.getItem("organization_id");

  if (cached) {
    return Number(cached);
  }

  const userId = getUserId();

  if (!userId) {
    throw new Error(
      "Please log in again. User ID is missing."
    );
  }

  // Backend shape: { profile_complete, organization: { organization_id, ... } | null }
  const data = await request(
    `/organization/profile/${userId}`
  );

  const id = data.organization?.organization_id;

  if (!id) {
    throw new Error(
      "Organization profile is not completed."
    );
  }

  localStorage.setItem(
    "organization_id",
    String(id)
  );

  return Number(id);
}


export async function getOrganizationProfile(
  userId = getUserId()
) {
  const data = await request(
    `/organization/profile/${userId}`
  );

  // Cache the organization id only when a profile exists,
  // and never keep a stale id from a previous account.
  if (data.organization?.organization_id) {
    localStorage.setItem(
      "organization_id",
      String(data.organization.organization_id)
    );
  } else {
    localStorage.removeItem("organization_id");
  }

  return data;
}


// POST /organization/complete-profile
// Saves the organization profile row in the database.
export async function completeOrganizationProfile(payload) {
  const data = await request(
    "/organization/complete-profile",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );

  if (data.organization_id) {
    localStorage.setItem(
      "organization_id",
      String(data.organization_id)
    );
  }

  return data;
}


export function getOrganizationDashboard(
  userId = getUserId()
) {
  return request(
    `/organization/dashboard/${userId}`
  );
}


// ============================================================
// SCHOOLS
// ============================================================

// Get schools already assigned to this organization
export async function getOrganizationSchools(orgId) {
  return request(
    `/organization/${orgId}/schools`
  );
}


// One allocated school: what this organization serves there, plus the other
// organizations serving the same school (other_providers).
export async function getOrganizationSchool(orgId, schoolId) {
  return request(`/organization/${orgId}/schools/${schoolId}`);
}


// Get all active schools available in the database
// Used by the "Add School" modal
export async function getAllSchools() {
  return request("/school/all");
}


// Assign an existing school to the organization
export function assignSchool(orgId, payload) {
  return request(
    `/organization/${orgId}/assign-school`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}


// End an existing school assignment
export function endSchoolAssignment(
  assignmentId,
  endDate
) {
  return request(
    `/organization/assignments/${assignmentId}/end?end_date=${encodeURIComponent(
      endDate
    )}`,
    {
      method: "PUT",
    }
  );
}


// ============================================================
// MEAL PLANNING
// ============================================================

// Get meal plans for all schools assigned
// to this organization
export async function getOrganizationMealPlans(orgId) {
  return request(
    `/organization/${orgId}/meal-plans`
  );
}


// ============================================================
// SCHOOL PERFORMANCE
// ============================================================

export function getSchoolPerformance(orgId) {
  return request(
    `/organization/${orgId}/feedback`
  );
}


export function submitSchoolPerformance(
  orgId,
  payload
) {
  return request(
    `/organization/${orgId}/feedback`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}


// ============================================================
// BUDGET
// ============================================================

export function getBudgets(
  orgId,
  schoolId
) {
  const query = schoolId
    ? `?school_id=${schoolId}`
    : "";

  return request(
    `/organization/${orgId}/budgets${query}`
  );
}


export function createBudget(
  orgId,
  payload
) {
  return request(
    `/organization/${orgId}/budgets`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}


export function updateBudget(
  orgId,
  budgetId,
  payload
) {
  return request(
    `/organization/${orgId}/budgets/${budgetId}`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}


export function deleteBudget(
  orgId,
  budgetId
) {
  return request(
    `/organization/${orgId}/budgets/${budgetId}`,
    {
      method: "DELETE",
    }
  );
}


export function getBudgetSummary(
  orgId,
  budgetId
) {
  return request(
    `/organization/${orgId}/budgets/${budgetId}/summary`
  );
}


// ============================================================
// INVENTORY
// ============================================================

export function getInventory(
  orgId,
  lowStockOnly = false
) {
  return request(
    `/organization/${orgId}/inventory?low_stock_only=${lowStockOnly}`
  );
}


export function getIngredients() {
  return request("/ingredients");
}


export function createInventoryItem(
  orgId,
  payload
) {
  return request(
    `/organization/${orgId}/inventory`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}


export function updateInventoryItem(
  orgId,
  inventoryId,
  payload
) {
  return request(
    `/organization/${orgId}/inventory/${inventoryId}`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}


export function deleteInventoryItem(orgId, inventoryId) {
  return request(
    `/organization/${orgId}/inventory/${inventoryId}`,
    { method: "DELETE" }
  );
}


export function getInventoryTransactions(
  orgId,
  inventoryId
) {
  return request(
    `/organization/${orgId}/inventory/${inventoryId}/transactions`
  );
}


// ============================================================
// KITCHENS
// ============================================================

export function getKitchens(orgId) {
  return request(
    `/organization/${orgId}/kitchens`
  );
}


export function createKitchen(
  orgId,
  payload
) {
  return request(
    `/organization/${orgId}/kitchens`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}


export function updateKitchen(
  orgId,
  kitchenId,
  payload
) {
  return request(
    `/organization/${orgId}/kitchens/${kitchenId}`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}


export function getKitchenCapacity(
  orgId,
  kitchenId
) {
  return request(
    `/organization/${orgId}/kitchens/${kitchenId}/capacity`
  );
}


export function addKitchenCapacity(
  orgId,
  kitchenId,
  payload
) {
  return request(
    `/organization/${orgId}/kitchens/${kitchenId}/capacity`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}


// ============================================================
// RECIPES / MEALS
// ============================================================

export function getRecipes(orgId) {
  return request(
    `/organization/${orgId}/meals`
  );
}


export function createRecipe(
  orgId,
  payload
) {
  return request(
    `/organization/${orgId}/meals`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}


export function deleteRecipe(
  orgId,
  mealId
) {
  return request(
    `/organization/${orgId}/meals/${mealId}`,
    {
      method: "DELETE",
    }
  );
}


export function getRecipeIngredients(
  orgId,
  mealId
) {
  return request(
    `/organization/${orgId}/meals/${mealId}/ingredients`
  );
}

export function getIngredientSubstitutes(orgId, ingredientId, limit = 5) {
  return request(
    `/organization/${orgId}/ingredients/${ingredientId}/substitutes?limit=${limit}`
  );
}

export function updateRecipeIngredient(orgId, mealId, mealIngredientId, payload) {
  return request(
    `/organization/${orgId}/meals/${mealId}/ingredients/${mealIngredientId}`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}


// ============================================================
// PROCUREMENT ORDERS
// ============================================================

export function getProcurementOrders(
  orgId,
  status
) {
  const query = status
    ? `?status=${encodeURIComponent(status)}`
    : "";

  return request(
    `/organization/${orgId}/procurement-orders${query}`
  );
}


export function createProcurementOrder(
  orgId,
  payload
) {
  return request(
    `/organization/${orgId}/procurement-orders`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}


export function updateProcurementOrder(
  orgId,
  orderId,
  payload
) {
  return request(
    `/organization/${orgId}/procurement-orders/${orderId}`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}


// ============================================================
// SUPPLIERS
// ============================================================

export function getSuppliers() {
  return request(
    "/supplier/profiles"
  );
}


export function createSupplier(payload) {
  return request(
    "/supplier/profile",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}


export function updateSupplier(
  id,
  payload
) {
  return request(
    `/supplier/profile/${id}`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}


export function deleteSupplier(id) {
  return request(
    `/supplier/profile/${id}`,
    {
      method: "DELETE",
    }
  );
}


// ============================================================
// DELIVERIES
// ============================================================

export function getDeliveries() {
  return request(
    "/supply-delivery/"
  );
}


export function getOrganizationDeliveries(
  orgId
) {
  return request(
    `/supply-delivery/organization/${orgId}`
  );
}

export function getOrganizationMealDeliveries(orgId) {
  const userId = getUserId();
  if (!userId) {
    throw new Error("Please log in again. User ID is missing.");
  }
  return request(
    `/supply-delivery/organization/${orgId}/meal-deliveries?user_id=${userId}`
  );
}

export function dispatchPlannedSchoolMeal(orgId, schoolId, plannedDate) {
  const userId = getUserId();
  if (!userId) {
    throw new Error("Please log in again. User ID is missing.");
  }
  return request(
    `/supply-delivery/organization/${orgId}/meal-deliveries/schools/${schoolId}/${plannedDate}/dispatch?user_id=${userId}`,
    {
      method: "POST",
    }
  );
}


export function updateDelivery(
  id,
  payload
) {
  return request(
    `/supply-delivery/${id}`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}


// ============================================================
// WASTAGE FORECAST (ML)
// ============================================================

export function getOrganizationWastageForecast(orgId, days = 7) {
  return request(
    `/organization/${orgId}/wastage-forecast?days=${days}`
  );
}


// ============================================================
// MEAL OPTIMIZER (Google OR-Tools)
// ============================================================

export function setMealPlanStatus(orgId, planId, status) {
  return request(`/organization/${orgId}/meal-plans/${planId}/status`, {
    method: "PUT",
    body: JSON.stringify({ status }),
  });
}

export function optimizeMealPlan(orgId, payload = {}) {
  return request(`/organization/${orgId}/meal-plans/optimize`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getNutritionNorms(orgId) {
  return request(`/organization/${orgId}/nutrition-norms`);
}

export function getOptimizerInputs(orgId, { startDate, days = 7, schoolIds } = {}) {
  const qs = new URLSearchParams({ days: String(days) });
  if (startDate) qs.set("start_date", startDate);
  if (schoolIds?.length) qs.set("school_ids", schoolIds.join(","));
  return request(`/organization/${orgId}/optimizer-inputs?${qs.toString()}`);
}


// School feedback submitted to this organization by its allocated schools.
export function getSchoolFeedback(organizationId) {
  return request(`/organization/${organizationId}/school-feedback`);
}


// ============================================================
// PROOF DOCUMENTS (FSSAI card, registration certificate, ...)
// ============================================================

export function getOrganizationDocuments(userId = getUserId()) {
  return request(`/organization/documents/${userId}`);
}

// multipart upload - do not set Content-Type, the browser adds the boundary
export async function uploadOrganizationDocument(fields, userId = getUserId()) {
  const form = new FormData();
  Object.entries(fields).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") form.append(k, v);
  });

  const response = await fetch(`${API_URL}/organization/documents/${userId}`, {
    method: "POST",
    body: form,
  });
  const text = await response.text();
  let data = {};
  try { data = text ? JSON.parse(text) : {}; } catch { data = {}; }
  if (!response.ok) {
    throw new Error(data.detail || "Could not upload the document.");
  }
  return data;
}

export function deleteOrganizationDocument(documentId, userId = getUserId()) {
  return request(`/organization/documents/${userId}/${documentId}`, { method: "DELETE" });
}

export function organizationDocumentUrl(documentId, userId = getUserId()) {
  return `${API_URL}/organization/documents/${userId}/${documentId}/download`;
}


// ============================================================
// FOOD SOURCES (who actually makes the food: cloud kitchen, home businesses ...)
// ============================================================

export function getFoodSources(userId = getUserId()) {
  return request(`/organization/food-sources/${userId}`);
}

export function createFoodSource(payload, userId = getUserId()) {
  return request(`/organization/food-sources/${userId}`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateFoodSource(sourceId, payload, userId = getUserId()) {
  return request(`/organization/food-sources/${userId}/${sourceId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function deleteFoodSource(sourceId, userId = getUserId()) {
  return request(`/organization/food-sources/${userId}/${sourceId}`, { method: "DELETE" });
}

// multipart upload - do not set Content-Type, the browser adds the boundary
export async function uploadFoodSourceProof(sourceId, fields, userId = getUserId()) {
  const form = new FormData();
  Object.entries(fields).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") form.append(k, v);
  });

  const response = await fetch(`${API_URL}/organization/food-sources/${userId}/${sourceId}/proofs`, {
    method: "POST",
    body: form,
  });
  const text = await response.text();
  let data = {};
  try { data = text ? JSON.parse(text) : {}; } catch { data = {}; }
  if (!response.ok) {
    throw new Error(data.detail || "Could not upload the file.");
  }
  return data;
}

export function deleteFoodSourceProof(sourceId, proofId, userId = getUserId()) {
  return request(`/organization/food-sources/${userId}/${sourceId}/proofs/${proofId}`, { method: "DELETE" });
}

export function foodSourceProofUrl(sourceId, proofId, userId = getUserId()) {
  return `${API_URL}/organization/food-sources/${userId}/${sourceId}/proofs/${proofId}/download`;
}

import { API_URL } from "./apiConfig";

async function request(endpoint, options = {}) {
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

// POST /auth/authenticate — handles both signup and login
export function authenticate(email, password) {
  return request("/auth/authenticate", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

// POST /auth/authenticate/verify-otp
export function verifyOtp(userId, otp) {
  return request("/auth/authenticate/verify-otp", {
    method: "POST",
    body: JSON.stringify({ user_id: userId, otp }),
  });
}

// POST /auth/complete-profile
export function completeProfile(userId, name, contact, role) {
  return request("/auth/complete-profile", {
    method: "POST",
    body: JSON.stringify({ user_id: userId, name, contact, role }),
  });
}
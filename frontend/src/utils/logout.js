// Clears the logged-in session. Callers then navigate to /login.
const SESSION_KEYS = ["user_id", "userId", "user_email", "organization_id", "token"];

export function clearSession() {
  SESSION_KEYS.forEach((k) => {
    try { localStorage.removeItem(k); } catch { /* storage unavailable */ }
  });
  try { sessionStorage.clear(); } catch { /* storage unavailable */ }
}

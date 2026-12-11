import { Navigate, Outlet } from "react-router-dom";
import { getUserId } from "../services/apiService";

// Every /government/* page needs a logged-in user.
export default function GovernmentGuard() {
  return getUserId() ? <Outlet /> : <Navigate to="/login" replace />;
}

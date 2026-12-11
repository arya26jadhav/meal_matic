import { Routes, Route, Navigate } from "react-router-dom";
// Auth
import Login from "./pages/Login";
import CreateAccount from "./pages/CreateAccount";
import OTPVerification from "./pages/OTPVerification";
import ChooseRole from "./pages/ChooseRole";
import CompleteProfile from "./pages/CompleteProfile";

// School portal
import SchoolGuard from "./components/SchoolGuard";
import SchoolHome from "./pages/SchoolHome";
import SchoolProfile from "./pages/schoolprofile";
import Enrollment from "./pages/Enrollment";
import Calendar from "./pages/Calendar";
import MealPlan from "./pages/MealPlan";
import Attendance from "./pages/Attendance";
import MealVerification from "./pages/mealverification";
import MealFeedback from "./pages/MealFeedback";
import OrganizationalFeedback from "./pages/OrganizationalFeedback";
import Wastage from "./pages/Wastage";
import WashroomPhotos from "./pages/WashroomPhotos";
import MonthlyReport from "./pages/MonthlyReport";

// Organization portal
import OrganizationGuard from "./components/organization/OrganizationGuard";
import OrganizationDashboard from "./pages/OrganizationDashboard";
import OrganizationProfile from "./pages/OrganizationProfile";
import OrganizationSchools from "./pages/OrganizationSchools";
import OrganizationDocuments from "./pages/OrganizationDocuments";
import MealPlanning from "./pages/MealPlanningpage";
import Inventory from "./pages/Inventory";

import Suppliers from "./pages/Suppliers";
import Kitchens from "./pages/Kitchens";
import OrganizationFoodSources from "./pages/OrganizationFoodSources";
import Recipes from "./pages/Recipes";
import Budget from "./pages/Budget";
import Deliveries from "./pages/Deliveries";
import Performance from "./pages/Performance";
import OrganizationForecast from "./pages/OrganizationForecast";
import OrganizationAttendanceForecast from "./pages/OrganizationAttendanceForecast";
import OrgReports from "./pages/Reports";
import ReceivedSchoolFeedback from "./pages/ReceivedSchoolFeedback";

// Government portal
import GovernmentGuard from "./components/GovernmentGuard";
import GovernmentDashboard from "./pages/GovernmentDashboard";
import GovernmentProfile from "./pages/GovernmentProfile";
import SchoolMonitoring from "./pages/SchoolMonitoring";
import SchoolDetail from "./pages/SchoolDetail";
import OrganizationMonitoring from "./pages/OrganizationMonitoring";
import OrganizationDetail from "./pages/OrganizationDetail";
import SchoolAllocation from "./pages/SchoolAllocation";
import BudgetAllocation from "./pages/BudgetAllocation";
import DocumentsGuidelines from "./pages/DocumentsGuidelines";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/login" replace />} />

      {/* Login / sign-up */}
      <Route path="/login" element={<Login />} />
      <Route path="/create-account" element={<CreateAccount />} />
      <Route path="/verify-otp" element={<OTPVerification />} />
      <Route path="/choose-role" element={<ChooseRole />} />
      <Route path="/complete-profile" element={<CompleteProfile />} />

      {/* School portal */}
      <Route element={<SchoolGuard />}>
        <Route path="/dashboard" element={<SchoolHome />} />
        <Route path="/school-profile" element={<SchoolProfile />} />
        <Route path="/enrollment" element={<Enrollment />} />
        <Route path="/calendar" element={<Calendar />} />
        <Route path="/meal-plan" element={<MealPlan />} />
        <Route path="/attendance" element={<Attendance />} />
        <Route path="/meal-verification" element={<MealVerification />} />
        <Route path="/feedback" element={<MealFeedback />} />
        <Route path="/organizational-feedback" element={<OrganizationalFeedback />} />
        <Route path="/wastage" element={<Wastage />} />
        <Route path="/washroom" element={<WashroomPhotos />} />
        <Route path="/reports" element={<MonthlyReport />} />
      </Route>

      {/* Organization portal */}
      <Route element={<OrganizationGuard />}>
        <Route path="/organization/dashboard" element={<OrganizationDashboard />} />
        <Route path="/organization/profile" element={<OrganizationProfile />} />
        <Route path="/organization/documents" element={<OrganizationDocuments />} />
        <Route path="/organization/schools" element={<OrganizationSchools />} />
        <Route path="/organization/meal-planning" element={<MealPlanning />} />
        <Route path="/organization/inventory" element={<Inventory />} />
        
        <Route path="/organization/suppliers" element={<Suppliers />} />
        <Route path="/organization/kitchens" element={<Kitchens />} />
        <Route path="/organization/food-sources" element={<OrganizationFoodSources />} />
        <Route path="/organization/recipes" element={<Recipes />} />
        <Route path="/organization/budget" element={<Budget />} />
        <Route path="/organization/deliveries" element={<Deliveries />} />
        <Route path="/organization/performance" element={<Performance />} />
        <Route path="/organization/wastage-forecast" element={<OrganizationForecast />} />
        <Route path="/organization/attendance-forecast" element={<OrganizationAttendanceForecast />} />
        <Route path="/organization/reports" element={<OrgReports />} />
        <Route path="/organization/school-feedback" element={<ReceivedSchoolFeedback />} />
      </Route>

      {/* Government portal */}
      <Route element={<GovernmentGuard />}>
        <Route path="/government/dashboard" element={<GovernmentDashboard />} />
        <Route path="/government/profile" element={<GovernmentProfile />} />
        <Route path="/government/schools" element={<SchoolMonitoring />} />
        <Route path="/government/schools/:id" element={<SchoolDetail />} />
        <Route path="/government/organizations" element={<OrganizationMonitoring />} />
        <Route path="/government/organizations/:id" element={<OrganizationDetail />} />
        <Route path="/government/school-allocation" element={<SchoolAllocation />} />
        <Route path="/government/budget-allocation" element={<BudgetAllocation />} />
        <Route path="/government/documents" element={<DocumentsGuidelines />} />
        <Route path="/government/school-monitoring" element={<Navigate to="/government/schools" replace />} />
        <Route path="/government/organization-monitoring" element={<Navigate to="/government/organizations" replace />} />
      </Route>

      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  );
}

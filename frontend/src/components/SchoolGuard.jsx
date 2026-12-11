import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { getSchoolProfile, getDashboard, getDeliveries, getVerifications, getUserId } from '../services/apiService';
import { buildActions } from '../utils/schoolActions';

// How often the live data (dashboard numbers, action items, bell count) is re-fetched.
const LIVE_REFRESH_MS = 60_000;

// Until the school profile is saved (status ACTIVE) only these are reachable:
//   /dashboard      -> shows the "complete profile" dashboard
//   /school-profile -> the profile form
const PROFILE_SETUP_PATHS = ['/dashboard', '/school-profile'];

const SchoolProfileContext = createContext(null);

// Safe to call anywhere: returns null when there is no <SchoolGuard> above.
export function useOptionalSchoolProfile() {
  return useContext(SchoolProfileContext);
}

export function useSchoolProfile() {
  const ctx = useContext(SchoolProfileContext);
  if (!ctx) throw new Error('useSchoolProfile must be used inside <SchoolGuard>');
  return ctx;
}

/**
 * Route wrapper for every school page.
 *
 *  - loads the school profile from the database once
 *  - profile NOT saved yet (no row, or only a DRAFT) -> /dashboard shows the complete-profile
 *    dashboard, /school-profile is the form, every other page redirects to /dashboard
 *  - profile saved (status ACTIVE)                   -> every school page is reachable
 */
export default function SchoolGuard() {
  const location = useLocation();
  const navigate = useNavigate();
  const userId = getUserId();

  const [status, setStatus] = useState('loading'); // loading | incomplete | complete | error
  const [school, setSchool] = useState(null);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    try {
      const data = await getSchoolProfile(userId);
      setSchool(data.school || null);
      setStatus(data.profile_complete ? 'complete' : 'incomplete');
      setError('');
      return data;
    } catch (err) {
      setError(err.message || 'Could not load the school profile.');
      setStatus('error');
      return null;
    }
  }, [userId]);

  useEffect(() => {
    if (userId) refresh();
  }, [userId, refresh]);

  // ---- live data: dashboard + actions required -------------------------
  const [dashboard, setDashboard] = useState(null);
  const [actions, setActions] = useState([]);
  const [liveLoading, setLiveLoading] = useState(true);
  const [liveError, setLiveError] = useState('');

  const reloadLive = useCallback(async () => {
    if (!userId) return;
    try {
      const [dash, deliveries, verifications] = await Promise.all([
        getDashboard(userId),
        getDeliveries(userId),
        getVerifications(userId).catch(() => null),
      ]);
      setDashboard(dash);
      setActions(buildActions(dash, deliveries, verifications));
      setLiveError('');
    } catch (err) {
      setLiveError(err.message || 'Could not load live updates.');
    } finally {
      setLiveLoading(false);
    }
  }, [userId]);

  // Only poll once the profile is saved (the dashboard endpoint needs it).
  useEffect(() => {
    if (status !== 'complete') {
      setLiveLoading(false);
      return undefined;
    }
    reloadLive();
    const timer = setInterval(reloadLive, LIVE_REFRESH_MS);
    const onFocus = () => reloadLive();
    window.addEventListener('focus', onFocus);
    return () => {
      clearInterval(timer);
      window.removeEventListener('focus', onFocus);
    };
  }, [status, reloadLive]);

  const value = useMemo(
    () => ({
      status,
      complete: status === 'complete',
      school,
      refresh,
      dashboard,
      actions,
      liveLoading,
      liveError,
      reloadLive,
    }),
    [status, school, refresh, dashboard, actions, liveLoading, liveError, reloadLive]
  );

  if (!userId) return <Navigate to="/login" replace />;

  if (status === 'loading') {
    return <div className="org-guard-message">Loading your school…</div>;
  }

  if (status === 'error') {
    return (
      <div className="org-guard-message">
        <p>{error}</p>
        <div className="org-guard-actions">
          <button className="primary-button" onClick={refresh}>Try again</button>
          <button className="primary-button" onClick={() => navigate('/login', { replace: true })}>
            Back to login
          </button>
        </div>
      </div>
    );
  }

  if (status === 'incomplete' && !PROFILE_SETUP_PATHS.includes(location.pathname)) {
    return <Navigate to="/dashboard" replace />;
  }

  return (
    <SchoolProfileContext.Provider value={value}>
      <Outlet />
    </SchoolProfileContext.Provider>
  );
}

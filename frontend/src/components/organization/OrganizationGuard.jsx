import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { getOrganizationProfile } from '../../services/organizationApi';
import { getUserId } from '../../services/apiService';

// While the organization profile is not saved yet, only these pages are reachable.
const PROFILE_SETUP_PATHS = ['/organization/dashboard', '/organization/profile'];

const OrganizationProfileContext = createContext(null);

export function useOrganizationProfile() {
  const ctx = useContext(OrganizationProfileContext);
  if (!ctx) {
    throw new Error('useOrganizationProfile must be used inside <OrganizationGuard>');
  }
  return ctx;
}

/**
 * Route wrapper for every /organization/* page.
 *
 *  - loads the organization profile from the database once
 *  - profile NOT saved yet  -> only Dashboard (onboarding view) and Profile (form) are reachable
 *  - profile saved          -> everything is reachable, Dashboard shows the personalized view
 */
export default function OrganizationGuard() {
  const location = useLocation();
  const navigate = useNavigate();
  const userId = getUserId();

  const [status, setStatus] = useState('loading'); // loading | incomplete | complete | error
  const [organization, setOrganization] = useState(null);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    try {
      const data = await getOrganizationProfile(userId);
      setOrganization(data.organization || null);
      setStatus(data.profile_complete ? 'complete' : 'incomplete');
      setError('');
      return data;
    } catch (err) {
      setError(err.message || 'Could not load the organization profile.');
      setStatus('error');
      return null;
    }
  }, [userId]);

  useEffect(() => {
    if (userId) refresh();
  }, [userId, refresh]);

  const value = useMemo(
    () => ({ status, complete: status === 'complete', organization, refresh }),
    [status, organization, refresh]
  );

  if (!userId) return <Navigate to="/login" replace />;

  if (status === 'loading') {
    return <div className="org-guard-message">Loading your organization…</div>;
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
    return <Navigate to="/organization/dashboard" replace />;
  }

  return (
    <OrganizationProfileContext.Provider value={value}>
      <Outlet />
    </OrganizationProfileContext.Provider>
  );
}

import { useCallback, useEffect, useMemo, useState } from 'react';
import { CalendarDays, RefreshCw, School as SchoolIcon, WalletCards } from 'lucide-react';
import OrganizationLayout from '../components/organization/OrganizationLayout';
import { getBudgets, getOrganizationSchools, resolveOrganizationId } from '../services/organizationApi';
import './Budget.css';

const money = value => `₹${Number(value || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;
const date = value => {
  if (!value) return '—';
  const d = new Date(`${String(value).slice(0, 10)}T00:00:00`);
  return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
};

export default function Budget() {
  const [rows, setRows] = useState([]);
  const [schools, setSchools] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [lastUpdated, setLastUpdated] = useState(null);

  const load = useCallback(async () => {
    setError('');
    try {
      const orgId = await resolveOrganizationId();
      const [budgetData, schoolData] = await Promise.all([
        getBudgets(orgId),
        getOrganizationSchools(orgId),
      ]);
      const assigned = Array.isArray(schoolData) ? schoolData : (schoolData?.schools || []);
      const activeSchoolIds = new Set(
        assigned
          .filter(s => !s.service_status || String(s.service_status).toLowerCase() === 'active')
          .map(s => Number(s.school_id))
      );
      const budgets = Array.isArray(budgetData) ? budgetData : (budgetData?.budgets || []);

      // The organization portal must show only government allocations for schools
      // currently assigned to this organization. Hide old/manual/non-government rows.
      const visible = budgets.filter(b =>
        activeSchoolIds.has(Number(b.school_id)) &&
        String(b.budget_type || '').toLowerCase() === 'government'
      );
      setSchools(assigned.filter(s => activeSchoolIds.has(Number(s.school_id))));
      setRows(visible);
      setLastUpdated(new Date());
    } catch (e) {
      setError(e?.message || 'Could not load government budget allocations.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const timer = window.setInterval(load, 60000);
    const onFocus = () => load();
    window.addEventListener('focus', onFocus);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener('focus', onFocus);
    };
  }, [load]);

  const schoolById = useMemo(() => new Map(schools.map(s => [Number(s.school_id), s])), [schools]);
  const total = rows.reduce((sum, b) => sum + Number(b.allocated_amount || 0), 0);
  const schoolCount = new Set(rows.map(b => Number(b.school_id))).size;

  return (
    <OrganizationLayout title="Budget" subtitle="Government-assigned school budgets">
      <main className="budget-page">
        <div className="budget-page-heading">
          <div>
            <h1>Allocated Budgets</h1>
            <p>Government allocations for schools currently assigned to your organization.</p>
          </div>
          <button className="budget-refresh" type="button" onClick={load} disabled={loading} aria-label="Refresh budgets">
            <RefreshCw size={17} className={loading ? 'budget-spin' : ''} /> Refresh
          </button>
        </div>

        {error && <div className="budget-error" role="alert">{error}</div>}

        <section className="budget-summary" aria-label="Budget summary">
          <article className="budget-summary-card">
            <span className="budget-icon"><WalletCards size={21} /></span>
            <p>Total government allocation</p>
            <strong>{money(total)}</strong>
            <small>For currently assigned schools only</small>
          </article>
          <article className="budget-summary-card">
            <span className="budget-icon"><WalletCards size={21} /></span>
            <p>Allocation records</p>
            <strong>{rows.length}</strong>
            <small>Submitted by the Government Portal</small>
          </article>
          <article className="budget-summary-card">
            <span className="budget-icon"><SchoolIcon size={21} /></span>
            <p>Schools funded</p>
            <strong>{schoolCount}</strong>
            <small>Assigned schools with a government budget</small>
          </article>
        </section>

        <section className="budget-table-card">
          <header className="budget-table-heading">
            <div><h2>Government Allocations</h2><p>Read-only · Managed by Government Portal</p></div>
          </header>
          <div className="budget-table-wrap">
            <table className="budget-table">
              <thead><tr><th>School</th><th>Budget period</th><th>Allocated amount</th><th>Type</th><th>Status</th></tr></thead>
              <tbody>
                {rows.map((b, index) => {
                  const school = schoolById.get(Number(b.school_id));
                  return <tr key={b.budget_id ?? `${b.school_id}-${b.budget_period_start}-${index}`}>
                    <td><div className="budget-school-cell"><span className="budget-school-icon"><SchoolIcon size={19} /></span><div><strong>{school?.school_name || `School #${b.school_id}`}</strong><small>{school?.udise_code ? `UDISE: ${school.udise_code}` : `School ID: ${b.school_id}`}</small></div></div></td>
                    <td><span className="budget-period"><CalendarDays size={16} />{date(b.budget_period_start)} – {date(b.budget_period_end)}</span></td>
                    <td className="budget-amount">{money(b.allocated_amount)}</td>
                    <td><span className="budget-type">Government</span></td>
                    <td><span className={`budget-status ${String(b.status || 'active').toLowerCase() === 'active' ? 'is-active' : ''}`}>{b.status || 'Active'}</span></td>
                  </tr>;
                })}
                {!loading && rows.length === 0 && <tr><td colSpan="5" className="budget-empty">{schools.length === 0 ? 'No active schools are assigned to this organization.' : 'No government budget has been allocated to your assigned schools yet.'}</td></tr>}
                {loading && rows.length === 0 && <tr><td colSpan="5" className="budget-empty">Loading government allocations…</td></tr>}
              </tbody>
            </table>
          </div>
          <footer className="budget-table-footer"><span>Only government allocations for your currently assigned schools are shown.</span><span>{lastUpdated ? `Updated ${lastUpdated.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}` : 'Waiting for data'} · Refreshes every 60 seconds</span></footer>
        </section>
      </main>
    </OrganizationLayout>
  );
}

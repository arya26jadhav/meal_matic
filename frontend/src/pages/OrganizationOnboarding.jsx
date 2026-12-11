import { useNavigate } from 'react-router-dom';
import { ArrowRight, Building2, CheckCircle2, Circle, Lock, Utensils, Package, WalletCards, Truck, Star } from 'lucide-react';
import OrganizationLayout from '../components/organization/OrganizationLayout';
import './Dashboard.css';
import './OrganizationOnboarding.css';

const STEPS = [
  { title: 'Create your account', detail: 'Email verified and role selected', done: true },
  { title: 'Complete organization profile', detail: 'Add your organization and contact details', done: false, current: true },
  { title: 'Start managing operations', detail: 'Your personalized dashboard unlocks after you save', done: false },
];

const LOCKED = [
  [Building2, 'Schools', 'Assign and monitor schools'],
  [Utensils, 'Meal Planning', 'Plan meals across schools'],
  [Package, 'Inventory', 'Track stock and expiry'],
  [WalletCards, 'Budget', 'Allocate school budgets'],
  [Truck, 'Deliveries', 'Follow supply deliveries'],
  [Star, 'Performance', 'Review school scores'],
];

/**
 * "Complete profile" dashboard — shown to an organization account
 * until its organization profile has been saved in the database.
 */
export default function OrganizationOnboarding() {
  const navigate = useNavigate();

  return (
    <OrganizationLayout title="Welcome to MealMatic" subtitle="Complete your profile">
      <main className="dashboard-page org-onboarding">
        <div className="hero">
          <div>
            <span>Welcome to MealMatic</span>
            <h1>Complete your organization profile</h1>
            <p>
              Tell us about your organization to unlock school management, meal planning,
              inventory and deliveries.
            </p>
            <button
              type="button"
              className="onboarding-cta"
              onClick={() => navigate('/organization/profile')}
            >
              Complete Profile <ArrowRight size={16} />
            </button>
          </div>
          <div className="hero-food">🍚 🥗</div>
        </div>

        <div className="onboarding-grid">
          <section className="card onboarding-steps">
            <div className="section-header">
              <div>
                <h2>Getting started</h2>
                <span>Two quick steps to set up your portal</span>
              </div>
            </div>
            <ol>
              {STEPS.map((s) => (
                <li key={s.title} className={s.done ? 'done' : s.current ? 'current' : ''}>
                  <span className="step-marker">
                    {s.done ? <CheckCircle2 size={20} /> : <Circle size={20} />}
                  </span>
                  <div>
                    <strong>{s.title}</strong>
                    <small>{s.detail}</small>
                  </div>
                </li>
              ))}
            </ol>
          </section>

          <section className="card onboarding-locked">
            <div className="section-header">
              <div>
                <h2>Unlocks after you complete your profile</h2>
                <span>These sections become available once your details are saved</span>
              </div>
            </div>
            <div className="locked-grid">
              {LOCKED.map(([Icon, name, desc]) => (
                <div className="locked-item" key={name}>
                  <div className="locked-icon"><Icon size={18} /></div>
                  <div>
                    <strong>{name}</strong>
                    <small>{desc}</small>
                  </div>
                  <Lock size={14} className="locked-lock" />
                </div>
              ))}
            </div>
          </section>
        </div>
      </main>
    </OrganizationLayout>
  );
}

import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { Activity, Building2, Utensils, Package, Truck, Star, LogOut, WalletCards, FileText, MessageSquare, Users, Lock, TrendingUp, CalendarCheck, ChefHat, ClipboardList, FileCheck, Store, ChevronDown, UserCircle } from 'lucide-react';
import { useOrganizationProfile } from './OrganizationGuard';
import '../../styles/organization/OrganizationLayout.css';
import '../../pages/Sidebar.css';
import AppSidebar from '../AppSidebar';
import '../../pages/Topbar.css';
import '../../styles/organization/orgTheme.css';
import '../../styles/organization/organization-menu.css';

// Organization Profile is not in the sidebar any more. It lives in the avatar menu.
const links = [
  ['/organization/dashboard','Dashboard',Activity],
  ['/organization/schools','Schools',Building2],
  ['/organization/meal-planning','Meal Planning',Utensils],
  ['/organization/recipes','Recipes',ClipboardList],
  ['/organization/kitchens','Kitchens',ChefHat],
  ['/organization/food-sources','Food Sources',Store],
  ['/organization/inventory','Inventory',Package],
  ['/organization/suppliers','Suppliers',Users],
  ['/organization/budget','Budget',WalletCards],
  ['/organization/deliveries','Deliveries',Truck],
  ['/organization/performance','Performance',Star],
  ['/organization/attendance-forecast','Attendance Forecast',CalendarCheck],
  ['/organization/wastage-forecast','Wastage Forecast',TrendingUp],
  ['/organization/reports','Reports',FileText],
  ['/organization/school-feedback','School Feedback',MessageSquare],
  ['/organization/documents','Documents',FileCheck],
];

// Reachable before the organization profile has been saved
const ALWAYS_OPEN = ['/organization/dashboard', '/organization/profile'];

export default function OrganizationLayout({ children, title = 'Organization Portal', subtitle }) {
  const navigate = useNavigate();
  const { organization: profile, complete } = useOrganizationProfile();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef(null);

  // Close the avatar menu on outside click or Escape
  useEffect(() => {
    if (!menuOpen) return undefined;
    const onDown = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) setMenuOpen(false);
    };
    const onKey = (e) => {
      if (e.key === 'Escape') setMenuOpen(false);
    };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [menuOpen]);

  const logout = () => {
    localStorage.removeItem('user_id');
    localStorage.removeItem('user_email');
    localStorage.removeItem('organization_id');
    navigate('/login');
  };

  const initials = (profile?.contact_person_name || profile?.organization_name || 'OR')
    .split(' ').map(x => x[0]).join('').slice(0,2).toUpperCase();

  return (
    <div className="organization-shell">
      <AppSidebar portal="Organization Portal">
        {links.map(([to,label,Icon]) => {
          const locked = !complete && !ALWAYS_OPEN.includes(to);
          if (locked) {
            return (
              <span key={to} className="edi-nav-item edi-nav-locked" title="Complete your organization profile to unlock">
                <Icon size={19}/><span>{label}</span><Lock size={13} className="edi-nav-lock"/>
              </span>
            );
          }
          return (
            <NavLink key={to} to={to} className={({isActive}) => isActive ? 'edi-nav-item active' : 'edi-nav-item'}>
              <Icon size={19}/><span>{label}</span>
            </NavLink>
          );
        })}

        {/* Logout sits at the bottom of the sidebar */}
        <button type="button" className="edi-nav-item org-sidebar-logout" onClick={logout}>
          <LogOut size={19}/><span>Log out</span>
        </button>
      </AppSidebar>

      <div className="organization-main">
        <header className="topbar">
          <div className="org-title">
            <Building2 size={27}/>
            <div><h2>{profile?.organization_name || title}</h2><span>{subtitle || title}</span></div>
          </div>
          <div className="topbar-right">
            <div>{new Date().toLocaleDateString('en-IN',{weekday:'short',day:'2-digit',month:'short',year:'numeric'})}<small>Live data</small></div>

            <div className="org-user-menu-wrap" ref={menuRef}>
              <button
                type="button"
                className="user org-user-trigger"
                onClick={() => setMenuOpen((o) => !o)}
                aria-haspopup="menu"
                aria-expanded={menuOpen}
              >
                <div className="avatar">{initials}</div>
                <div>
                  <strong>{profile?.contact_person_name || 'Organization Admin'}</strong>
                  <small>Organization Admin</small>
                </div>
                <ChevronDown size={16} className="org-user-caret" />
              </button>

              {menuOpen && (
                <div className="org-user-menu" role="menu">
                  <Link
                    role="menuitem"
                    to="/organization/profile"
                    className="org-user-menu-item"
                    onClick={() => setMenuOpen(false)}
                  >
                    <UserCircle size={17} />
                    {complete ? 'Organization Profile' : 'Complete Profile'}
                  </Link>
                </div>
              )}
            </div>
          </div>
        </header>
        <div className="organization-page-content">{children}</div>
      </div>
    </div>
  );
}

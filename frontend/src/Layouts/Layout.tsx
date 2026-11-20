import { useEffect, useMemo, useState, type ComponentType } from 'react';

import {
  Activity,
  BarChart3,
  Bell,
  BellRing,
  Camera,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  HeartPulse,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Radio,
  Settings as SettingsIcon,
  ShieldCheck,
  Sun,
  Users as UsersIcon,
  Video,
  X,
} from 'lucide-react';
import {
  Link,
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
} from 'react-router-dom';

import { useAuth } from '../auth/AuthContext';
import {
  useAlertNotifications,
  useWorkerHealth,
} from '../state/AlertContext';

type NavItem = {
  to: string;
  label: string;
  icon: ComponentType<{ size?: number }>;
  adminOnly?: boolean;
};

const navGroups: { label: string; items: NavItem[] }[] = [
  {
    label: 'Monitor',
    items: [
      { to: '/overview', label: 'Overview', icon: Activity },
      { to: '/live', label: 'Live Monitor', icon: Radio },
      { to: '/cameras', label: 'Cameras', icon: Camera },
      { to: '/events', label: 'Events', icon: Bell },
      { to: '/alerts', label: 'Alerts', icon: BellRing },
      { to: '/analytics', label: 'Analytics', icon: BarChart3 },
    ],
  },
  {
    label: 'Configuration',
    items: [
      { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
      { to: '/sessions', label: 'Sessions', icon: ClipboardList },
      { to: '/editor', label: 'Zone & Line Editor', icon: Video },
      { to: '/settings', label: 'Settings', icon: SettingsIcon },
    ],
  },
  {
    label: 'Administration',
    items: [
      {
        to: '/users',
        label: 'User management',
        icon: UsersIcon,
        adminOnly: true,
      },
      { to: '/system-health', label: 'System Health', icon: HeartPulse },
    ],
  },
];

function initials(value: string): string {
  const parts = value.trim().split(/[\s._-]+/).filter(Boolean);
  if (parts.length === 0) {
    return 'OP';
  }

  return (parts[0][0] + (parts[1]?.[0] ?? '')).toUpperCase();
}

function breadcrumbLabel(pathname: string): string {
  const known: Record<string, string> = {
    '/overview': 'Overview',
    '/dashboard': 'Dashboard',
    '/cameras': 'Cameras',
    '/events': 'Events',
    '/analytics': 'Analytics',
    '/alerts': 'Alerts',
    '/sessions': 'Sessions',
    '/live': 'Live Monitor',
    '/editor': 'Zone & Line Editor',
    '/settings': 'Settings',
    '/users': 'User management',
    '/system-health': 'System Health',
  };

  if (pathname.startsWith('/cameras/')) {
    return 'Camera Details';
  }

  if (pathname.startsWith('/events/')) {
    return 'Event Details';
  }

  return known[pathname] ?? 'Workspace';
}

export default function Layout() {
  const { logout, role, user } = useAuth();
  const { alerts } = useAlertNotifications();
  const { cameras: workers, onlineCount } = useWorkerHealth();
  const navigate = useNavigate();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(
    () => localStorage.getItem('visionops-sidebar') === 'collapsed',
  );
  const [mobileOpen, setMobileOpen] = useState(false);
  const [theme, setTheme] = useState<'dark' | 'light'>(
    () =>
      localStorage.getItem('visionops-theme') === 'light' ? 'light' : 'dark',
  );

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('visionops-theme', theme);
  }, [theme]);

  useEffect(() => {
    localStorage.setItem(
      'visionops-sidebar',
      collapsed ? 'collapsed' : 'expanded',
    );
  }, [collapsed]);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  const displayName = user?.username ?? (role ? `${role} user` : 'Operator');
  const userInitials = initials(user?.username ?? displayName);
  const groupItems = useMemo(
    () =>
      navGroups.map((group) => ({
        ...group,
        items: group.items.filter((item) => !item.adminOnly || role === 'admin'),
      })),
    [role],
  );
  const currentLabel = breadcrumbLabel(location.pathname);

  function handleLogout() {
    logout();
    navigate('/login', { replace: true });
  }

  return (
    <div className="app-shell">
      {mobileOpen && (
        <div
          className="mobile-backdrop is-visible"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      )}

      <aside
        className={`sidebar${collapsed ? ' is-collapsed' : ''}${mobileOpen ? ' is-mobile-open' : ''}`}
      >
        <div className="brand">
          <div className="brand-icon">
            <Video size={19} />
          </div>
          <div className="brand-text">
            <span className="brand-name">VisionOps</span>
            <span className="brand-sub">VIDEO INTELLIGENCE</span>
          </div>
        </div>

        <div className="sidebar-nav-scroll">
          {groupItems.map((group) => (
            <div className="sidebar-section" key={group.label}>
              <div className="sidebar-section-label">{group.label}</div>
              <nav className="side-nav" aria-label={group.label}>
                {group.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.to === '/cameras'}
                      className={({ isActive }) =>
                        `nav-item${isActive ? ' active' : ''}`
                      }
                      onClick={() => setMobileOpen(false)}
                      title={item.label}
                    >
                      <span className="nav-icon">
                        <Icon size={17} />
                      </span>
                      <span className="nav-label">{item.label}</span>
                      {item.to === '/alerts' && alerts.length > 0 && (
                        <span className="nav-badge">{alerts.length}</span>
                      )}
                    </NavLink>
                  );
                })}
              </nav>
            </div>
          ))}
        </div>

        <div className="sidebar-bottom">
          <div className="sidebar-user">
            <div className="topbar-avatar">{userInitials}</div>
            <div className="sidebar-user-text">
              <strong className="truncate">{displayName}</strong>
              <span>{role ?? 'viewer'}</span>
            </div>
          </div>

          <div className="sidebar-actions">
            <button
              type="button"
              className="side-action danger"
              onClick={handleLogout}
            >
              <LogOut size={16} />
              <span>Sign out</span>
            </button>
          </div>

          <button
            type="button"
            className="sidebar-toggle"
            onClick={() => setCollapsed((value) => !value)}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
            <span className="collapse-label">Collapse sidebar</span>
          </button>
        </div>
      </aside>

      <main className={`main-area${collapsed ? ' is-collapsed' : ''}`}>
        <header className="topbar">
          <div className="topbar-lead">
            <button
              type="button"
              className="icon-button menu-button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={18} />
            </button>

            <div className="breadcrumbs">
              <span>VisionOps</span>
              <span className="breadcrumb-sep">/</span>
              <strong>{currentLabel}</strong>
            </div>
          </div>

          <div className="topbar-actions">
            {workers.length > 0 && (
              <span
                className={`health-pill ${onlineCount > 0 ? 'online' : 'offline'}`}
                title="Worker heartbeat status"
              >
                <span
                  className={`dot ${onlineCount > 0 ? 'online' : 'offline'}`}
                />
                {onlineCount}/{workers.length} workers
              </span>
            )}

            <span className="role-badge">
              <ShieldCheck size={13} />
              {role ?? 'viewer'}
            </span>

            <Link
              to="/alerts"
              className="icon-button"
              aria-label={`Notifications${alerts.length ? `, ${alerts.length} active` : ''}`}
            >
              <Bell size={17} />
              {alerts.length > 0 && (
                <span className="notification-badge">
                  {alerts.length > 9 ? '9+' : alerts.length}
                </span>
              )}
            </Link>

            <button
              type="button"
              className="icon-button"
              onClick={() =>
                setTheme((value) => (value === 'dark' ? 'light' : 'dark'))
              }
              aria-label={
                theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'
              }
            >
              {theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}
            </button>

            <div className="topbar-avatar" title={user?.email ?? displayName}>
              {userInitials}
            </div>
          </div>
        </header>

        <div className="page-content">
          <Outlet />
        </div>
      </main>

      {mobileOpen && (
        <button
          type="button"
          className="icon-button mobile-close"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation"
        >
          <X size={18} />
        </button>
      )}
    </div>
  );
}

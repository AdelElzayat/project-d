import { useEffect, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';

import {
  Activity,
  BarChart3,
  Bell,
  BellRing,
  Camera,
  CircleHelp,
  HeartPulse,
  LayoutDashboard,
  LogOut,
  Moon,
  Radio,
  Settings as SettingsIcon,
  ShieldCheck,
  Sun,
  Users as UsersIcon,
  Video,
} from 'lucide-react';

import { useAuth } from '../auth/AuthContext';
import { useWorkerHealth } from '../state/AlertContext';

export default function Layout() {
  const { logout, role } = useAuth();
  const { cameras: workers, onlineCount } = useWorkerHealth();
  const navigate = useNavigate();
  const [darkMode, setDarkMode] = useState(false);

  useEffect(() => {
    if (darkMode) {
      document.documentElement.classList.add('dark');
    } else {
      document.documentElement.classList.remove('dark');
    }
  }, [darkMode]);

  function handleLogout() {
    logout();
    navigate('/login', { replace: true });
  }

  function toggleDarkMode() {
    setDarkMode((prev) => !prev);
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <Video size={21} />
          </div>

          <div>
            <strong>VisionOps</strong>
            <span>VIDEO INTELLIGENCE</span>
          </div>
        </div>

        <div className="workspace-label">WORKSPACE</div>

        <nav className="side-nav">
          <NavLink to="/overview">
            <Activity size={18} />
            Overview
          </NavLink>

          <NavLink to="/dashboard">
            <LayoutDashboard size={18} />
            Dashboard
          </NavLink>

          <NavLink to="/cameras">
            <Camera size={18} />
            Cameras
          </NavLink>

          <NavLink to="/events">
            <Bell size={18} />
            Events
          </NavLink>

          <NavLink to="/alerts">
            <BellRing size={18} />
            Alerts
          </NavLink>

          <NavLink to="/analytics">
            <BarChart3 size={18} />
            Analytics
          </NavLink>

          <NavLink to="/system-health">
            <HeartPulse size={18} />
            System Health
          </NavLink>

          <NavLink to="/editor">
            <Activity size={18} />
            Zone &amp; Line Editor
          </NavLink>

          <NavLink to="/settings">
            <SettingsIcon size={18} />
            Settings
          </NavLink>

          {role === 'admin' && (
            <NavLink to="/users">
              <UsersIcon size={18} />
              User management
            </NavLink>
          )}
        </nav>

        <div className="workspace-label">LIVE</div>

        <nav className="side-nav">
          <NavLink to="/live">
            <Radio size={18} />
            Live Monitor
          </NavLink>
        </nav>

        <div className="sidebar-bottom">
          <div className="secure-note">
            <ShieldCheck size={17} />

            <span>
              <b>Protected workspace</b>
              <small>Your session is active</small>
            </span>
          </div>

          <button
            className="logout-button"
            onClick={handleLogout}
          >
            <LogOut size={17} />
            Sign out
          </button>

          <div className="sidebar-foot">
            <CircleHelp size={15} />
            VisionOps workspace
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div>
            <span className="topbar-eyebrow">
              VIDEO INTELLIGENCE
            </span>
            <strong>Monitoring workspace</strong>
          </div>

          <div className="topbar-right">
            {workers.length > 0 && (
              <span
                className={`worker-health ${onlineCount > 0 ? 'online' : 'offline'}`}
                title="Worker heartbeat status"
              >
                <i />
                {onlineCount}/{workers.length} workers
              </span>
            )}

            <span className="status-dot" />
            Demo environment

            <button
              className="theme-toggle"
              onClick={toggleDarkMode}
              aria-label={darkMode ? 'Switch to light mode' : 'Switch to dark mode'}
            >
              {darkMode ? <Sun size={16} /> : <Moon size={16} />}
            </button>

            {role && <span className="role-badge">{role}</span>}

            <div className="avatar">AH</div>
          </div>
        </header>

        <div className="page-content">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
import { NavLink, Outlet, useNavigate } from 'react-router-dom';

import {
  Activity,
  Camera,
  CircleHelp,
  LayoutDashboard,
  LogOut,
  ShieldCheck,
  Video,
} from 'lucide-react';

import { useAuth } from '../auth/AuthContext';

export default function Layout() {
  const { logout } = useAuth();
  const navigate = useNavigate();

  function handleLogout() {
    logout();
    navigate('/login', { replace: true });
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
          <NavLink to="/dashboard">
            <LayoutDashboard size={18} />
            Dashboard
          </NavLink>

          <NavLink to="/cameras">
            <Camera size={18} />
            Cameras
          </NavLink>

          <NavLink to="/editor">
            <Activity size={18} />
            Zone &amp; Line Editor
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
            Task 6 · Frontend
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div>
            <span className="topbar-eyebrow">
              PROJECT / TASK 06
            </span>
            <strong>Camera configuration</strong>
          </div>

          <div className="topbar-right">
            <span className="status-dot" />
            Demo environment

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
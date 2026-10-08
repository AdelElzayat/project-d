import { NavLink } from "react-router-dom";

function Sidebar() {
  return (
    <aside className="sidebar">
      <nav>
        <p className="sidebar-title">MAIN</p>

        <NavLink
          to="/dashboard"
          className={({ isActive }) =>
            isActive ? "nav-link active" : "nav-link"
          }
        >
          <span>▦</span>
          Dashboard
        </NavLink>

        <NavLink
          to="/cameras"
          className={({ isActive }) =>
            isActive ? "nav-link active" : "nav-link"
          }
        >
          <span>▣</span>
          Cameras
        </NavLink>

        <NavLink
          to="/events"
          className={({ isActive }) =>
            isActive ? "nav-link active" : "nav-link"
          }
        >
          <span>◈</span>
          Events
        </NavLink>

        <NavLink
          to="/alerts"
          className={({ isActive }) =>
            isActive ? "nav-link active" : "nav-link"
          }
        >
          <span>⚠</span>
          Alerts
        </NavLink>

        <NavLink
          to="/sessions"
          className={({ isActive }) =>
            isActive ? "nav-link active" : "nav-link"
          }
        >
          <span>◷</span>
          Sessions
        </NavLink>

        <p className="sidebar-title live-title">LIVE</p>

        <NavLink
          to="/live"
          className={({ isActive }) =>
            isActive ? "nav-link live-link active" : "nav-link live-link"
          }
        >
          <span className="live-dot"></span>
          Live Monitor
        </NavLink>
      </nav>
    </aside>
  );
}

export default Sidebar;
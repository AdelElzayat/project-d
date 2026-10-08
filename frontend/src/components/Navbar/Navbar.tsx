function Navbar() {
  return (
    <header className="navbar">
      <div className="navbar-brand">
        <div className="brand-icon">V</div>

        <div>
          <h1>Vision Monitor</h1>
          <span>Video Analytics Platform</span>
        </div>
      </div>

      <div className="navbar-status">
        <span className="status-dot"></span>
        System Online
      </div>
    </header>
  );
}

export default Navbar;
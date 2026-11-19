import { useState, type FormEvent } from 'react';

import {
  Navigate,
  useLocation,
  useNavigate,
} from 'react-router-dom';

import {
  ArrowRight,
  Eye,
  EyeOff,
  LockKeyhole,
  User,
  Video,
} from 'lucide-react';

import { useAuth } from '../auth/AuthContext';

export default function Login() {
  const { isAuthenticated, login } = useAuth();

  const navigate = useNavigate();
  const location = useLocation();

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    setIsSubmitting(true);

    try {
      const result = await login(username, password);

      if (!result.success) {
        setError(result.error);
        return;
      }

      const from = (
        location.state as {
          from?: { pathname?: string };
        } | null
      )?.from?.pathname;

      navigate(from || '/dashboard', { replace: true });
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="login-page">
      <section className="login-visual">
        <div className="visual-brand">
          <div className="brand-mark">
            <Video size={21} />
          </div>
          <strong>VisionOps</strong>
        </div>

        <div className="visual-content">
          <div className="visual-pill">
            <span className="status-dot" />
            VIDEO INTELLIGENCE PLATFORM
          </div>

          <h1>
            See your space.
            <br />
            <span>Understand every move.</span>
          </h1>

          <p>
            Configure camera sources, define monitoring
            zones, and prepare your video analytics workspace.
          </p>

          <div className="visual-preview">
            <div className="preview-top">
              <span>CAMERA 01 · NORTH ENTRANCE</span>
              <span>DEMO PREVIEW</span>
            </div>

            <div className="preview-scene">
              <div className="scene-building" />
              <div className="scene-person person-one" />
              <div className="scene-person person-two" />
              <div className="scene-zone">
                <span>ZONE A</span>
              </div>
              <div className="scene-line" />
            </div>

            <div className="preview-bottom">
              <span>Detection system ready</span>
              <span>1920 × 1080</span>
            </div>
          </div>
        </div>

        <div className="visual-footer">
          BUILT FOR CLARITY · DESIGNED FOR CONTROL
        </div>
      </section>

      <section className="login-form-side">
        <div className="mobile-brand">
          <div className="brand-mark">
            <Video size={20} />
          </div>
          <strong>VisionOps</strong>
        </div>

        <div className="login-card">
          <div className="login-icon">
            <LockKeyhole size={22} />
          </div>

          <div className="login-kicker">WELCOME BACK</div>

          <h2>Sign in to your workspace</h2>

          <p className="login-subtitle">
            Enter your credentials to continue to the dashboard.
          </p>

          <form onSubmit={submit}>
            <label htmlFor="username">Username</label>

            <div className="input-wrap">
              <User size={18} />

              <input
                id="username"
                type="text"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                placeholder="admin"
                autoComplete="username"
                required
              />
            </div>

            <div className="password-label">
              <label htmlFor="password">Password</label>
            </div>

            <div className="input-wrap">
              <LockKeyhole size={18} />

              <input
                id="password"
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(event) =>
                  setPassword(event.target.value)
                }
                placeholder="Enter your password"
                required
              />

              <button
                type="button"
                className="show-password"
                onClick={() =>
                  setShowPassword((value) => !value)
                }
                aria-label="Toggle password visibility"
              >
                {showPassword ? (
                  <EyeOff size={17} />
                ) : (
                  <Eye size={17} />
                )}
              </button>
            </div>

            {error && <p className="form-error">{error}</p>}

            <button
              className="primary-button login-submit"
              type="submit"
              disabled={isSubmitting}
            >
              {isSubmitting ? 'Signing in...' : 'Sign in'}
              <ArrowRight size={18} />
            </button>
          </form>

          <div className="demo-hint">
            <span className="hint-dot" />
            <span>
              <b>Seeded account</b>
              <small>
                Use the credentials created by the backend seed.
              </small>
            </span>
          </div>
        </div>

        <div className="login-legal">
          © 2026 VisionOps · Secure access portal
        </div>
      </section>
    </div>
  );
}
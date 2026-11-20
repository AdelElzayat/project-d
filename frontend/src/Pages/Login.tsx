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
    return <Navigate to="/overview" replace />;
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

      navigate(from || '/overview', { replace: true });
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="auth-page">
      <section className="auth-aside">
        <div className="auth-brand">
          <div className="brand-icon">
            <Video size={19} />
          </div>
          VisionOps
        </div>

        <div className="auth-content">
          <div className="auth-pill">
            <span className="dot online" />
            VIDEO INTELLIGENCE PLATFORM
          </div>

          <h1 className="auth-title">
            See your space.
            <br />
            <span>Understand every move.</span>
          </h1>

          <p className="auth-subtitle">
            Configure camera sources, define monitoring zones, and work from a
            single operational view of your video analytics workspace.
          </p>

          <div className="auth-preview">
            <div className="preview-head">
              <span>CAMERA 01 · NORTH ENTRANCE</span>
              <span>LIVE PREVIEW</span>
            </div>

            <div className="preview-body">
              <div className="preview-zone">
                <span>ZONE A</span>
              </div>
              <div className="preview-line" />
              <div className="preview-track track-one" />
              <div className="preview-track track-two" />
            </div>

            <div className="preview-foot">
              <span>Detection system ready</span>
              <span>1920 × 1080</span>
            </div>
          </div>
        </div>

        <div className="auth-note">BUILT FOR CLARITY · DESIGNED FOR CONTROL</div>
      </section>

      <section className="auth-form-side">
        <div className="auth-card">
          <div className="auth-icon">
            <LockKeyhole size={22} />
          </div>

          <div className="auth-kicker">WELCOME BACK</div>
          <h2>Sign in to your workspace</h2>
          <p className="auth-subtext">
            Enter your credentials to continue to the monitoring workspace.
          </p>

          <form onSubmit={submit}>
            <div className="auth-field">
              <label htmlFor="username">Username</label>
              <div className="input-wrap">
                <User size={18} />
                <input
                  id="username"
                  className="input"
                  type="text"
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  placeholder="admin"
                  autoComplete="username"
                  required
                />
              </div>
            </div>

            <div className="auth-field">
              <label htmlFor="password">Password</label>
              <div className="input-wrap">
                <LockKeyhole size={18} />
                <input
                  id="password"
                  className="input"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder="Enter your password"
                  autoComplete="current-password"
                  required
                />
                <button
                  type="button"
                  className="auth-password-toggle"
                  onClick={() => setShowPassword((value) => !value)}
                  aria-label="Toggle password visibility"
                >
                  {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
                </button>
              </div>
            </div>

            {error && <p className="form-error">{error}</p>}

            <button
              className="button primary auth-submit"
              type="submit"
              disabled={isSubmitting}
            >
              {isSubmitting ? 'Signing in...' : 'Sign in'}
              <ArrowRight size={18} />
            </button>
          </form>

          <div className="auth-hint">
            <span className="dot online" />
            <div>
              <strong>Secure access</strong>
              <span>Use the credentials created by the backend seed.</span>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}

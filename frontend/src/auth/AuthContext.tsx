import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';

import {
  clearTokens,
  fetchCurrentUser,
  hasSession,
  login as apiLogin,
  logout as apiLogout,
  NetworkError,
  onUnauthorized,
  storeTokens,
  type CurrentUser,
} from '../Services/api';

export type LoginResult =
  | { success: true }
  | { success: false; error: string };

type AuthContextType = {
  isAuthenticated: boolean;
  role: string | null;
  user: CurrentUser | null;
  login: (username: string, password: string) => Promise<LoginResult>;
  logout: () => void;
};

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [isAuthenticated, setIsAuthenticated] = useState(
    () =>
      localStorage.getItem('visionops-auth') === 'true' &&
      hasSession(),
  );
  const [role, setRole] = useState<string | null>(null);
  const [user, setUser] = useState<CurrentUser | null>(null);

  useEffect(
    () =>
      onUnauthorized(() => {
        localStorage.removeItem('visionops-auth');
        setRole(null);
        setUser(null);
        setIsAuthenticated(false);
      }),
    [],
  );

  useEffect(() => {
    if (!isAuthenticated) {
      setRole(null);
      setUser(null);
      return;
    }

    let cancelled = false;

    fetchCurrentUser()
      .then((currentUser) => {
        if (!cancelled) {
          setUser(currentUser);
          setRole(currentUser.role);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setRole(null);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [isAuthenticated]);

  async function login(username: string, password: string): Promise<LoginResult> {
    if (!username.trim() || !password.trim()) {
      return {
        success: false,
        error: 'Enter both your username and password.',
      };
    }

    try {
      const tokens = await apiLogin(username.trim(), password);
      storeTokens(tokens);
      localStorage.setItem('visionops-auth', 'true');
      setIsAuthenticated(true);
      return { success: true };
    } catch (error) {
      if (error instanceof NetworkError) {
        return { success: false, error: error.message };
      }

      return {
        success: false,
        error:
          error instanceof Error
            ? error.message
            : 'Login failed. Please try again.',
      };
    }
  }

  function logout() {
    void apiLogout();
    clearTokens();
    localStorage.removeItem('visionops-auth');
    setRole(null);
    setUser(null);
    setIsAuthenticated(false);
  }

  return (
    <AuthContext.Provider
      value={{ isAuthenticated, role, user, login, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error(
      'useAuth must be used inside AuthProvider',
    );
  }

  return context;
}

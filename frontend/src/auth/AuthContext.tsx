import {
  createContext,
  useContext,
  useState,
  type ReactNode,
} from 'react';

type AuthContextType = {
  isAuthenticated: boolean;
  login: (email: string, password: string) => boolean;
  logout: () => void;
};

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [isAuthenticated, setIsAuthenticated] = useState(
    () => localStorage.getItem('visionops-auth') === 'true',
  );

  function login(email: string, password: string) {
    if (!email.trim() || !password.trim()) return false;

    // Demo only: replace with the real backend login API.
    localStorage.setItem('visionops-auth', 'true');
    setIsAuthenticated(true);

    return true;
  }

  function logout() {
    localStorage.removeItem('visionops-auth');
    setIsAuthenticated(false);
  }

  return (
    <AuthContext.Provider
      value={{ isAuthenticated, login, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error('useAuth must be used inside AuthProvider');
  }

  return context;
}
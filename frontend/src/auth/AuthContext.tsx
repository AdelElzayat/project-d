import {
  createContext,
  useContext,
  useState,
  type ReactNode,
} from 'react';

import { login } from '../Services/api';

type AuthContextType = {
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<boolean>;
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

  async function login(email: string, password: string) {
    if (!email.trim() || !password.trim()) return false;

    try {
      const result = await login(email, password);
      localStorage.setItem('visionops-auth', 'true');
      localStorage.setItem('visionops-auth-token', result.access_token);
      setIsAuthenticated(true);
      return true;
    } catch {
      return false;
    }
  }

  function logout() {
    localStorage.removeItem('visionops-auth');
    localStorage.removeItem('visionops-auth-token');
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
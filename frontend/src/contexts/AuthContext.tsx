import { createContext, useContext, useState, useEffect, type ReactNode } from 'react';
import axios from 'axios';
import api, { UNAUTHORIZED_EVENT } from '../api/client';

interface AuthContextType {
  isAuthenticated: boolean;
  isLoading: boolean;
  /** Returns null on success, or a message to show. */
  login: (password: string) => Promise<string | null>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | null>(null);

// The session lives in an HttpOnly cookie that scripts can't read.
export function AuthProvider({ children }: { children: ReactNode }) {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    // Older versions kept a token here
    localStorage.removeItem('listabob_auth');

    api.get<{ authenticated: boolean }>('/auth/session')
      .then(({ data }) => setIsAuthenticated(data.authenticated === true))
      .catch(() => setIsAuthenticated(false))
      .finally(() => setIsLoading(false));

    const handleUnauthorized = () => setIsAuthenticated(false);
    window.addEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
  }, []);

  const login = async (password: string): Promise<string | null> => {
    try {
      await api.post('/auth/login', { password });
      setIsAuthenticated(true);
      return null;
    } catch (error) {
      if (axios.isAxiosError(error) && error.response) {
        return error.response.data?.detail || 'Sign in failed';
      }
      return 'Could not reach the server';
    }
  };

  const logout = async () => {
    try {
      await api.post('/auth/logout');
    } finally {
      setIsAuthenticated(false);
    }
  };

  return (
    <AuthContext.Provider value={{ isAuthenticated, isLoading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}

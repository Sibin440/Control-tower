import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import {
  registerUnauthorizedHandler,
  setAuthToken,
  TOKEN_STORAGE_KEY,
  USER_STORAGE_KEY,
} from "../api/axiosClient";
import { authService } from "../api/authService";

export interface AuthUser {
  username: string;
  full_name: string;
  role: string;
  team: string;
  can_approve: boolean;
  is_admin: boolean;
}

interface AuthContextValue {
  user: AuthUser | null;
  token: string | null;
  isAuthenticated: boolean;
  loading: boolean;
  sessionMessage: string | null;
  login: (username: string, password: string) => Promise<AuthUser>;
  logout: (reason?: string) => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function loadInitialUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_STORAGE_KEY);
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() =>
    localStorage.getItem(TOKEN_STORAGE_KEY)
  );
  const [user, setUser] = useState<AuthUser | null>(loadInitialUser);
  const [loading, setLoading] = useState<boolean>(false);
  const [sessionMessage, setSessionMessage] = useState<string | null>(null);

  const logout = useCallback((reason?: string) => {
    setAuthToken(null);
    localStorage.removeItem(USER_STORAGE_KEY);
    setToken(null);
    setUser(null);
    if (reason) {
      setSessionMessage(reason);
    }
  }, []);

  useEffect(() => {
    registerUnauthorizedHandler(() => {
      logout("Your session expired or became unauthorized. Please sign in again.");
    });
  }, [logout]);

  useEffect(() => {
    if (!token) return;
    setAuthToken(token);
  }, [token]);

  const login = useCallback(async (username: string, password: string) => {
    setLoading(true);
    setSessionMessage(null);
    try {
      const res = await authService.login(username, password);
      const profile: AuthUser = {
        username: res.username,
        full_name: res.full_name,
        role: res.role,
        team: res.team,
        can_approve: res.can_approve,
        is_admin: Boolean(res.is_admin || res.role === "admin"),
      };
      localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(profile));
      setToken(res.token);
      setUser(profile);
      return profile;
    } finally {
      setLoading(false);
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: Boolean(token && user),
        loading,
        sessionMessage,
        login,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider");
  }
  return ctx;
}

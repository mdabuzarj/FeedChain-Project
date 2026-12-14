import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';
import * as api from '../api/client';
import type { Role, User } from '../api/client';

type AuthState = {
  user: User | null;
  loading: boolean;
  login: (role: Role) => Promise<void>;
  loginWithPassword: (email: string, password: string) => Promise<{ role: Role }>;
  register: (
    email: string,
    password: string,
    role: 'donor' | 'ngo',
    orgName?: string
  ) => Promise<api.RegisterResponse>;
  logout: () => void;
};

const AuthContext = createContext<AuthState | null>(null);

const TOKEN_KEY = 'feedchain_token';
const USER_KEY = 'feedchain_user';

function readStoredUser(): User | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUserState] = useState<User | null>(() =>
    localStorage.getItem(TOKEN_KEY) ? readStoredUser() : null
  );
  const [loading, setLoading] = useState(true);

  const setUser = useCallback((u: User | null) => {
    setUserState(u);
    if (u) localStorage.setItem(USER_KEY, JSON.stringify(u));
    else localStorage.removeItem(USER_KEY);
  }, []);

  const finishLogin = useCallback(
    (res: api.LoginResponse) => {
      localStorage.setItem(TOKEN_KEY, res.access_token);
      setUser({ user_id: res.user_id, role: res.role, verified: res.verified });
    },
    [setUser]
  );

  const login = useCallback(
    async (role: Role) => finishLogin(await api.auth.loginWithRole(role)),
    [finishLogin]
  );

  const loginWithPassword = useCallback(
    async (email: string, password: string) => {
      const res = await api.auth.loginWithPassword(email, password);
      finishLogin(res);
      return { role: res.role };
    },
    [finishLogin]
  );

  const register = useCallback(
    (email: string, password: string, role: 'donor' | 'ngo', orgName?: string) =>
      api.auth.register({ email, password, role, org_name: orgName || undefined }),
    []
  );

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY);
    setUser(null);
  }, [setUser]);

  // Re-validate any stored session against the server on load.
  useEffect(() => {
    if (!localStorage.getItem(TOKEN_KEY)) {
      setLoading(false);
      return;
    }
    api.auth
      .me()
      .then(setUser)
      .catch(() => {
        localStorage.removeItem(TOKEN_KEY);
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, [setUser]);

  useEffect(() => {
    const onUnauth = () => setUserState(null);
    window.addEventListener('feedchain_unauthorized', onUnauth);
    return () => window.removeEventListener('feedchain_unauthorized', onUnauth);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, loginWithPassword, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}

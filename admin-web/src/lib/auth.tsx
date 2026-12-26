import {
  createContext,
  useCallback,
  useContext,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api, registerUnauthorizedHandler } from "./api";

const TOKEN_STORAGE_KEY = "nivaran_officer_token";

function parseValidOfficerToken(token: string | null): { valid: boolean; name: string } {
  if (!token) return { valid: false, name: "District Duty Officer" };
  const parts = token.split(".");
  if (parts.length !== 3) return { valid: false, name: "District Duty Officer" };
  try {
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
    const payload = JSON.parse(atob(padded)) as {
      exp?: unknown;
      role?: unknown;
      name?: unknown;
    };
    if (typeof payload.exp !== "number" || payload.role !== "officer") {
      return { valid: false, name: "District Duty Officer" };
    }
    if (Date.now() >= (payload.exp - 60) * 1000) {
      return { valid: false, name: "District Duty Officer" };
    }
    const name =
      typeof payload.name === "string" && payload.name.trim()
        ? payload.name
        : "District Duty Officer";
    return { valid: true, name };
  } catch {
    return { valid: false, name: "District Duty Officer" };
  }
}

/** The desk's department from the login token. Null for the district supervisor, who sees every case. */
function readDepartmentId(token: string | null): string | null {
  try {
    const part = (token ?? "").split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const payload = JSON.parse(atob(part + "=".repeat((4 - (part.length % 4)) % 4))) as { department_id?: unknown };
    return typeof payload.department_id === "string" ? payload.department_id : null;
  } catch {
    return null;
  }
}

interface AuthState {
  token: string | null;
  sessionId: number;
  officerName: string;
  departmentId: string | null;
  loading: boolean;
  error: string | null;
  login: (passcode: string) => Promise<boolean>;
  signOut: () => void;
  getSessionId: () => number;
  isSessionCurrent: (sessionId: number) => boolean;
  getActiveToken: () => string | null;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [initial] = useState(() => {
    const stored = localStorage.getItem(TOKEN_STORAGE_KEY);
    const parsed = parseValidOfficerToken(stored);
    if (stored && !parsed.valid) {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
    return { token: parsed.valid ? stored : null, name: parsed.name };
  });

  // Synchronous session state ensures in-flight async continuations cannot write after 401/signOut.
  const sessionRef = useRef<{ id: number; token: string | null }>({
    id: initial.token ? 1 : 0,
    token: initial.token,
  });
  const [sessionId, setSessionId] = useState<number>(sessionRef.current.id);
  const [token, setToken] = useState<string | null>(initial.token);
  const [officerName, setOfficerName] = useState<string>(initial.name);
  const departmentId = useMemo(() => readDepartmentId(token), [token]);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const invalidateSessionSync = useCallback(() => {
    const nextId = sessionRef.current.id + 1;
    sessionRef.current = { id: nextId, token: null };
    setSessionId(nextId);
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }, []);

  const login = useCallback(async (passcode: string): Promise<boolean> => {
    setLoading(true);
    setError(null);
    invalidateSessionSync();
    const attemptId = sessionRef.current.id;
    try {
      const res = await api.loginOfficer(passcode);
      if (sessionRef.current.id !== attemptId) return false;
      const nextId = sessionRef.current.id + 1;
      sessionRef.current = {
        id: nextId,
        token: res.access_token,
      };
      localStorage.setItem(TOKEN_STORAGE_KEY, res.access_token);
      setSessionId(nextId);
      setToken(res.access_token);
      setOfficerName(res.display_name || "District Duty Officer");
      setLoading(false);
      return true;
    } catch (err) {
      if (sessionRef.current.id !== attemptId) return false;
      invalidateSessionSync();
      setToken(null);
      setError(err instanceof Error ? err.message : "Authentication failed");
      setLoading(false);
      return false;
    }
  }, [invalidateSessionSync]);

  const signOut = useCallback(() => {
    invalidateSessionSync();
    setToken(null);
    setError(null);
    setLoading(false);
  }, [invalidateSessionSync]);

  const getSessionId = useCallback(() => sessionRef.current.id, []);

  const isSessionCurrent = useCallback(
    (capturedSessionId: number) =>
      sessionRef.current.id === capturedSessionId && sessionRef.current.token !== null,
    []
  );

  const getActiveToken = useCallback(() => sessionRef.current.token, []);

  // Layout effect registers before child useEffects (loadCore/SSE) run on initial mount.
  useLayoutEffect(() => {
    return registerUnauthorizedHandler({
      onUnauthorized: (originSessionId: number) => {
        if (sessionRef.current.id !== originSessionId || sessionRef.current.token === null) {
          return;
        }
        invalidateSessionSync();
        setToken(null);
        setError("Officer session expired or was rejected. Please sign in again.");
        setLoading(false);
      },
      resolveSessionId: (requestToken: string | null) =>
        requestToken && sessionRef.current.token === requestToken
          ? sessionRef.current.id
          : -1,
    });
  }, [invalidateSessionSync]);

  return (
    <AuthContext.Provider
      value={{
        token,
        sessionId,
        officerName,
        departmentId,
        loading,
        error,
        login,
        signOut,
        getSessionId,
        isSessionCurrent,
        getActiveToken,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}

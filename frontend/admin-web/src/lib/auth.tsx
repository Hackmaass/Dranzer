import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api, registerUnauthorizedHandler, type Officer, type Role, type RoleChoice } from "./api";
import { GUIDED } from "./guided";

const STORAGE_KEY = GUIDED ? "takrarsathi_guided_session" : "takrarsathi_officer_session";
/** The guided demo lasts as long as its tab. */
const STORE = GUIDED ? sessionStorage : localStorage;

interface Session {
  /** A random number. Who it belongs to and what they may do is known only to the server. */
  token: string;
  officer: Officer;
  /** Kept while the head of the district looks at the page of another officer. */
  head?: { token: string; officer: Officer };
}

function readSession(): Session | null {
  try {
    const saved = JSON.parse(STORE.getItem(STORAGE_KEY) ?? "null") as Session | null;
    return saved?.token && Array.isArray(saved.officer?.may) ? saved : null;
  } catch {
    return null;
  }
}

function keepSession(session: Session | null) {
  localStorage.removeItem("nivaran_officer_token"); // The old sign-in with one passcode for everybody.
  if (session) STORE.setItem(STORAGE_KEY, JSON.stringify(session));
  else STORE.removeItem(STORAGE_KEY);
}

interface AuthState {
  token: string | null;
  officer: Officer | null;
  sessionId: number;
  loading: boolean;
  error: string | null;
  login: (username: string, password: string) => Promise<boolean>;
  /** One click for a role, on a developer's computer. */
  openRole: (choice: RoleChoice) => Promise<boolean>;
  /** The own page of the head of the district, while the page of another officer is open. */
  head: Session["head"] | null;
  /** The head of the district opens the page of any officer. ``null``: back to the own page. */
  openOffice: (office: { role: Role; place: string } | null) => Promise<boolean>;
  signOut: () => void;
  /** After the officer chose an own password. */
  passwordChosen: () => void;
  getSessionId: () => number;
  isSessionCurrent: (sessionId: number) => boolean;
  getActiveToken: () => string | null;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(readSession);
  // Known at once, so an answer that arrives after signing out cannot write anything.
  const current = useRef<{ id: number; token: string | null }>({ id: session ? 1 : 0, token: session?.token ?? null });
  const [sessionId, setSessionId] = useState(current.current.id);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const change = useCallback((next: Session | null) => {
    current.current = { id: current.current.id + 1, token: next?.token ?? null };
    keepSession(next);
    setSessionId(current.current.id);
    setSession(next);
  }, []);

  const begin = useCallback(
    async (ask: () => ReturnType<typeof api.signIn>): Promise<boolean> => {
      setLoading(true);
      setError(null);
      change(null);
      const attempt = current.current.id;
      try {
        const { access_token, officer } = await ask();
        if (current.current.id !== attempt) return false;
        change({ token: access_token, officer });
        return true;
      } catch (err) {
        if (current.current.id === attempt) setError(err instanceof Error ? err.message : "Signing in did not work.");
        return false;
      } finally {
        setLoading(false);
      }
    },
    [change]
  );
  const login = useCallback((username: string, password: string) => begin(() => api.signIn(username, password)), [begin]);
  const openRole = useCallback((choice: RoleChoice) => begin(() => api.openRole(choice)), [begin]);

  const signOut = useCallback(() => {
    const token = current.current.token;
    change(null);
    setError(null);
    if (token) void api.signOut(token).catch(() => {}); // The server also ends the session when its time is over.
  }, [change]);

  const openOffice = useCallback(
    async (office: { role: Role; place: string } | null): Promise<boolean> => {
      const own = session && (session.head ?? { token: session.token, officer: session.officer });
      if (!own) return false;
      const attempt = current.current.id;
      let next: Session = own;
      if (office) {
        const token = [own.token, office.role, office.place].filter(Boolean).join("~");
        try {
          next = { token, officer: await api.whoAmI(token), head: own };
        } catch {
          return false;
        }
      }
      if (current.current.id !== attempt) return false;
      window.location.hash = office ? "/queue" : "/overview"; // The open complaint may belong to somebody else.
      change(next);
      return true;
    },
    [change, session]
  );

  const showOfficer = useCallback((officer: Officer) => {
    setSession((before) => {
      if (!before) return before;
      const next = { ...before, officer };
      keepSession(next);
      return next;
    });
  }, []);

  const passwordChosen = useCallback(() => {
    if (session) showOfficer({ ...session.officer, must_change_password: false });
  }, [session, showOfficer]);

  const getSessionId = useCallback(() => current.current.id, []);
  const isSessionCurrent = useCallback(
    (id: number) => current.current.id === id && current.current.token !== null,
    []
  );
  const getActiveToken = useCallback(() => current.current.token, []);

  // Registered before the first page asks the server for anything.
  useLayoutEffect(
    () =>
      registerUnauthorizedHandler({
        onUnauthorized: (id: number) => {
          if (current.current.id !== id || current.current.token === null) return;
          const own = readSession()?.head;
          if (own && current.current.token.startsWith(`${own.token}~`)) return change(own); // Only this office is gone.
          change(null);
          setError("Your session has ended. Please sign in again.");
        },
        resolveSessionId: (token) => (token && current.current.token === token ? current.current.id : -1),
      }),
    [change]
  );

  // The role, the department or the name may have changed since the last visit.
  const token = session?.token ?? null;
  useEffect(() => {
    if (!token) return;
    let active = true;
    api
      .whoAmI(token)
      .then((officer) => active && showOfficer(officer))
      .catch(() => {}); // Without the internet the last known role stays; the server checks every request anyway.
    return () => {
      active = false;
    };
  }, [token, showOfficer]);

  return (
    <AuthContext.Provider
      value={{
        token,
        officer: session?.officer ?? null,
        sessionId,
        loading,
        error,
        login,
        openRole,
        head: session?.head ?? null,
        openOffice,
        signOut,
        passwordChosen,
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

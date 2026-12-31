import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import {
  ApiError,
  citizenApi,
  getDefaultApiBaseUrl,
  registerCitizenAuthBridge,
} from "../api/client";
import { forgetUnsent } from "../chat/outbox";
import { forgetAbout } from "../schemes/useAbout";
import { readSession, writeSession } from "./sessionStore";

/** "unverified": the person gave a number, but no code checked it. */
export type CitizenAuthMode = "registered" | "unverified" | "anonymous";

interface CitizenAuthContextValue {
  /** False until a saved session has been looked up. */
  ready: boolean;
  baseUrl: string;
  setBaseUrl: (url: string) => void;
  token: string | null;
  sessionId: number;
  authMode: CitizenAuthMode | null;
  citizenName: string;
  citizenPhone: string;
  otpPendingPhone: string | null;
  loading: boolean;
  error: unknown;
  clearError: () => void;
  /** Starts with a number: asks for a code, or signs in at once when the server cannot send codes. */
  start: (phone: string, name: string) => Promise<boolean>;
  verifyOtp: (phone: string, code: string, name?: string) => Promise<boolean>;
  signInAnonymous: () => Promise<boolean>;
  resetOtpFlow: () => void;
  signOut: () => void;
  getSessionId: () => number;
  isSessionCurrent: (capturedSessionId: number) => boolean;
  getActiveToken: () => string | null;
}

const CitizenAuthContext = createContext<CitizenAuthContextValue | null>(null);

export function CitizenAuthProvider({ children }: { children: React.ReactNode }) {
  const [baseUrl, setBaseUrl] = useState<string>(getDefaultApiBaseUrl());
  const sessionRef = useRef<{ id: number; token: string | null }>({
    id: 0,
    token: null,
  });
  const [sessionId, setSessionId] = useState<number>(0);
  const [token, setToken] = useState<string | null>(null);
  const [authMode, setAuthMode] = useState<CitizenAuthMode | null>(null);
  const [citizenName, setCitizenName] = useState("");
  const [citizenPhone, setCitizenPhone] = useState("");
  const [otpPendingPhone, setOtpPendingPhone] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    void readSession().then((saved) => {
      if (saved?.token && sessionRef.current.token === null) {
        const nextId = sessionRef.current.id + 1;
        sessionRef.current = { id: nextId, token: saved.token };
        setSessionId(nextId);
        if (__DEV__) setBaseUrl(saved.baseUrl); // The released app always uses its own address, also after an update.
        setToken(saved.token);
        setAuthMode(saved.authMode);
        setCitizenName(saved.name);
        setCitizenPhone(saved.phone);
      }
      setReady(true);
    });
  }, []);

  useEffect(() => {
    if (!ready) return;
    if (!token) {
      void forgetAbout();
      void forgetUnsent(); // What one person wrote is never sent, or shown, as the next one.
    }
    void writeSession(
      token && authMode ? { baseUrl, token, authMode, name: citizenName, phone: citizenPhone } : null
    );
  }, [ready, baseUrl, token, authMode, citizenName, citizenPhone]);

  const invalidateSessionSync = useCallback(() => {
    const nextId = sessionRef.current.id + 1;
    sessionRef.current = { id: nextId, token: null };
    setSessionId(nextId);
  }, []);

  const start = useCallback(
    async (phone: string, name: string): Promise<boolean> => {
      const cleanPhone = phone.trim();
      if (!cleanPhone) {
        setError(new ApiError("badPhone"));
        return false;
      }
      setLoading(true);
      setError(null);
      invalidateSessionSync();
      const attemptId = sessionRef.current.id;
      try {
        const res = await citizenApi.startCitizen(baseUrl, { phone: cleanPhone, name: name.trim() || undefined });
        if (sessionRef.current.id !== attemptId) return false;
        if (res.session) {
          const nextId = sessionRef.current.id + 1;
          sessionRef.current = { id: nextId, token: res.session.access_token };
          setSessionId(nextId);
          setToken(res.session.access_token);
          setAuthMode("unverified");
          setCitizenName(res.session.display_name);
          setCitizenPhone(cleanPhone);
        } else setOtpPendingPhone(cleanPhone);
        setLoading(false);
        return true;
      } catch (err) {
        if (sessionRef.current.id !== attemptId) return false;
        invalidateSessionSync();
        setError(err);
        setLoading(false);
        return false;
      }
    },
    [baseUrl, invalidateSessionSync]
  );

  const verifyOtp = useCallback(
    async (phone: string, code: string, name?: string): Promise<boolean> => {
      const cleanPhone = phone.trim();
      const cleanCode = code.trim();
      const cleanName = (name ?? "").trim();
      if (!cleanPhone || !cleanCode) {
        setError(new ApiError("wrongCode"));
        return false;
      }
      setLoading(true);
      setError(null);
      invalidateSessionSync();
      const attemptId = sessionRef.current.id;
      try {
        const res = await citizenApi.verifyCitizenOtp(baseUrl, {
          phone: cleanPhone,
          code: cleanCode,
          name: cleanName || undefined,
        });
        if (sessionRef.current.id !== attemptId) return false;
        const nextId = sessionRef.current.id + 1;
        sessionRef.current = { id: nextId, token: res.access_token };
        setSessionId(nextId);
        setToken(res.access_token);
        setAuthMode("registered");
        setCitizenName(res.display_name || cleanName || "Verified Citizen");
        setCitizenPhone(cleanPhone);
        setOtpPendingPhone(null);
        setLoading(false);
        return true;
      } catch (err) {
        if (sessionRef.current.id !== attemptId) return false;
        invalidateSessionSync();
        setToken(null);
        setAuthMode(null);
        setError(err);
        setLoading(false);
        return false;
      }
    },
    [baseUrl, invalidateSessionSync]
  );

  const signInAnonymous = useCallback(async (): Promise<boolean> => {
    setLoading(true);
    setError(null);
    setOtpPendingPhone(null);
    invalidateSessionSync();
    const attemptId = sessionRef.current.id;
    try {
      const res = await citizenApi.signInAnonymous(baseUrl);
      if (sessionRef.current.id !== attemptId) return false;
      const nextId = sessionRef.current.id + 1;
      sessionRef.current = { id: nextId, token: res.access_token };
      setSessionId(nextId);
      setToken(res.access_token);
      setAuthMode("anonymous");
      setCitizenName(res.display_name || "Anonymous Citizen");
      setCitizenPhone("");
      setLoading(false);
      return true;
    } catch (err) {
      if (sessionRef.current.id !== attemptId) return false;
      invalidateSessionSync();
      setToken(null);
      setAuthMode(null);
      setError(err);
      setLoading(false);
      return false;
    }
  }, [baseUrl, invalidateSessionSync]);

  const resetOtpFlow = useCallback(() => {
    invalidateSessionSync();
    setOtpPendingPhone(null);
    setError(null);
    setLoading(false);
  }, [invalidateSessionSync]);

  const signOut = useCallback(() => {
    invalidateSessionSync();
    setToken(null);
    setAuthMode(null);
    setCitizenName("");
    setCitizenPhone("");
    setOtpPendingPhone(null);
    setError(null);
    setLoading(false);
  }, [invalidateSessionSync]);

  const clearError = useCallback(() => setError(null), []);

  const getSessionId = useCallback(() => sessionRef.current.id, []);

  const isSessionCurrent = useCallback(
    (capturedSessionId: number) =>
      sessionRef.current.id === capturedSessionId && sessionRef.current.token !== null,
    []
  );

  const getActiveToken = useCallback(() => sessionRef.current.token, []);

  // Register synchronously before child effects issue authenticated requests.
  useLayoutEffect(() => {
    return registerCitizenAuthBridge({
      onUnauthorized: (originSessionId: number) => {
        if (
          sessionRef.current.id !== originSessionId ||
          sessionRef.current.token === null
        ) {
          return;
        }
        invalidateSessionSync();
        setToken(null);
        setAuthMode(null);
        setCitizenName("");
        setCitizenPhone("");
        setOtpPendingPhone(null);
        setError(new ApiError("session"));
        setLoading(false);
      },
      resolveSessionId: (requestToken: string | null) =>
        requestToken && sessionRef.current.token === requestToken
          ? sessionRef.current.id
          : -1,
    });
  }, [invalidateSessionSync]);

  return (
    <CitizenAuthContext.Provider
      value={{
        ready,
        baseUrl,
        setBaseUrl,
        token,
        sessionId,
        authMode,
        citizenName,
        citizenPhone,
        otpPendingPhone,
        loading,
        error,
        clearError,
        start,
        verifyOtp,
        signInAnonymous,
        resetOtpFlow,
        signOut,
        getSessionId,
        isSessionCurrent,
        getActiveToken,
      }}
    >
      {children}
    </CitizenAuthContext.Provider>
  );
}

export function useCitizenAuth(): CitizenAuthContextValue {
  const ctx = useContext(CitizenAuthContext);
  if (!ctx) {
    throw new Error("useCitizenAuth must be used inside CitizenAuthProvider");
  }
  return ctx;
}

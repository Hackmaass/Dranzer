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
  citizenApi,
  getDefaultApiBaseUrl,
  registerCitizenAuthBridge,
} from "../api/client";
import { readSession, writeSession } from "./sessionStore";

export type CitizenAuthMode = "registered" | "anonymous";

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
  statusMessage: string | null;
  loading: boolean;
  error: string | null;
  requestOtp: (phone: string) => Promise<boolean>;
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
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    void readSession().then((saved) => {
      if (saved?.token && sessionRef.current.token === null) {
        const nextId = sessionRef.current.id + 1;
        sessionRef.current = { id: nextId, token: saved.token };
        setSessionId(nextId);
        setBaseUrl(saved.baseUrl);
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
    void writeSession(
      token && authMode ? { baseUrl, token, authMode, name: citizenName, phone: citizenPhone } : null
    );
  }, [ready, baseUrl, token, authMode, citizenName, citizenPhone]);

  const invalidateSessionSync = useCallback(() => {
    const nextId = sessionRef.current.id + 1;
    sessionRef.current = { id: nextId, token: null };
    setSessionId(nextId);
  }, []);

  const requestOtp = useCallback(
    async (phone: string): Promise<boolean> => {
      const cleanPhone = phone.trim();
      if (!cleanPhone) {
        setError("Enter your mobile number in E.164 or 10-digit Indian format.");
        return false;
      }
      setLoading(true);
      setError(null);
      setStatusMessage(null);
      invalidateSessionSync();
      const attemptId = sessionRef.current.id;
      try {
        const res = await citizenApi.startCitizenOtp(baseUrl, { phone: cleanPhone });
        if (sessionRef.current.id !== attemptId) return false;
        setOtpPendingPhone(cleanPhone);
        setStatusMessage(res.message);
        setLoading(false);
        return true;
      } catch (err) {
        if (sessionRef.current.id !== attemptId) return false;
        invalidateSessionSync();
        setError(err instanceof Error ? err.message : "Failed to send OTP");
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
        setError("Phone number and verification code are required.");
        return false;
      }
      setLoading(true);
      setError(null);
      setStatusMessage(null);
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
        setError(err instanceof Error ? err.message : "Failed to verify OTP");
        setLoading(false);
        return false;
      }
    },
    [baseUrl, invalidateSessionSync]
  );

  const signInAnonymous = useCallback(async (): Promise<boolean> => {
    setLoading(true);
    setError(null);
    setStatusMessage(null);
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
      setError(err instanceof Error ? err.message : "Failed to start anonymous session");
      setLoading(false);
      return false;
    }
  }, [baseUrl, invalidateSessionSync]);

  const resetOtpFlow = useCallback(() => {
    invalidateSessionSync();
    setOtpPendingPhone(null);
    setStatusMessage(null);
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
    setStatusMessage(null);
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
        setStatusMessage(null);
        setError(
          "Your session expired or was rejected. Please verify your number or continue anonymously."
        );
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
        statusMessage,
        loading,
        error,
        requestOtp,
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

import * as SecureStore from "expo-secure-store";
import { useCallback, useEffect, useRef, useState } from "react";
import { Platform } from "react-native";
import type { SchemeAbout } from "../api/client";
import { browserStore } from "../context/sessionStore";
import { GUIDED } from "../guided";

export interface Prefs {
  /** Off: the answers live only while the app is open. */
  keep: boolean;
  readAloud: boolean;
}

const web = Platform.OS === "web";
const ABOUT = GUIDED ? "takrarsathi.guided.about" : "takrarsathi.about";
const PREFS = "takrarsathi.prefs";

async function read<T>(key: string): Promise<T | null> {
  try {
    const raw = web ? browserStore().getItem(key) : await SecureStore.getItemAsync(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

async function write(key: string, value: object | null): Promise<void> {
  try {
    if (web) value ? browserStore().setItem(key, JSON.stringify(value)) : browserStore().removeItem(key);
    else if (value) await SecureStore.setItemAsync(key, JSON.stringify(value));
    else await SecureStore.deleteItemAsync(key);
  } catch {
    // Not remembered; the person can answer again.
  }
}

/** Logging out: the next person on this phone must not find the answers of this one. */
export const forgetAbout = () => write(ABOUT, null);

/** What the person said about themselves. It stays on this device, in the same place as the login. */
export function useAbout() {
  const [about, setAbout] = useState<SchemeAbout>({});
  const [prefs, setPrefs] = useState<Prefs>({ keep: true, readAloud: false });
  const now = useRef({ about, prefs });

  useEffect(() => {
    let here = true;
    void Promise.all([read<SchemeAbout>(ABOUT), read<Prefs>(PREFS)]).then(([saved, chosen]) => {
      if (!here) return;
      if (saved) setAbout((now.current.about = { ...saved, ...now.current.about }));
      if (chosen) setPrefs((now.current.prefs = { ...now.current.prefs, ...chosen }));
    });
    return () => {
      here = false;
    };
  }, []);

  const saveAbout = useCallback((next: SchemeAbout) => {
    now.current.about = next;
    setAbout(next);
    if (now.current.prefs.keep) void write(ABOUT, Object.values(next).some((v) => v !== undefined) ? next : null);
  }, []);

  const savePrefs = useCallback((change: Partial<Prefs>) => {
    const next = { ...now.current.prefs, ...change };
    now.current.prefs = next;
    setPrefs(next);
    void write(PREFS, next);
    if (change.keep !== undefined) void write(ABOUT, change.keep && Object.keys(now.current.about).length ? now.current.about : null);
  }, []);

  return { about, saveAbout, prefs, savePrefs };
}
export type AboutStore = ReturnType<typeof useAbout>;

import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";
import { GUIDED } from "../guided";

export interface SavedSession {
  baseUrl: string;
  token: string;
  authMode: "registered" | "unverified" | "anonymous";
  name: string;
  phone: string;
}

const KEY = GUIDED ? "takrarsathi.guided.session" : "takrarsathi.session";

/** In a phone's browser the session stays. On a computer it lasts for this tab only, so a shared computer forgets it. */
export const browserStore = () => (window.matchMedia("(pointer: coarse)").matches ? window.localStorage : window.sessionStorage);

/** The Android app uses encrypted storage. */
export async function readSession(): Promise<SavedSession | null> {
  try {
    const raw = Platform.OS === "web" ? browserStore().getItem(KEY) : await SecureStore.getItemAsync(KEY);
    return raw ? (JSON.parse(raw) as SavedSession) : null;
  } catch {
    return null;
  }
}

const LANGUAGE_KEY = "takrarsathi.language";

/** The chosen language is remembered on this device, also after logging out. */
export async function readLanguage(): Promise<string | null> {
  try {
    return Platform.OS === "web" ? window.localStorage.getItem(LANGUAGE_KEY) : await SecureStore.getItemAsync(LANGUAGE_KEY);
  } catch {
    return null;
  }
}

export async function writeLanguage(language: string): Promise<void> {
  try {
    if (Platform.OS === "web") window.localStorage.setItem(LANGUAGE_KEY, language);
    else await SecureStore.setItemAsync(LANGUAGE_KEY, language);
  } catch {
    // Not remembered; the person can choose again.
  }
}

export async function writeSession(session: SavedSession | null): Promise<void> {
  try {
    if (Platform.OS === "web") {
      if (session) browserStore().setItem(KEY, JSON.stringify(session));
      else browserStore().removeItem(KEY);
    } else if (session) {
      await SecureStore.setItemAsync(KEY, JSON.stringify(session));
    } else {
      await SecureStore.deleteItemAsync(KEY);
    }
  } catch {
    // The app still works; the person only has to sign in again next time.
  }
}

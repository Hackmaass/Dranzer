import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

export interface SavedSession {
  baseUrl: string;
  token: string;
  authMode: "registered" | "anonymous";
  name: string;
  phone: string;
}

const KEY = "nivaran.session";

/** Phone: encrypted storage. Web: this browser tab only, so a shared computer forgets it. */
export async function readSession(): Promise<SavedSession | null> {
  try {
    const raw = Platform.OS === "web" ? window.sessionStorage.getItem(KEY) : await SecureStore.getItemAsync(KEY);
    return raw ? (JSON.parse(raw) as SavedSession) : null;
  } catch {
    return null;
  }
}

const LANGUAGE_KEY = "nivaran.language";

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
      if (session) window.sessionStorage.setItem(KEY, JSON.stringify(session));
      else window.sessionStorage.removeItem(KEY);
    } else if (session) {
      await SecureStore.setItemAsync(KEY, JSON.stringify(session));
    } else {
      await SecureStore.deleteItemAsync(KEY);
    }
  } catch {
    // The app still works; the person only has to sign in again next time.
  }
}

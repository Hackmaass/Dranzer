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

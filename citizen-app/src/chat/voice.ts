import { createAudioPlayer, setAudioModeAsync, type AudioPlayer } from "expo-audio";
import * as Speech from "expo-speech";
import { Platform } from "react-native";
import type { AppLanguage } from "../i18n/translations";

/** `silent`: this phone has no voice for the language. */
export type Played = "done" | "stopped" | "silent";
export interface Sound {
  base64: string;
  mimeType: string;
}

// A browser only lets a page make sound after a tap. One element, started once by a tap, may speak again later.
const QUIET = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=";
let element: HTMLAudioElement | null = null;
let player: AudioPlayer | null = null;
let finish: ((how: Played) => void) | null = null;

export function unlockSound(): void {
  if (Platform.OS !== "web") return;
  element ??= new window.Audio();
  element.src = QUIET;
  void element.play().catch(() => {});
}

function begin(): Promise<Played> {
  stopSound();
  return new Promise((resolve) => {
    finish = (how) => {
      finish = null;
      resolve(how);
    };
  });
}

/** Only one voice speaks at a time. Whoever waited for the old one hears "stopped". */
export function stopSound(): void {
  const ended = finish;
  if (element) {
    element.onended = null;
    element.onerror = null;
    element.pause();
  }
  try {
    player?.pause();
    player?.remove();
  } catch {
    // Already released.
  }
  player = null;
  if (ended) void Speech.stop();
  ended?.("stopped");
}

export async function playSound(sound: Sound): Promise<Played> {
  const result = begin();
  const mine = finish;
  const end = (how: Played) => {
    if (finish === mine) mine?.(how);
  };
  const uri = `data:${sound.mimeType};base64,${sound.base64}`;
  try {
    if (Platform.OS === "web") {
      element ??= new window.Audio();
      element.src = uri;
      element.onended = () => end("done");
      element.onerror = () => end("silent");
      await element.play();
    } else {
      await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
      if (finish !== mine) return result;
      player = createAudioPlayer(uri);
      player.addListener("playbackStatusUpdate", (status) => {
        if (status.didJustFinish) end("done");
      });
      player.play();
    }
  } catch {
    end("silent");
  }
  return result;
}

/** The phone's own voice, for when the server has none. Marathi and Hindi share a script, so either can read the other. */
export async function speakOnDevice(text: string, language: AppLanguage): Promise<Played> {
  const result = begin();
  const mine = finish;
  const end = (how: Played) => {
    if (finish === mine) mine?.(how);
  };
  const voices = await Speech.getAvailableVoicesAsync().catch(() => []);
  if (finish !== mine) return result;
  const wanted = language === "mr" ? ["mr", "hi"] : language === "hi" ? ["hi", "mr"] : ["en"];
  const code = voices.length === 0 ? wanted[0] : wanted.find((l) => voices.some((v) => v.language.startsWith(l)));
  if (!code) end("silent");
  else
    Speech.speak(text, {
      language: `${code}-IN`,
      onDone: () => end("done"),
      onError: () => end("silent"),
    });
  return result;
}

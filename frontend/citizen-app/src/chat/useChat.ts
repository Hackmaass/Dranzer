import * as Location from "expo-location";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, citizenApi, type ChatBody, type ChatMessage, type ChatTurn, type ErrorKind } from "../api/client";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import type { AppLanguage } from "../i18n/translations";
import { GUIDED } from "../guided";
import { dropUnsent, forgetUnsent, readUnsent, saveUnsent } from "./outbox";
import type { VoiceClip } from "./recorder";

export interface Photo {
  uri: string;
  mimeType: string;
}

/** What the person says next. `label` is what the bubble shows until the server has answered. */
export interface Saying {
  text?: string;
  button?: string;
  label?: string;
  clip?: VoiceClip;
  photo?: Photo;
}

export interface Outgoing extends Saying {
  id: string;
  state: "sending" | "locating" | "waiting" | "failed";
  error?: unknown;
  /** It is on this device too, so closing the app does not lose it. */
  saved?: boolean;
}

const newId = () => `m-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
const REFRESH_MS = GUIDED ? 2_000 : 20_000; // With the office on a screen beside the phone, nobody wants to wait.

async function whereAmI(): Promise<Partial<ChatBody>> {
  try {
    const permission = await Location.requestForegroundPermissionsAsync();
    if (permission.status !== "granted") return { place_refused: true };
    const found = await Promise.race([
      Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced }),
      new Promise<null>((resolve) => setTimeout(() => resolve(null), 12_000)),
    ]);
    return found ? { lat: found.coords.latitude, lng: found.coords.longitude } : { place_refused: true };
  } catch {
    return { place_refused: true };
  }
}

/**
 * The conversation. A message stays in `outgoing` until the server has answered it. Without internet it is sent again
 * by itself with the same id, and the server answers the same id only once, so nothing is ever filed twice. It is also kept
 * on the device until then: whoever closes the app without internet finds it again, and it goes out in the same order.
 */
export function useChat(language: AppLanguage, active: boolean, offline: boolean) {
  const { baseUrl, authMode, getSessionId, isSessionCurrent, getActiveToken } = useCitizenAuth();
  const [messages, setMessages] = useState<ChatMessage[] | null>(null);
  const [outgoing, setOutgoing] = useState<Outgoing[]>([]);
  const photos = useRef<Record<string, string>>({}); // The server never sends a photo back into the chat.
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const busy = useRef(0);
  const alive = useRef(true);
  const wake = useRef<(() => void) | null>(null);

  useEffect(() => {
    alive.current = true;
    const back = readUnsent().then((items) => {
      if (!alive.current) return;
      for (const { speak: _speak, failed, ...item } of items) {
        if (item.photo) photos.current[item.id] = item.photo.uri;
        const again: Outgoing = { ...item, saved: true, state: failed ? "failed" : "waiting", error: failed && new ApiError(failed) };
        if (failed) setOutgoing((all) => [...all, again]);
        else void enqueue(again, false); // Nobody expects a voice now.
      }
    });
    queue.current = back; // What is said now comes after what was said before.
    return () => {
      alive.current = false;
      wake.current?.();
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // The internet is back: do not make the person wait for the next try.
  useEffect(() => {
    if (!offline) wake.current?.();
  }, [offline]);

  const refresh = useCallback(async () => {
    const session = getSessionId();
    const token = getActiveToken();
    if (!token || busy.current) return;
    try {
      const { messages: all } = await citizenApi.readChat(baseUrl, token, language);
      if (alive.current && isSessionCurrent(session) && !busy.current) setMessages(all);
    } catch {
      // The banner says that the service is away. The next round tries again.
    }
  }, [baseUrl, language, getSessionId, isSessionCurrent, getActiveToken]);

  useEffect(() => {
    if (!active) return;
    void refresh();
    const timer = setInterval(() => void refresh(), messages ? REFRESH_MS : 4_000);
    return () => clearInterval(timer);
  }, [active, refresh, messages === null]); // eslint-disable-line react-hooks/exhaustive-deps

  const update = (id: string, change: Partial<Outgoing>) =>
    alive.current && setOutgoing((all) => all.map((item) => (item.id === id ? { ...item, ...change } : item)));

  const keep = async ({ id, text, button, label, clip, photo }: Outgoing, speak: boolean, failed?: ErrorKind) => {
    const saved = await saveUnsent({ id, text, button, label, clip, photo, speak, failed });
    if (saved) update(id, { saved });
  };

  /** Try until the server answers. Null: refused, or the person left. */
  const deliver = async (item: Outgoing, speak: boolean): Promise<ChatTurn | null> => {
    const session = getSessionId();
    const body: ChatBody = { message_id: item.id, language, speak };
    if (item.text) body.text = item.text;
    if (item.button) body.button = item.button;
    if (item.clip) {
      body.audio_base64 = item.clip.base64;
      body.audio_mime_type = item.clip.mimeType;
      body.audio_seconds = Math.round(item.clip.seconds);
    }
    if (item.button === "here") {
      update(item.id, { state: "locating" });
      Object.assign(body, await whereAmI());
    }
    for (let tries = 0; ; tries++) {
      const token = getActiveToken();
      if (!alive.current || !token || !isSessionCurrent(session)) return null;
      update(item.id, { state: "sending" });
      try {
        if (item.photo && !body.attachment_id) {
          const { uri, mimeType } = item.photo;
          body.attachment_id = (await citizenApi.uploadImage(baseUrl, token, uri, mimeType, authMode === "anonymous")).attachment_id;
        }
        const turn = await citizenApi.sendChat(baseUrl, token, body);
        if (!alive.current || !isSessionCurrent(session)) return null;
        void dropUnsent(item.id);
        // The answer may be here already: it was read with the chat after the connection broke.
        setMessages((all) => [...(all ?? []), ...turn.messages.filter((message) => !all?.some((known) => known.id === message.id))]);
        setOutgoing((all) => all.filter((other) => other.id !== item.id));
        return turn;
      } catch (error) {
        const kind = error instanceof ApiError ? error.kind : "offline";
        if (kind !== "offline" && kind !== "server" && kind !== "changed" && kind !== "tooMany") {
          update(item.id, { state: "failed", error });
          if (kind !== "session") void keep(item, speak, kind);
          return null;
        }
        update(item.id, { state: "waiting", error });
        const pause = kind === "changed" ? 500 : Math.min(3_000 * 2 ** tries, 20_000);
        await new Promise<void>((resolve) => {
          wake.current = resolve;
          setTimeout(resolve, pause);
        });
      }
    }
  };

  const say = (saying: Saying, speak = false): Promise<ChatTurn | null> => {
    const item: Outgoing = { ...saying, id: newId(), state: "sending" };
    if (saying.photo) photos.current[item.id] = saying.photo.uri;
    void keep(item, speak);
    return enqueue(item, speak);
  };

  const enqueue = (item: Outgoing, speak: boolean): Promise<ChatTurn | null> => {
    busy.current += 1;
    setOutgoing((all) => [...all.filter((other) => other.id !== item.id), item]);
    const work = queue.current
      .then(async () => {
        const turn = await deliver(item, speak);
        // The helper asked the phone for its place. Answer that at once, before anything else.
        if (!turn?.messages.at(-1)?.needs) return turn;
        const place: Outgoing = { button: "here", label: "", id: newId(), state: "locating" };
        setOutgoing((all) => [...all, place]);
        void keep(place, speak);
        return (await deliver(place, speak)) ?? turn;
      })
      .finally(() => {
        busy.current -= 1;
      });
    queue.current = work.catch(() => null);
    return work;
  };

  const erase = async () => {
    const token = getActiveToken();
    if (!token) return;
    await citizenApi.eraseChat(baseUrl, token);
    void forgetUnsent();
    setOutgoing([]);
    await refresh();
  };

  return {
    messages,
    outgoing,
    photos: photos.current,
    say,
    erase,
    tryAgain: (item: Outgoing) => {
      void keep(item, false);
      void enqueue({ ...item, state: "sending" }, false);
    },
    remove: (item: Outgoing) => {
      void dropUnsent(item.id);
      setOutgoing((all) => all.filter((other) => other.id !== item.id));
    },
  };
}

export type Chat = ReturnType<typeof useChat>;

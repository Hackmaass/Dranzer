import { blobToBase64 } from "../api/client";
import { browserStore } from "../context/sessionStore";
import { GUIDED } from "../guided";
import type { Unsent } from "./outbox";

/**
 * Unsent messages in a browser. IndexedDB has room for photos and voices, but it stays after the page is closed. So they are
 * encrypted, and the key lives where the session lives: on a phone it stays, on a computer it is gone with the tab.
 */
const KEY = GUIDED ? "takrarsathi.guided.outbox" : "takrarsathi.outbox";
const STORE = "unsent";
const DAY = 86_400_000;

interface Row {
  id: string;
  scope: string;
  at: number;
  iv: Uint8Array<ArrayBuffer>;
  data: ArrayBuffer;
}

let line: Promise<unknown> = Promise.resolve();
/** One after the other: a message is never deleted before it was saved. */
function inLine<T>(work: () => Promise<T>, otherwise: T): Promise<T> {
  const done = line.then(work).catch(() => otherwise);
  line = done;
  return done;
}

const open = () =>
  new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open("takrarsathi-outbox-v1", 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE, { keyPath: "id" });
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });

async function inStore<T>(mode: IDBTransactionMode, work: (store: IDBObjectStore) => IDBRequest<T> | void): Promise<T | undefined> {
  const db = await open();
  try {
    return await new Promise((resolve, reject) => {
      const change = db.transaction(STORE, mode);
      const request = work(change.objectStore(STORE));
      change.oncomplete = () => resolve(request?.result);
      change.onerror = change.onabort = () => reject(change.error);
    });
  } finally {
    db.close();
  }
}

/** Whose messages these are, and the key for them. `make`: a new one when there is none. */
async function mine(make: boolean): Promise<{ scope: string; key: CryptoKey } | null> {
  let saved = browserStore().getItem(KEY);
  if (!saved) {
    if (!make) return null;
    saved = JSON.stringify([crypto.randomUUID(), ...crypto.getRandomValues(new Uint8Array(32))]);
    browserStore().setItem(KEY, saved);
  }
  const [scope, ...bytes] = JSON.parse(saved) as [string, ...number[]];
  return { scope, key: await crypto.subtle.importKey("raw", new Uint8Array(bytes), "AES-GCM", false, ["encrypt", "decrypt"]) };
}

export const saveUnsent = (item: Unsent): Promise<boolean> =>
  inLine(async () => {
    const own = await mine(true);
    if (!own) return false;
    const { photo } = item;
    const kept = photo?.uri.startsWith("blob:") // Such an address is dead after a reload.
      ? { ...item, photo: { ...photo, uri: `data:${photo.mimeType};base64,${await blobToBase64(await (await fetch(photo.uri)).blob())}` } }
      : item;
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const data = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, own.key, new TextEncoder().encode(JSON.stringify(kept)));
    const row: Row = { id: item.id, scope: own.scope, at: Date.now(), iv, data };
    await inStore("readwrite", (store) => store.put(row));
    return true;
  }, false);

/** Oldest first: an id begins with its time. */
export const readUnsent = (): Promise<Unsent[]> =>
  inLine(async () => {
    const rows = ((await inStore("readonly", (store) => store.getAll())) ?? []) as Row[];
    const own = await mine(false);
    // Nobody can read these any more: their key went with a closed tab.
    const dead = rows.filter((row) => row.scope !== own?.scope && Date.now() - row.at > DAY);
    if (dead.length) await inStore("readwrite", (store) => dead.forEach((row) => store.delete(row.id)));
    const items: Unsent[] = [];
    for (const row of rows.filter((each) => each.scope === own?.scope).sort((a, b) => a.id.localeCompare(b.id))) {
      const text = await crypto.subtle.decrypt({ name: "AES-GCM", iv: row.iv }, own!.key, row.data).catch(() => null);
      if (text) items.push(JSON.parse(new TextDecoder().decode(text)) as Unsent);
    }
    return items;
  }, []);

export const dropUnsent = (id: string): Promise<void> =>
  inLine(async () => void (await inStore("readwrite", (store) => store.delete(id))), undefined);

/** Log out, or the chat was deleted. */
export const forgetUnsent = (): Promise<void> =>
  inLine(async () => {
    const own = await mine(false);
    browserStore().removeItem(KEY); // From here on nobody can read them, also when the next step fails.
    if (!own) return;
    const rows = ((await inStore("readonly", (store) => store.getAll())) ?? []) as Row[];
    await inStore("readwrite", (store) => rows.filter((row) => row.scope === own.scope).forEach((row) => store.delete(row.id)));
  }, undefined);

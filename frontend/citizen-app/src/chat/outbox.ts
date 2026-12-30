import { Directory, File, Paths } from "expo-file-system";
import type { ErrorKind } from "../api/client";
import type { AppLanguage } from "../i18n/translations";
import type { Saying } from "./useChat";

/** A message that the server has not answered yet. */
export interface Unsent extends Saying {
  id: string;
  /** Missing in what an older version of the app kept. */
  language?: AppLanguage;
  speak: boolean;
  /** The server refused it. The person decides what happens with it. */
  failed?: ErrorKind;
}

/**
 * Unsent messages on this device, so that closing the app loses nothing. This file is for the Android app, whose folder no
 * other app can read; `outbox.web.ts` is for browsers. Nothing here ever throws: without storage the app still sends.
 */
const folder = () => {
  const own = new Directory(Paths.document, "outbox");
  own.create({ idempotent: true, intermediates: true });
  return own;
};

/** True: it is safe to close the app. */
export async function saveUnsent(item: Unsent): Promise<boolean> {
  try {
    const place = folder();
    if (item.photo) {
      const copy = new File(place, `${item.id}.photo`); // The picture of the camera is deleted by the phone at some time.
      if (!copy.exists) await new File(item.photo.uri).copy(copy);
    }
    new File(place, `${item.id}.json`).write(JSON.stringify(item));
    return true;
  } catch {
    return false;
  }
}

/** Oldest first: an id begins with its time. */
export async function readUnsent(): Promise<Unsent[]> {
  try {
    const place = folder();
    const files = place.list().filter((entry): entry is File => entry instanceof File && entry.name.endsWith(".json"));
    const items: Unsent[] = [];
    for (const file of files.sort((a, b) => a.name.localeCompare(b.name))) {
      try {
        const item = JSON.parse(await file.text()) as Unsent;
        if (item.photo) item.photo.uri = new File(place, `${item.id}.photo`).uri;
        items.push(item);
      } catch {
        file.delete(); // Half written when the phone went off.
      }
    }
    return items;
  } catch {
    return [];
  }
}

export async function dropUnsent(id: string): Promise<void> {
  for (const end of ["json", "photo"]) {
    try {
      const file = new File(folder(), `${id}.${end}`);
      if (file.exists) file.delete();
    } catch {
      // It is sent once more, and the server answers the same id only once.
    }
  }
}

/** Log out, or the chat was deleted. */
export async function forgetUnsent(): Promise<void> {
  try {
    folder().delete();
  } catch {
    // There was nothing.
  }
}

import { File } from "expo-file-system";

/**
 * The photo as a part of the upload. Expo's fetch wants the bytes; the older { uri, name, type } alone never leaves the phone.
 * The name and type come from us, because the saved copy of an unsent photo has no ending that tells them.
 */
export async function photoPart(uri: string, name: string, type: string): Promise<Blob> {
  return { uri, name, type, bytes: () => new File(uri).bytes() } as unknown as Blob;
}

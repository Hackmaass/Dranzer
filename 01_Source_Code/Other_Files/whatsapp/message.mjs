// What stands in one WhatsApp message, in the words of our server. No connection in here, so it can be tested.
import { isHostedLidUser, isHostedPnUser, isLidUser, isPnUser, jidDecode, normalizeMessageContent } from "baileys";

/** Only a chat with one person. Groups, channels, status updates and what the number itself writes are left alone. */
export const isPerson = (key) =>
  !key.fromMe && [isPnUser, isLidUser, isHostedPnUser, isHostedLidUser].some((is) => is(key.remoteJid));

/** WhatsApp hides many numbers behind an id (LID). The number stands beside it, or the connection has learned it before. */
export async function phoneOf(key, numberFor) {
  const jid = [key.remoteJid, key.remoteJidAlt].find((one) => isPnUser(one) || isHostedPnUser(one)) ?? (await numberFor(key.remoteJid));
  const user = jidDecode(jid ?? undefined)?.user;
  return user && /^\d{7,15}$/.test(user) ? `+${user}` : null;
}

/** null: nothing that a person says, for example a reaction, a deleted message or a call notice. */
export function contentOf(message) {
  const m = normalizeMessageContent(message);
  if (!m) return null;
  const text =
    m.conversation || m.extendedTextMessage?.text || m.imageMessage?.caption || m.videoMessage?.caption || m.documentMessage?.caption ||
    m.buttonsResponseMessage?.selectedDisplayText || m.listResponseMessage?.title || m.templateButtonReplyMessage?.selectedDisplayText || "";
  const place = m.locationMessage ?? m.liveLocationMessage;
  if (place) return { lat: place.degreesLatitude, lng: place.degreesLongitude };
  if (m.audioMessage) return { media: "audio", type: m.audioMessage.mimetype ?? "", seconds: m.audioMessage.seconds ?? undefined };
  if (m.imageMessage || m.documentMessage?.mimetype?.startsWith("image/")) return { media: "photo", text };
  if (text) return { text };
  // The server answers with what it understands.
  return m.videoMessage || m.documentMessage || m.stickerMessage || m.contactMessage || m.ptvMessage ? {} : null;
}

const plain = (name) => (name ?? "").toLowerCase().normalize("NFC").replace(/[^\p{L}\p{M}\p{N}]+/gu, " ").trim();
export const lastTen = (phone) => (phone ?? "").replace(/\D/g, "").slice(-10);

/** Who may write, from WHATSAPP_ONLY: numbers, and names as they are saved on the linked phone. */
export function readList(setting) {
  const list = (setting ?? "").split(",").map((one) => one.trim()).filter(Boolean);
  return {
    everyone: list.length === 1 && list[0].toLowerCase() === "everyone",
    numbers: list.filter((one) => !/\p{L}/u.test(one)).map(lastTen).filter((one) => one.length === 10),
    names: list.filter((one) => /\p{L}/u.test(one)),
  };
}

/**
 * The number behind a name of the list. Only the owner's own address book counts: the name that people give themselves
 * (pushName) proves nothing. Only the exact saved name is let in. Others with the same first name are only shown.
 */
export function findPeople(names, contacts) {
  const known = contacts
    .map((one) => ({ name: one.name, jid: [one.phoneNumber, one.id].find((jid) => isPnUser(jid)) }))
    .filter((one) => one.name && one.jid)
    .map((one) => ({ name: one.name, phone: jidDecode(one.jid).user }));
  return names.map((wanted) => ({
    wanted,
    phones: [...new Set(known.filter((one) => plain(one.name) === plain(wanted)).map((one) => one.phone))],
    similar: [...new Set(known.filter((one) => plain(one.name).split(" ")[0] === plain(wanted).split(" ")[0]).map((one) => one.name))],
  }));
}

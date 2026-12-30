/**
 * The WhatsApp gateway: every message to the linked number goes to the Takrarsathi server, and its answer goes back.
 *
 *   npm start                        shows a QR code to scan (WhatsApp, Linked devices, Link a device)
 *   npm start -- --code 9198xxxxxxxx shows a code to type instead (Link with phone number)
 *
 * Settings, from the file .env in this folder:
 *   TAKRARSATHI_URL           the server, for example https://api.example.org
 *   WHATSAPP_GATEWAY_SECRET   the same words as on the server
 *   WHATSAPP_ONLY             who is answered, with commas: numbers, or names exactly as saved on the linked phone.
 *                             Everybody else is left alone. The word everyone answers all.
 *
 * The folder "login" opens this WhatsApp account. Never share it and never commit it.
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

import makeWASocket, { Browsers, DisconnectReason, downloadMediaMessage, useSqliteAuthState } from "baileys";
import pino from "pino";
import qrcode from "qrcode-terminal";

import { contentOf, findPeople, isPerson, lastTen, phoneOf, readList } from "./message.mjs";

const HERE = import.meta.dirname;
if (existsSync(path.join(HERE, ".env"))) process.loadEnvFile(path.join(HERE, ".env"));
const SERVER = (process.env.TAKRARSATHI_URL ?? "").replace(/\/+$/, "");
const SECRET = process.env.WHATSAPP_GATEWAY_SECRET ?? "";
const ONLY = readList(process.env.WHATSAPP_ONLY);
const LOGIN = process.env.WHATSAPP_LOGIN ?? path.join(HERE, "login");
const at = process.argv.indexOf("--code");
const CODE_FOR = at > 0 ? (process.argv[at + 1] ?? "").replace(/\D/g, "") : "";
if (!SERVER || SECRET.length < 24) {
  console.error("Set TAKRARSATHI_URL and WHATSAPP_GATEWAY_SECRET (at least 24 letters) in whatsapp/.env first.");
  process.exit(2);
}
if (!SERVER.startsWith("https://") && !/^http:\/\/(localhost|127\.0\.0\.1)(:|$)/.test(SERVER)) {
  console.error("TAKRARSATHI_URL must begin with https://, because the messages are private.");
  process.exit(2);
}

if (!ONLY.everyone && !ONLY.numbers.length && !ONLY.names.length) {
  console.error("Say in WHATSAPP_ONLY who is answered: numbers or saved names with commas, or the word everyone.");
  process.exit(2);
}

const log = pino({ level: process.env.LOG_LEVEL ?? "silent" }); // Baileys writes numbers into its log.
const say = (text) => console.log(`${new Date().toLocaleTimeString("en-GB")}  ${text}`);
const hidden = (phone) => `${phone.slice(0, 3)}…${phone.slice(-3)}`;
const pause = (ms) => new Promise((done) => setTimeout(done, ms));

async function post(where, body, tries = 3) {
  for (let turn = 1; ; turn++) {
    try {
      const answer = await fetch(`${SERVER}/api/extensions/channels/${where}`, {
        method: "POST",
        headers: { "content-type": "application/json", authorization: `Bearer ${SECRET}` },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(90_000),
      });
      if (answer.ok) return await answer.json();
      const error = new Error(`the server answered ${answer.status}`);
      error.final = answer.status < 500 && answer.status !== 429;
      throw error;
    } catch (error) {
      if (error.final || turn >= tries) throw error;
      await pause(2000 * turn); // The same message id again gives the same answer, so asking twice files nothing twice.
    }
  }
}

mkdirSync(LOGIN, { recursive: true });
// The people of the list that were found in the address book, {name: [numbers]}. The rest of the address book is not kept.
const PEOPLE = path.join(LOGIN, "people.json");
const people = existsSync(PEOPLE) ? JSON.parse(readFileSync(PEOPLE, "utf8")) : {};
const isAllowed = (phone) =>
  ONLY.everyone || [...ONLY.numbers, ...ONLY.names.flatMap((name) => people[name] ?? [])].some((one) => lastTen(one) === lastTen(phone));

function meet(contacts) {
  for (const { wanted, phones, similar } of findPeople(ONLY.names, contacts)) {
    if (phones.length) {
      people[wanted] = [...new Set([...(people[wanted] ?? []), ...phones])];
      writeFileSync(PEOPLE, JSON.stringify(people), { mode: 0o600 });
      say(`Found ${wanted}: ${people[wanted].map((one) => hidden(`+${one}`)).join(", ")}`);
    } else if (!people[wanted] && similar.length) {
      say(`${wanted} is not saved under this name. Similar: ${similar.join("; ")}`);
    }
  }
}

/** The address book comes once, with a new login. Ask for all of it again when somebody is still missing. */
async function lookUpNames() {
  const missing = () => ONLY.names.filter((name) => !people[name]);
  if (missing().length) await pause(45_000);
  if (!missing().length || !ready) return;
  await state.keys.set({ "app-state-sync-version": { critical_unblock_low: null } });
  await sock.resyncAppState(["critical_unblock_low"], true).catch((error) => say(`The address book did not come: ${error.message}`));
  await pause(5000);
  if (missing().length) say(`Not found in the address book, so not answered: ${missing().join(", ")}`);
}

const { state, saveCreds, close } = await useSqliteAuthState({ dbPath: path.join(LOGIN, "login.sqlite") });
let sock, ready = false, failures = 0, leaving = false;
const lines = new Map(); // One person's messages are answered one after the other.
const sent = new Map(); // What we wrote lately: WhatsApp asks for it again when a phone could not open it.

async function send(jid, content, options) {
  const message = await sock.sendMessage(jid, content, options);
  if (message?.key?.id) sent.set(message.key.id, message.message);
  if (sent.size > 500) sent.delete(sent.keys().next().value);
}

async function handle(message) {
  const jid = message.key.remoteJid;
  const content = contentOf(message.message);
  if (!content) return;
  const phone = await phoneOf(message.key, (lid) => sock.signalRepository.lidMapping.getPNForLID(lid));
  if (!phone) return say("A message without a phone number was left alone.");
  if (!isAllowed(phone)) return;
  const body = { id: message.key.id, phone, name: message.pushName ?? "", text: content.text ?? "", lat: content.lat, lng: content.lng };
  await sock.readMessages([message.key]).catch(() => {});
  await sock.sendPresenceUpdate("composing", jid).catch(() => {});
  let answer;
  try {
    if (content.media) {
      const bytes = await downloadMediaMessage(message, "buffer", {}, { logger: log, reuploadRequest: sock.updateMediaMessage });
      const small = bytes.length < (content.media === "photo" ? 10_000_000 : 5_900_000);
      if (small) body[`${content.media}_base64`] = bytes.toString("base64");
      if (content.media === "audio") Object.assign(body, { audio_type: content.type, audio_seconds: content.seconds });
    }
    answer = await post("whatsapp", body);
  } catch (error) {
    say(`A message from ${hidden(phone)} could not be handled: ${error.message}`);
    answer = { text: "आत्ता काहीतरी अडचण आली. थोड्या वेळाने पुन्हा पाठवा.\nSomething went wrong. Please send it again in a few minutes." };
  }
  await sock.sendPresenceUpdate("paused", jid).catch(() => {});
  if (!answer.text) return;
  await send(jid, { text: answer.text });
  if (answer.audio_base64) await send(jid, { audio: Buffer.from(answer.audio_base64, "base64"), mimetype: "audio/mpeg" });
  say(`Answered ${hidden(phone)}`);
}

function inLine(message) {
  const jid = message.key.remoteJid;
  const work = (lines.get(jid) ?? Promise.resolve()).then(() => handle(message)).catch((error) => say(`An answer was not sent: ${error.message}`));
  lines.set(jid, work);
  work.finally(() => lines.get(jid) === work && lines.delete(jid));
}

/** News about complaints, for example "the department says the work is done". */
async function news() {
  let done = { sent: [], failed: [] };
  for (;;) {
    await pause(4000);
    if (!ready) continue;
    try {
      const { messages } = await post("whatsapp/outbox", done, 1);
      done = { sent: [], failed: [] };
      for (const one of messages) {
        if (!isAllowed(one.phone)) {
          done.failed.push(one.id);
          continue;
        }
        try {
          await send(`${one.phone.replace(/\D/g, "")}@s.whatsapp.net`, { text: one.text });
          done.sent.push(one.id);
          say(`News sent to ${hidden(one.phone)}`);
        } catch (error) {
          if (!ready) break; // The line is down. It is offered again.
          done.failed.push(one.id);
          say(`News for ${hidden(one.phone)} was not sent: ${error.message}`);
        }
        await pause(1500);
      }
    } catch (error) {
      say(`The server could not be asked for news: ${error.message}`);
      await pause(15_000);
    }
  }
}

function connect() {
  let asked = false;
  sock = makeWASocket({
    auth: state,
    logger: log,
    browser: Browsers.windows("Chrome"),
    markOnlineOnConnect: false, // The phone keeps ringing for its owner.
    syncFullHistory: false, // The recent part still comes: the address book and the hidden numbers hang on it. Nothing of it is used or kept.
    getMessage: async (key) => (key.fromMe ? sent.get(key.id) : undefined),
  });
  sock.ev.on("creds.update", saveCreds);
  sock.ev.on("contacts.upsert", meet);
  sock.ev.on("messages.upsert", ({ messages, type }) => {
    // "append" is history. "notify" is new, also what came while the gateway was off.
    if (type === "notify") for (const message of messages) if (isPerson(message.key)) inLine(message);
  });
  sock.ev.on("connection.update", async ({ connection, lastDisconnect, qr }) => {
    if (qr && !CODE_FOR) {
      say("Scan this with the phone: WhatsApp, Settings, Linked devices, Link a device.");
      qrcode.generate(qr, { small: true });
    } else if (qr && !asked) {
      asked = true;
      try {
        const code = await sock.requestPairingCode(CODE_FOR);
        say(`Type this code on the phone: ${code.slice(0, 4)}-${code.slice(4)}  (WhatsApp, Linked devices, Link with phone number)`);
      } catch (error) {
        say(`WhatsApp gave no code: ${error.message}`);
      }
    }
    if (connection === "open") {
      ready = true;
      failures = 0;
      say(ONLY.everyone ? "Linked. Every person who writes is answered." : "Linked. Only the people in WHATSAPP_ONLY are answered.");
      lookUpNames();
    }
    if (connection !== "close") return;
    ready = false;
    if (leaving) return;
    const why = lastDisconnect?.error?.output?.statusCode;
    if (why === DisconnectReason.loggedOut || why === DisconnectReason.connectionReplaced || why === DisconnectReason.forbidden) {
      say(
        why === DisconnectReason.loggedOut ? "This device was unlinked. Delete the folder whatsapp/login and start again to link it anew."
        : why === DisconnectReason.forbidden ? "WhatsApp has blocked this account. Open WhatsApp on the phone to see why."
        : "Another gateway uses the same login. Only one may run.");
      close();
      process.exit(1);
    }
    const wait = why === DisconnectReason.restartRequired ? 0 : Math.min(2000 * 2 ** failures++, 60_000);
    if (wait) say(`The line to WhatsApp is down. Next try in ${wait / 1000} seconds.`);
    setTimeout(connect, wait);
  });
}

process.on("SIGINT", () => {
  leaving = true;
  sock?.end(undefined);
  close();
  process.exit(0);
});
connect();
news();

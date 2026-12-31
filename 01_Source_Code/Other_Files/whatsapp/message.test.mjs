import assert from "node:assert/strict";
import { test } from "node:test";

import { contentOf, findPeople, isPerson, phoneOf, readList } from "./message.mjs";

test("only one person's chat is read", () => {
  assert.ok(isPerson({ remoteJid: "919812345678@s.whatsapp.net" }));
  assert.ok(isPerson({ remoteJid: "1234567890123@lid" }));
  for (const remoteJid of ["123-456@g.us", "status@broadcast", "123@newsletter", "123@broadcast"]) assert.ok(!isPerson({ remoteJid }), remoteJid);
  assert.ok(!isPerson({ remoteJid: "919812345678@s.whatsapp.net", fromMe: true }));
});

test("the number behind a hidden id", async () => {
  const none = async () => null;
  assert.equal(await phoneOf({ remoteJid: "919812345678:12@s.whatsapp.net" }, none), "+919812345678");
  assert.equal(await phoneOf({ remoteJid: "99@lid", remoteJidAlt: "919812345678@s.whatsapp.net" }, none), "+919812345678");
  assert.equal(await phoneOf({ remoteJid: "99@lid" }, async () => "919812345678:0@s.whatsapp.net"), "+919812345678");
  assert.equal(await phoneOf({ remoteJid: "99@lid" }, none), null);
});

test("what a message holds", () => {
  assert.deepEqual(contentOf({ conversation: "नमस्कार" }), { text: "नमस्कार" });
  assert.deepEqual(contentOf({ ephemeralMessage: { message: { extendedTextMessage: { text: "hi" } } } }), { text: "hi" });
  assert.deepEqual(contentOf({ imageMessage: { caption: "खड्डा" } }), { media: "photo", text: "खड्डा" });
  assert.deepEqual(contentOf({ audioMessage: { mimetype: "audio/ogg; codecs=opus", seconds: 4 } }), { media: "audio", type: "audio/ogg; codecs=opus", seconds: 4 });
  assert.deepEqual(contentOf({ locationMessage: { degreesLatitude: 19.1, degreesLongitude: 77.3 } }), { lat: 19.1, lng: 77.3 });
  assert.deepEqual(contentOf({ stickerMessage: {} }), {});
  for (const nothing of [null, {}, { reactionMessage: { text: "👍" } }, { protocolMessage: {} }]) assert.equal(contentOf(nothing), null);
});

test("only people of the list, by number or by the exact name in the address book", () => {
  const list = readList("Asha Patil, +91 98123 45678, Ravi Kale");
  assert.deepEqual(list, { everyone: false, numbers: ["9812345678"], names: ["Asha Patil", "Ravi Kale"] });
  assert.deepEqual(readList(""), { everyone: false, numbers: [], names: [] });
  assert.ok(readList("everyone").everyone);
  const [asha, ravi] = findPeople(list.names, [
    { id: "919800000001@s.whatsapp.net", name: "asha  patil" },
    { id: "77@lid", phoneNumber: "919800000002@s.whatsapp.net", name: "Ravi Office" },
    { id: "919800000003@s.whatsapp.net", notify: "Ravi Kale" },
  ]);
  assert.deepEqual(asha.phones, ["919800000001"]);
  assert.deepEqual([ravi.phones, ravi.similar], [[], ["Ravi Office"]]);
});

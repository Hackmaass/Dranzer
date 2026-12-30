/**
 * The sign-in screen in the real Android app, on an emulator or a phone. It measures where everything stands, signs in
 * every way there is, breaks the connection and presses Back.
 *
 * Needs a release build (not Expo Go) with EXPO_PUBLIC_API_URL=http://127.0.0.1:8110 that may use plain HTTP, and a local
 * server with made-up data on port 8110 with CITIZEN_OTP_PROVIDER=mock and the code 123456. Never the live server.
 *
 *   node tests/android-login.mjs --adb <adb> [--shots <folder>] [--only mr] [--part layout|flow|large]
 */
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import { registerHooks } from "node:module";
import os from "node:os";
import path from "node:path";

const option = (name, other) => { const at = process.argv.indexOf(name); return at < 0 ? other : process.argv[at + 1]; };
const ADB = option("--adb", "adb"), PORT = option("--port", "8110"), APP = "com.nivaran.citizen", CODE = "123456";
const SHOTS = option("--shots", path.join(os.tmpdir(), "takrarsathi-android")), ONLY = option("--only"), PART = option("--part");
// Only the texts of the app are needed here. The rest of what that file imports runs only on a phone.
registerHooks({ resolve: (name, from, next) => (from.parentURL?.endsWith("/translations.ts") ? { url: "data:text/javascript,export class ApiError {}", shortCircuit: true } : next(name, from)) });
const { TRANSLATIONS } = await import("../src/i18n/translations.ts");
fs.mkdirSync(SHOTS, { recursive: true });

const adb = (...args) => execFileSync(ADB, args, { encoding: "utf8", maxBuffer: 1 << 26 });
const shell = (...args) => execFileSync(ADB, ["shell", ...args], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const read = (s) => s.replaceAll("&quot;", '"').replaceAll("&#10;", "\n").replaceAll("&amp;", "&");
const DENSITY = Number(shell("wm", "density").match(/\d+(?=\D*$)/)[0]) / 160;

const TALL = Number(shell("wm", "size").match(/x(\d+)\D*$/)[1]) / DENSITY >= 740;

/** What stands on the screen, in dp. */
function nodes() {
  let xml = "";
  for (let i = 0; i < 5 && !xml.includes("<node"); i++) xml = adb("exec-out", "sh", "-c", "uiautomator dump /sdcard/login.xml >/dev/null 2>&1; cat /sdcard/login.xml; rm -f /sdcard/login.xml");
  return [...xml.matchAll(/<node [^>]*>/g)].map(([node]) => {
    const get = (name) => read(node.match(new RegExp(` ${name}="([^"]*)"`))?.[1] ?? "");
    const [left, top, right, bottom] = get("bounds").match(/-?\d+/g).map((n) => Number(n) / DENSITY);
    return { text: get("text"), label: get("content-desc"), kind: get("class"), app: get("package"), on: get("enabled") === "true", focused: get("focused") === "true", checked: get("checked") === "true", left, top, right, bottom };
  });
}
const named = (all, name) => all.find((n) => n.label === name && /EditText|Button|RadioButton|ViewGroup/.test(n.kind)) ?? all.find((n) => n.label === name || n.text === name) ?? all.find((n) => n.text.includes(name));
async function find(name, seconds = 12) {
  for (const end = Date.now() + seconds * 1000; ; await wait(200)) {
    const hit = named(nodes(), name);
    if (hit) return hit;
    if (Date.now() > end) { shot("FAILED"); throw new Error(`Not on the screen: ${name}`); }
  }
}
const press = (n) => shell("input", "tap", ...[(n.left + n.right) / 2, (n.top + n.bottom) / 2].map((v) => String(Math.round(v * DENSITY))));
const tap = async (name) => { press(await find(name)); await wait(500); };
const type = async (words) => { shell("input", "text", words.replaceAll(" ", "%s")); await wait(400); };
const key = async (code) => { shell("input", "keyevent", String(code)); await wait(700); };
const BACK = 4, ENTER = 66, DELETE = 67;
const shot = (name) => fs.writeFileSync(path.join(SHOTS, `${name}.png`), execFileSync(ADB, ["exec-out", "screencap", "-p"], { maxBuffer: 1 << 26 }));

/** The part of the screen that the bars and the keyboard leave free, in dp. */
function free() {
  const state = shell("dumpsys", "window", "displays");
  const bar = (type) => state.match(new RegExp(`InsetsSource[^\\n]*type=${type}[^\\n]*?frame=\\[(\\d+),(\\d+)\\]\\[(\\d+),(\\d+)\\][^\\n]*?visible=true`));
  const height = Number(state.match(/cur=\d+x(\d+)/)[1]);
  const ime = bar("ime");
  return { top: Number(bar("statusBars")?.[4] ?? 0) / DENSITY, bottom: Number((ime && Number(ime[4]) > Number(ime[2]) ? ime : bar("navigationBars"))?.[2] ?? height) / DENSITY, keyboard: Boolean(ime) };
}
function stands(names, where, { whole = 48 } = {}) {
  const all = nodes(), { top, bottom } = free();
  const out = names.flatMap((name) => {
    const n = named(all, name);
    if (!n) return [`${name}: not there`];
    if (n.bottom - n.top < whole - 0.6) return [`${name}: only ${(n.bottom - n.top).toFixed(0)} high`];
    return n.top < top - 0.6 || n.bottom > bottom + 0.6 ? [`${name}: ${n.top.toFixed(0)} to ${n.bottom.toFixed(0)}, free is ${top.toFixed(0)} to ${bottom.toFixed(0)}`] : [];
  });
  if (out.length) { shot("FAILED"); assert.fail(`${where}: ${out.join("; ")}`); }
}
const open = async () => { shell("monkey", "-p", APP, "-c", "android.intent.category.LAUNCHER", "1"); await wait(1500); };
const kill = () => shell("am", "force-stop", APP);
const fresh = async () => { shell("pm", "clear", APP); connect(true); await open(); };
const connect = (on) => { if (on) adb("reverse", `tcp:${PORT}`, `tcp:${PORT}`); else try { adb("reverse", "--remove", `tcp:${PORT}`); } catch { /* It was off already. */ } };
/** A connection that is open already stays open for some seconds. */
const cut = async () => { connect(false); await wait(7000); };
const front = () => nodes().some((n) => n.app === APP);
const number = () => `98${String(Math.floor(Math.random() * 1e8)).padStart(8, "0")}`;
const step = async (name, work) => { const from = Date.now(); await work(); console.log(`${name}: ok in ${Math.round((Date.now() - from) / 1000)} s`); };
const LANGUAGES = { mr: "मराठी", hi: "हिन्दी", en: "English" };
const brand = (l) => (l === "en" ? "Takrarsathi" : "तक्रारसाथी");

async function toCode(t, phone) {
  await tap(t.mobile);
  await type(phone);
  await tap(t.go);
  await find(`${t.codeSent} ${phone}`);
}
async function logOut(t) {
  await tap(t.more);
  await tap(t.logOut);
  if (named(nodes(), t.logOutNote)) await tap(t.logOut);
  await find(t.mobile);
}

async function layout(language) {
  const t = TRANSLATIONS[language], fields = [t.name, t.mobile, t.go, t.anonymous];
  await fresh();
  await tap(LANGUAGES[language]);
  await find(t.signInTitle);
  stands([brand(language)], "Header", { whole: 20 });
  stands([...Object.values(LANGUAGES), ...fields], "Start");
  shot(`${language}-1-start`);
  for (const field of [t.name, t.mobile]) {
    await tap(field);
    await wait(700);
    assert(free().keyboard, "The keyboard did not open");
    // A phone of 740 dp or more has room for everything above the keyboard. A shorter one shows the field and the button under it.
    stands(TALL ? fields : field === t.name ? [t.name] : [t.mobile, t.go], `Keyboard on "${field}"`);
  }
  shot(`${language}-2-keyboard`);
  const phone = number();
  await type(phone);
  await tap(t.go);
  await find(`${t.codeSent} ${phone}`);
  await wait(900);
  const code = [t.code, t.go, t.changeNumber, t.resend, t.anonymous];
  assert(free().keyboard, "The code step opens with the keyboard");
  stands(TALL ? code : [t.code, t.go], "Code with the keyboard");
  shot(`${language}-3-code`);
  await key(BACK); // Closes only the keyboard.
  await find(t.code);
  stands([...Object.values(LANGUAGES), ...code], "Code");
}

async function flow() {
  const t = TRANSLATIONS.mr;
  await step("The number, a wrong code, the right code", async () => {
    await fresh();
    await tap(LANGUAGES.mr);
    const go = await find(t.go);
    assert(!go.on, "Continue works without a number");
    await tap(t.name);
    await type("Asha");
    await key(ENTER);
    assert(named(nodes(), t.mobile).focused, "Next goes from the name to the number");
    await toCode(t, number());
    await type("111111");
    await tap(t.go);
    await find(t.errCode);
    stands([t.code, t.go], "A wrong code");
    shot("flow-1-wrong-code");
    await tap(t.code);
    for (let i = 0; i < 6; i++) shell("input", "keyevent", String(DELETE));
    await type(CODE);
    await tap(t.go);
    await find(t.typeHere);
    shot("flow-2-chat");
  });
  await step("Killed and opened again: still signed in, same language", async () => {
    kill();
    await open();
    await find(t.typeHere);
  });
  await step("Log out comes back here, in the same language", async () => {
    await logOut(t);
    await find(t.signInTitle);
    kill();
    await open();
    await find(t.signInTitle);
    assert(!named(nodes(), t.typeHere), "Still signed in after logging out");
  });
  await step("Change number, Back and Send again", async () => {
    const first = number();
    await toCode(t, first);
    await tap(t.changeNumber);
    assert.equal((await find(t.mobile)).text, first, "The number is still there to correct");
    await tap(t.go);
    await find(`${t.codeSent} ${first}`);
    await type("99");
    if (free().keyboard) await key(BACK);
    await find(t.code);
    await key(BACK);
    await find(t.mobile);
    assert(front(), "Back closed the app");
    shot("flow-3-after-back");
    await tap(t.go);
    assert.equal((await find(t.code)).text, "", "The old code is gone");
    await type("99");
    await tap(t.resend);
    await wait(1200);
    assert.equal((await find(t.code)).text, "", "Send again empties the field");
    await type(CODE);
    await tap(t.go);
    await find(t.typeHere);
    await logOut(t);
    await key(BACK);
    assert(!front(), "Back on the number has to leave the app, like in every app");
    await open();
  });
  await step("Without a number", async () => {
    await tap(t.anonymous);
    await find(t.typeHere);
    kill();
    await open();
    await find(t.typeHere);
    await logOut(t);
  });
  await step("No connection: a message, then it goes on", async () => {
    await cut();
    await tap(t.anonymous);
    await find(t.offlineBanner);
    const phone = number();
    await tap(t.mobile);
    await type(phone);
    await tap(t.go);
    await wait(1000);
    stands([t.mobile, t.go], "No connection");
    shot("flow-4-no-connection");
    connect(true);
    for (let i = 0; named(nodes(), t.offlineBanner); i++) { assert(i < 40, "The message stays"); await wait(400); }
    assert(!named(nodes(), t.errOffline), "The old error stays");
    await tap(t.go);
    await find(`${t.codeSent} ${phone}`);
    await cut();
    await type(CODE);
    await tap(t.go);
    await find(t.offlineBanner);
    assert.equal((await find(t.code)).text, CODE, "The code is kept while the connection is away");
    connect(true);
    for (let i = 0; named(nodes(), t.offlineBanner); i++) { assert(i < 40, "The message stays"); await wait(400); }
    await tap(t.go);
    await find(t.typeHere);
    await logOut(t);
  });
}

/** With large letters not everything fits at once. It must be whole, and a swipe away. */
async function large(language, scale) {
  const t = TRANSLATIONS[language];
  shell("settings", "put", "system", "font_scale", String(scale));
  try {
    await fresh();
    await tap(LANGUAGES[language]);
    await find(t.signInTitle);
    shot(`${language}-large-${scale}-start`);
    stands([...Object.values(LANGUAGES), t.name], "Large letters", { whole: 40 });
    assert(named(nodes(), "English").bottom - named(nodes(), "English").top < 60, "A language breaks into two lines");
    const swipe = async () => { const { top, bottom } = free(), x = String(Math.round(8 * DENSITY)); shell("input", "swipe", x, String(Math.round((bottom - 20) * DENSITY)), x, String(Math.round((top + bottom) / 2 * DENSITY)), "300"); await wait(700); };
    const reach = async (name) => {
      for (let i = 0; i < 6; i++) {
        const n = named(nodes(), name), { bottom } = free();
        if (n && n.bottom - n.top >= 48 && n.bottom <= bottom + 0.6) return;
        await swipe();
      }
      shot("FAILED");
      assert.fail(`Large letters: ${name} cannot be reached`);
    };
    await reach(t.anonymous);
    await reach(t.mobile).catch(() => {}); // It may have gone above the edge; typing brings it back.
    for (let i = 0; i < 4 && !(named(nodes(), t.mobile)?.bottom - named(nodes(), t.mobile)?.top >= 48); i++) { shell("input", "swipe", "16", "700", "16", "1100", "300"); await wait(500); }
    const phone = number();
    await tap(t.mobile);
    await type(phone);
    shot(`${language}-large-${scale}-keyboard`);
    await reach(t.go);
    await tap(t.go);
    await find(phone);
    await wait(900);
    shot(`${language}-large-${scale}-code`);
    const width = Number(shell("wm", "size").match(/(\d+)x\d+\D*$/)[1]) / DENSITY;
    const cut = [t.changeNumber, t.resend].filter((name) => named(nodes(), name)?.right > width - 8);
    assert.deepEqual(cut, [], "Goes over the edge");
    await tap(t.code);
    await type(CODE);
    await reach(t.go);
    await tap(t.go);
    await find(t.typeHere);
  } finally {
    shell("settings", "put", "system", "font_scale", "1.0");
  }
}

if (!PART || PART === "layout") for (const l of ONLY ? [ONLY] : Object.keys(LANGUAGES)) await step(`Everything in its place, ${l}`, () => layout(l));
if (!PART || PART === "flow") await flow();
if (!PART || PART === "large") for (const [l, scale] of [["mr", 1.3], ["hi", 1.5], ["en", 2]]) await step(`Letters ${scale} times as large, ${l}`, () => large(l, scale));
console.log("android login: ok");

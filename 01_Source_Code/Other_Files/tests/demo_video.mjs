/**
 * Records the demo video: the citizen's phone and the officer's dashboard side by side, both the real apps, with captions.
 * Three scenes: a question that is answered at once, a protected complaint, and two reports of one problem that is
 * "fixed", disputed and escalated. Own server with made-up data in memory. No key, no internet, no real person.
 *
 *   node tests/demo_video.mjs --app <built citizen app> --dashboard <built dashboard> --out <file.webm>
 *   Build them first with the addresses below: EXPO_PUBLIC_API_URL and VITE_API_BASE_URL = http://127.0.0.1:18565
 */
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";

import { caller, check, chromium, option, serve, startServer, wait } from "./browser.mjs";

const API = "http://127.0.0.1:18565", APP = "http://127.0.0.1:18566", DESK = "http://127.0.0.1:18567", STAGE = "http://127.0.0.1:18568";
const SIZE = { width: 1600, height: 900 };
const OUT = path.resolve(option("--out") ?? path.join(os.tmpdir(), "takrarsathi-demo.webm"));
const call = caller(API);
const FAST = process.argv.includes("--fast"); // Without the reading time, to check the script itself.

const PAGE = `<!doctype html><meta charset="utf-8"><style>
  body{margin:0;width:1600px;height:900px;background:#0b4a37;font:600 22px/1.35 "Segoe UI","Nirmala UI",sans-serif;color:#fff;overflow:hidden}
  iframe{position:absolute;border:0;background:#fff;transform-origin:0 0}
  #phone{left:24px;top:24px;width:390px;height:760px;border-radius:22px}
  #desk{left:438px;top:24px;width:1330px;height:884px;transform:scale(.86);border-radius:12px}
  #say{position:absolute;left:24px;right:24px;bottom:18px;height:72px;display:flex;align-items:center;gap:18px}
  #say b{flex:none;background:#f0b429;color:#14251d;border-radius:8px;padding:8px 14px;font-size:18px}
  #card{position:absolute;inset:0;background:#0b4a37;display:flex;flex-direction:column;justify-content:center;padding:0 160px;gap:20px;transition:opacity .4s}
  #card h1{font-size:64px;margin:0}#card p{font-size:30px;font-weight:400;margin:0;max-width:1100px}
  #card.off{opacity:0;pointer-events:none}</style>
  <iframe id="phone" src="${APP}"></iframe><iframe id="desk" src="${DESK}"></iframe>
  <div id="say"><b></b><span></span></div><div id="card"><h1></h1><p></p></div>`;

const sites = [
  await serve(path.resolve(option("--app")), APP),
  await serve(path.resolve(option("--dashboard")), DESK),
  await new Promise((ready) => {
    const site = http.createServer((_, answer) => answer.setHeader("Content-Type", "text/html").end(PAGE));
    site.listen(18568, "127.0.0.1", () => ready(site));
  }),
];
const server = await startServer({
  api: API, web: `${APP},${DESK}`,
  settings: {
    CITIZEN_OTP_PROVIDER: "mock", DEV_CITIZEN_MOCK_OTP: "123456", SIMULATE_UPDATES: "true",
    WORK_ORDER_WEBHOOK_URL: `${API}/api/extensions/messages/mock-department`, WORK_ORDER_WEBHOOK_SECRET: "only-for-the-video",
    SUPERVISOR_PHONES: "+919800000001", SUPERVISOR_EMAILS: "supervisor@example.org",
  },
});
const folder = fs.mkdtempSync(path.join(os.tmpdir(), "takrarsathi-video-"));
const browser = await chromium.launch({ channel: "chrome" });
let failed = null;
try {
  const context = await browser.newContext({ viewport: SIZE, recordVideo: { dir: folder, size: SIZE } });
  const page = await context.newPage();
  page.setDefaultTimeout(15_000);
  await page.goto(STAGE);
  const phone = page.frameLocator("#phone"), desk = page.frameLocator("#desk");
  const read = (ms) => page.waitForTimeout(FAST ? 150 : ms);

  const say = async (label, text) => {
    await page.evaluate(([l, t]) => { document.querySelector("#say b").textContent = l; document.querySelector("#say span").textContent = t; }, [label, text]);
    await read(1500 + text.length * 45);
  };
  const card = async (title, text) => {
    await page.evaluate(([t, p]) => {
      document.querySelector("#card h1").textContent = t; document.querySelector("#card p").textContent = p;
      document.querySelector("#say b").textContent = "Takrarsathi"; document.querySelector("#say span").textContent = "";
      document.querySelector("#card").classList.remove("off");
    }, [title, text]);
    await read(1800 + text.length * 45);
    await page.evaluate(() => document.querySelector("#card").classList.add("off"));
    await read(600);
  };

  // The last answer of the chat, whoever is signed in.
  let last = null;
  page.on("response", async (response) => {
    if (response.url().split("?")[0] !== `${API}/api/chat` || !response.ok()) return;
    if (response.request().method() === "POST") last = (await response.json()).messages.at(-1);
  });
  const answered = async (before) => {
    for (let i = 0; i < 200; i++) {
      if (last && last.id !== before && !last.needs) return read(1600);
      await wait(100);
    }
    throw new Error("The chat did not answer.");
  };
  const write = async (text) => {
    const before = last?.id;
    await phone.getByLabel("इथे लिहा").pressSequentially(text, { delay: FAST ? 0 : 35 });
    await phone.getByRole("button", { name: "पाठवा", exact: true }).click();
    await answered(before);
  };
  const ids = () => (last?.buttons ?? []).map((b) => b.id.split(":")[0]);
  const tap = async (id) => {
    const before = last.id, button = last.buttons.find((b) => b.id.split(":")[0] === id);
    check(button, `No button "${id}": ${JSON.stringify(last)}`);
    await phone.getByRole("button", { name: button.label, exact: true }).last().click();
    await answered(before);
  };
  const signIn = async (number) => {
    await phone.getByRole("button", { name: "मराठी", exact: true }).click();
    const door = phone.locator(".vp-report");
    if (await door.count()) await door.click();
    await phone.getByLabel("मोबाईल नंबर").fill(number);
    await read(900);
    await phone.getByRole("button", { name: "पुढे जा", exact: true }).click();
    await phone.getByText(`कोड लिहा: ${number}`).waitFor();
    await phone.locator('input[autocomplete="one-time-code"], input[inputmode="numeric"], input[type="tel"]').last().fill("123456");
    const go = phone.getByRole("button", { name: "पुढे जा", exact: true });
    if (await go.count()) await go.click({ timeout: 2000 }).catch(() => {});
    await phone.getByLabel("इथे लिहा").waitFor();
    last = null;
  };
  const nextPerson = async (number) => {
    await phone.getByRole("button", { name: "प्रोफाइल आणि सेटिंग्ज" }).click();
    await phone.getByRole("button", { name: "लॉग आउट" }).click();
    await read(500);
    await signIn(number);
  };
  /** Answers what is still asked until the summary card is there. */
  const untilCard = async (place, since) => {
    for (let i = 0; i < 8 && !last.draft; i++) {
      if (ids().includes("elsewhere")) await tap("elsewhere");
      else if (ids().includes("days")) await write(since);
      else if (ids().includes("taluka")) await tap("taluka");
      else if (ids().includes("tell")) await tap("tell");
      else await write(place);
    }
    check(last.draft, `No summary: ${JSON.stringify(last)}`);
    await read(2500);
  };
  const headToken = async () => (await call("/api/auth/officer/demo", { method: "POST", body: { role: "district_head" } })).access_token;
  const newest = async (session) => (await call("/api/grievances/my", { token: session }))[0];
  const session = async () => {
    const frame = page.frames().find((f) => f.url().startsWith(APP));
    return frame.evaluate(() => JSON.parse(localStorage.getItem("takrarsathi.session") || sessionStorage.getItem("takrarsathi.session")).token);
  };
  const open = async (gid, part) => {
    const frame = page.frames().find((f) => f.url().startsWith(DESK));
    await frame.evaluate((id) => { location.hash = `#/case/${id}`; }, gid);
    await desk.getByRole("tab", { name: "Work" }).waitFor();
    await desk.getByRole("tab", { name: part }).click();
    await read(2500);
  };

  await card("तक्रारसाथी · Takrarsathi", "A citizen of Nanded district only talks or writes. AI sorts, fixed rules decide, and only the citizen closes the case.");
  await desk.getByRole("button", { name: "District head", exact: true }).click();
  await desk.getByRole("heading", { name: /waiting for you|Nothing|nobody/i }).first().waitFor();
  await say("Two real apps", "Left: the citizen's phone, in Marathi. Right: the officer's dashboard. All people and cases are made up.");
  await signIn("9876500001");

  await card("1. Answered at once", "A simple question needs no officer. The answer comes from the official list, and the citizen says if it helped.");
  await say("Routine", "“Which department looks after potholes?”");
  await write("रस्त्यावरचे खड्डे कोणता विभाग बघतो?");
  await say("Auto-resolved", "The Public Works Department. The type, the office and the days come from the organisers' list, not from the AI.");
  await tap("yes");
  if (ids().includes("taluka")) await tap("taluka");
  const question = await newest(await session());
  check(question.status === "Auto-Resolved", `Scene 1: ${question.status}`);
  await tap("helped");
  await open(question.grievance_id, "Why and history");
  await say("Auto-resolved", `${question.grievance_id}: every step of the agents and the rule that allowed it are in the log.`);

  await card("2. A protected complaint", "A child in danger. The AI may never close, reject or send this on by itself. A person must decide.");
  await nextPerson("9876500002");
  await say("Sensitive", "“They have put a small child to work in the house next door, and they beat him.”");
  await write("शेजारच्या घरात एका लहान पोराला कामाला ठेवलंय, त्याला मारतात");
  await phone.getByText("112").first().waitFor(); // The caption says it, so it has to be on the screen.
  await say("Sensitive", "The app shows the emergency numbers at once, before any question.");
  for (let i = 0; i < 8 && !last.case; i++) {
    if (last.draft && ids().includes("yes")) await tap("yes");
    else if (ids().includes("tell")) await tap("tell");
    else if (ids().includes("elsewhere")) await tap("elsewhere");
    else if (ids().includes("taluka")) await tap("taluka");
    else if (ids().includes("yes")) await tap("yes");
    else if (ids().includes("days")) await write("चार दिवस झाले");
    else await write("तरोडा गाव, नांदेड");
  }
  const secret = await newest(await session());
  check(secret.status === "In Review", `Scene 2: ${secret.status}`);
  const guarded = (await call(`/api/admin/grievances/${secret.grievance_id}/full`, { token: await headToken() })).grievance;
  check(guarded.sensitive && guarded.identity_hiding, `Scene 2 is not protected: ${guarded.category_id}`);
  await open(secret.grievance_id, "Complaint");
  check(!(await desk.getByRole("link", { name: "Open in Google Maps" }).count()), "Scene 2 shows a map link");
  if (process.argv.includes("--shots")) await page.screenshot({ path: `${OUT}.scene2.png` });
  await say("Sensitive", "It waits for a person. Name and number are hidden, there is no map link, and no outside message holds a word of it.");

  await card("3. Two reports, one problem", "Two neighbours report the same thing. It is reported as fixed, one of them says no, and the case goes one level up.");
  await nextPerson("9876500003");
  await say("First report", "“The street lights near the school in our village are off.”");
  await write("आमच्या गावात शाळेजवळचे रस्त्यावरचे दिवे बंद आहेत");
  await untilCard("तरोडा गाव, नांदेड", "चार दिवस झाले");
  await say("Nothing is filed yet", "The app asks only what is missing, shows what it understood, and waits for the citizen's yes.");
  await tap("yes");
  const one = await newest(await session());
  await nextPerson("9876500004");
  await say("Second report", "A neighbour reports the same dark street in their own words.");
  await write("तरोडा गावात शाळेजवळचे रस्त्यावरचे दिवे बंद आहेत");
  await untilCard("तरोडा गाव, नांदेड", "चार दिवस झाले");
  await tap("yes");
  const two = await newest(await session());
  const head = await headToken();
  const full = async (gid) => (await call(`/api/admin/grievances/${gid}/full`, { token: head })).grievance;
  const [a, b] = [await full(one.grievance_id), await full(two.grievance_id)];
  check(a.duplicate_group_id && a.duplicate_group_id === b.duplicate_group_id, `Scene 3: not linked ${a.duplicate_group_id} ${b.duplicate_group_id}`);
  await open(two.grievance_id, "Complaint");
  await say("Duplicate", "Linked, never merged: both keep their own number and both citizens get every update.");
  if (b.status !== "In Progress") await call(`/api/grievances/${two.grievance_id}/status`, { token: head, method: "PATCH", body: { status: "In Progress" } });
  await open(two.grievance_id, "Work");
  await say("Work order", "The department's system received a signed work order. Each later step reaches it too.");
  await call(`/api/grievances/${two.grievance_id}/status`, { token: head, method: "PATCH", body: { status: "Resolved", resolution_text: "The lights were repaired." } });
  await say("Reported as fixed", "The department says it is fixed. The citizen is asked: is it really?");
  await phone.getByRole("button", { name: /माझ्या तक्रारी/ }).first().click();
  await read(800);
  const news = page.waitForResponse((r) => r.url().startsWith(`${API}/api/chat`) && r.request().method() === "GET");
  await phone.getByRole("button", { name: "चॅटवर परत", exact: true }).click();
  last = (await (await news).json()).messages.at(-1);
  await read(2500);
  await tap("not_fixed");
  for (let i = 0; i < 4 && (await full(two.grievance_id)).status !== "Disputed"; i++) await write("दिवे अजून बंदच आहेत");
  check((await full(two.grievance_id)).status === "Disputed", "Scene 3: not disputed");
  await say("Not fixed", "The citizen says no. The same case opens again, with its first date and its old deadline.");
  await open(two.grievance_id, "Why and history");
  await say("Escalated", "It moved one level up by itself: a new owner, a new deadline, and an alert to the supervisor's phone.");
  await card("Only the citizen closes a case", "Everything here ran without any AI key and without contacting a real person. Takrarsathi, Nanded district.");
  await context.close();
  fs.copyFileSync(await page.video().path(), OUT);
  console.log(`Recorded ${OUT}`);
} catch (error) {
  failed = error;
  console.log(String(error).slice(0, 1500));
  for (const context of browser.contexts()) for (const p of context.pages()) await p.screenshot({ path: `${OUT}.failed.png` }).catch(() => {});
} finally {
  await browser.close();
  server.kill();
  for (const site of sites) site.close();
  fs.rmSync(folder, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
}
process.exit(failed ? 1 : 0);

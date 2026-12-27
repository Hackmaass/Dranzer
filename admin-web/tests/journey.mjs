/**
 * The officers' day in a real browser: every role signs in and sees only its own work.
 *
 * It starts its own server with made-up data in memory and never talks to the live system. Free.
 *
 *   node tests/journey.mjs --shots <folder>     pictures of every role
 *   --web <folder>    use a build made earlier with VITE_API_BASE_URL=http://127.0.0.1:18557
 *
 * Needs Google Chrome and `npm install --no-save playwright-core` (or PLAYWRIGHT_CORE=<folder of the package>).
 */
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import { caller, check, chromium, option, PASSCODE, ROOT, serve, startServer } from "../../tests/browser.mjs";

const API = "http://127.0.0.1:18557";
const WEB = "http://127.0.0.1:18558";
const call = caller(API);
const SHOTS = path.resolve(option("--shots") ?? path.join(os.tmpdir(), "nivaran-dashboard"));
const DESK = { width: 1280, height: 900 };
const PHONE = { width: 360, height: 800 };

let turn = 0;
/** A citizen files a complaint in the chat. The server sorts it with the fixed word rules only. */
async function file(texts) {
  const { session } = await call("/api/auth/citizen/start", { method: "POST", body: { name: "Asha", phone: "9876543210" } });
  const token = session.access_token;
  const say = (message) =>
    call("/api/chat", { method: "POST", token, body: { message_id: `journey-${++turn}-${Date.now()}`, language: "en", ...message } });
  let last;
  for (const text of texts) last = (await say({ text })).messages.at(-1);
  for (let i = 0; i < 5 && !last.draft; i++) last = (await say({ text: "I do not know" })).messages.at(-1);
  check(last.draft, `No summary: ${JSON.stringify(last)}`);
  last = (await say({ text: "Yes, that is right, register it" })).messages.at(-1);
  check(last.case, `Not filed: ${JSON.stringify(last)}`);
  return { id: last.case.grievance_id, token };
}

fs.mkdirSync(SHOTS, { recursive: true });
let web = option("--web");
if (!web) {
  web = path.join(SHOTS, "web");
  const built = spawnSync(`npx vite build --outDir "${web}" --emptyOutDir`, {
    cwd: path.join(ROOT, "admin-web"), shell: true, stdio: "inherit", env: { ...process.env, VITE_API_BASE_URL: API },
  });
  check(built.status === 0, "The dashboard build failed.");
}
const site = await serve(path.resolve(web), WEB);
const server = await startServer({
  api: API, web: WEB, settings: { WORK_ORDER_EMAIL_TO: "department@example.org", DASHBOARD_URL: WEB },
});
let failed = 0;
const browser = await chromium.launch({ channel: "chrome" });

/** One person at one computer. */
async function visitor(name, size = DESK) {
  const phone = size === PHONE;
  const context = await browser.newContext({ viewport: size, deviceScaleFactor: phone ? 2 : 1, isMobile: phone, hasTouch: phone });
  // The other programs are not opened for real; only their address matters.
  await context.route(/google\.com|wa\.me|whatsapp\.com/, (route) => route.fulfill({ contentType: "text/html", body: "opened" }));
  const page = await context.newPage();
  page.setDefaultTimeout(15_000);
  page.faults = [];
  page.on("pageerror", (error) => page.faults.push(String(error)));
  page.shot = async (what) => {
    await page.waitForTimeout(350);
    await page.screenshot({ path: path.join(SHOTS, `${name}-${what}.png`), fullPage: true });
    const wide = await page.evaluate(() => document.documentElement.scrollWidth);
    check(wide <= size.width, `${name} ${what} is ${wide} wide`);
  };
  page.signIn = async (username, password) => {
    await page.goto(WEB);
    await page.getByLabel("Login name").fill(username);
    await page.getByLabel("Password", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
  };
  page.menu = async () => (await page.locator("#officer-nav button").allInnerTexts()).map((text) => text.split("\n")[0].trim());
  page.done = async () => {
    check(!page.faults.length, page.faults.join("\n"));
    await context.close();
  };
  return page;
}

async function step(name, work) {
  const began = Date.now();
  try {
    await work();
    console.log(`${name}: ok in ${Math.round((Date.now() - began) / 1000)} s`);
  } catch (error) {
    failed += 1;
    console.log(`${name}: FAILED ${String(error).slice(0, 1200)}`);
    for (const context of browser.contexts()) {
      for (const page of context.pages()) {
        await page.screenshot({ path: path.join(SHOTS, `FAILED-${failed}.png`), fullPage: true }).catch(() => {});
      }
      await context.close();
    }
  }
}

try {
  const first = { username: "collector", password: PASSCODE };
  const head = (await call("/api/auth/officer/login", { method: "POST", body: first })).access_token;
  await call("/api/admin/demo-scenarios", { method: "POST", token: head });
  const light = await file(["The street lights near the school are off", "Taroda village, Nanded", "for four days"]);
  const { grievance } = await call(`/api/admin/grievances/${light.id}/full`, { token: head });
  const passwords = {};

  await step("The head of the district", async () => {
    const page = await visitor("1-head");
    await page.signIn("collector", "not the password");
    await page.getByText("The name or the password is wrong.").waitFor();
    await page.shot("0-sign-in");
    await page.signIn("collector", PASSCODE);
    await page.getByRole("button", { name: "Later" }).click();
    await page.getByRole("heading", { name: /waiting for you/ }).waitFor();
    await page.getByRole("heading", { name: "Where complaints come from" }).waitFor();
    await page.shot("1-overview");

    await page.locator("#officer-nav").getByRole("button", { name: /^Complaints/ }).click();
    const row = page.locator("[data-case-row]").filter({ hasText: "Taroda" }).first();
    for (const part of ["AI suggestion, not verified", "% sure", "Mood:", "Reason:"]) await row.getByText(part).first().waitFor();
    await page.getByText(/\d similar report/).first().waitFor();
    await page.shot("2-list");

    await row.click();
    await page.getByRole("heading", { name: "In short" }).waitFor();
    await page.getByRole("link", { name: "Open in Google Maps" }).waitFor();
    await page.getByText("not checked").first().waitFor(); // The number was typed, but no code was sent to it.
    check(!(await page.getByText("Asha").count()) && !(await page.getByText("9876543210").count()), "The name or the number is shown");
    check(!(await page.getByRole("button", { name: "Send on WhatsApp" }).count()), "WhatsApp for a number that nobody checked");
    await page.getByText("How the AI agents worked").click();
    await page.getByText("Policy Agent").first().waitFor();
    await page.shot("3-case");
    const popup = page.waitForEvent("popup");
    await page.getByRole("button", { name: "Open in Gmail" }).click();
    const gmail = await popup;
    await gmail.waitForURL(/mail\.google\.com/);
    check(gmail.url().includes(encodeURIComponent("department@example.org")), `Wrong address: ${gmail.url()}`);
    await gmail.close();
    await page.getByText(/Opened in Gmail\. Press Send there/).waitFor();

    await page.locator("#officer-nav").getByRole("button", { name: "Logins" }).click();
    await page.getByRole("button", { name: "Make one login for each role" }).click();
    await page.getByText("Write these passwords down now").waitFor();
    await page.shot("4-logins");
    const shown = page.getByLabel("New passwords").locator("dl > div");
    for (let i = 0; i < (await shown.count()); i++) {
      passwords[await shown.nth(i).locator("strong").innerText()] = await shown.nth(i).locator("code").innerText();
    }
    check(Object.keys(passwords).length === 4, `Logins: ${Object.keys(passwords)}`);

    // Two more people for the department of this complaint.
    for (const [name, username, role] of [["Sunita Kale", "sunita.light", "department_officer"], ["Ramesh Jadhav", "ramesh.light", "field_worker"]]) {
      await page.getByLabel("Name of the person").fill(name);
      await page.getByLabel(/^Login name/).fill(username);
      await page.getByLabel("Role").selectOption(role);
      await page.getByLabel("Department").selectOption(grievance.department_id);
      await page.getByRole("button", { name: "Make the login" }).click();
      const line = shown.filter({ hasText: username });
      await line.waitFor();
      passwords[username] = await line.locator("code").innerText();
    }
    await page.done();
  });

  await step("The grievance officer", async () => {
    const page = await visitor("2-sorting");
    await page.signIn("grievance", passwords.grievance);
    await page.getByRole("heading", { name: "Choose your own password" }).waitFor();
    await page.getByLabel("Old password").fill(passwords.grievance);
    await page.getByLabel(/^New password, at least/).fill("my own long password");
    await page.getByLabel("New password again").fill("my own long password");
    await page.getByRole("button", { name: "Save my password" }).click();
    await page.getByRole("heading", { name: "Sorting desk" }).waitFor();
    await page.getByRole("heading", { name: /Private complaints|Look at these first/ }).first().waitFor();
    check(!(await page.menu()).includes("Logins"), "The grievance officer sees the logins");
    await page.shot("1-desk");
    await page.reload(); // Still signed in.
    await page.getByRole("heading", { name: "Sorting desk" }).waitFor();
    await page.done();
  });

  await step("The Tahsildar", async () => {
    const page = await visitor("3-tahsildar");
    await page.signIn("tahsildar", passwords.tahsildar);
    await page.getByRole("button", { name: "Later" }).click();
    await page.getByRole("heading", { name: /taluka$/ }).waitFor();
    const menu = await page.menu();
    for (const hidden of ["Logins", "Decision log", "Similar reports", "Officers and teams"]) check(!menu.includes(hidden), `Sees ${hidden}`);
    await page.shot("1-taluka");
    await page.goto(`${WEB}/#/logins`); // Typing the address does not help.
    await page.getByRole("heading", { name: /taluka$/ }).waitFor();
    await page.done();
  });

  await step("The department officer gives the work out", async () => {
    const page = await visitor("4-department");
    await page.signIn("sunita.light", passwords["sunita.light"]);
    await page.getByRole("button", { name: "Later" }).click();
    await page.locator("[data-case-row]").filter({ hasText: "Taroda" }).first().click();
    await page.getByLabel("Field worker", { exact: true }).selectOption({ label: "Ramesh Jadhav (0 open)" });
    await page.getByLabel("Order for the field worker").fill("Take the ladder with you.");
    await page.getByRole("button", { name: "Give the work" }).click();
    await page.getByText("Given to Ramesh Jadhav.", { exact: true }).waitFor();
    await page.getByText("has not started yet.").waitFor();
    await page.shot("1-case");
    await page.goto(`${WEB}/#/overview`);
    await page.getByRole("heading", { name: "Your field workers" }).waitFor();
    await page.shot("2-desk");
    await page.done();
  });

  await step("The field worker does it", async () => {
    const page = await visitor("5-field", PHONE);
    await page.signIn("ramesh.light", passwords["ramesh.light"]);
    await page.getByRole("button", { name: "Later" }).click();
    await page.getByRole("heading", { name: "माझं काम" }).waitFor();
    await page.getByText("Take the ladder with you.").waitFor();
    check((await page.locator("article").count()) === 1, "More than the own work is shown");
    await page.shot("1-my-work");
    await page.getByRole("button", { name: "काम सुरू करतो" }).click();
    await page.getByText("काम सुरू आहे").waitFor();
    await page.getByRole("button", { name: "काम झालं" }).click();
    await page.getByLabel("काय केलं ते थोडक्यात लिहा").fill("दोन दिवे बदलले.");
    await page.shot("2-report");
    await page.getByRole("button", { name: "ऑफिसला कळवा" }).click();
    await page.getByText("आता ऑफिस तपासेल").waitFor();
    await page.shot("3-reported");
    await page.done();
  });

  await step("The department checks and closes the work", async () => {
    const page = await visitor("6-department");
    await page.signIn("sunita.light", passwords["sunita.light"]);
    await page.getByRole("button", { name: "Later" }).click();
    await page.getByRole("heading", { name: /Your field worker says it is done/ }).waitFor();
    await page.shot("1-desk");
    await page.locator("[data-case-row]").filter({ hasText: "Taroda" }).first().click();
    await page.locator("aside").getByText("दोन दिवे बदलले.").waitFor();
    await page.getByLabel("Message to the citizen").fill("Two lamps near the school were replaced.");
    await page.getByRole("button", { name: "Mark as fixed" }).click();
    await page.getByText("The citizen has been asked to confirm.").first().waitFor();
    await page.shot("2-fixed");
    const [mine] = await call("/api/grievances/my", { token: light.token });
    check(mine.status === "Resolved", `The citizen sees ${mine.status}`);
    await page.getByText("Sunita Kale", { exact: true }).click();
    await page.getByRole("button", { name: "Log out" }).click();
    await page.getByRole("heading", { name: "Officer sign in" }).waitFor();
    await page.done();
  });
} finally {
  await browser.close();
  server.kill();
  site.close();
}
process.exit(failed ? 1 : 0);

// The guided demo as on the internet: the website, the real server, and behind it the second server with made-up cases.
//   node tests/guided_demo.mjs --serve              starts all three and keeps them, for looking at it
//   node tests/guided_demo.mjs --shots <folder> [--phone http://192.168.1.5:8090]     plays the whole story in a browser, on the running ones or on its own
// Build the website first: frontend/README or docs/GUIDED_DEMO.md. Both servers keep everything in memory and have no key.
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium, startServer, wait } from "./browser.mjs";

const has = (name) => process.argv.includes(name);
const after = (name) => process.argv[process.argv.indexOf(name) + 1];
const DIST = path.join(path.dirname(fileURLToPath(import.meta.url)), "../../Frontend/dist");
const WEB = "http://localhost:8090";
const REAL = "http://127.0.0.1:8210";
const DEMO = "http://127.0.0.1:8211";
const KINDS = {
  ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".woff2": "font/woff2", ".ttf": "font/ttf",
  ".ico": "image/x-icon", ".svg": "image/svg+xml", ".webp": "image/webp", ".json": "application/json", ".glb": "model/gltf-binary",
};

/** Like vercel.json: /api goes to the real server, everything else is a file. */
function website() {
  const site = http.createServer((request, response) => {
    const { pathname } = new URL(request.url, WEB);
    if (pathname.startsWith("/api/")) {
      const passed = http.request(`${REAL}${request.url}`, { method: request.method, headers: request.headers }, (answer) => {
        response.writeHead(answer.statusCode, answer.headers);
        answer.pipe(response);
      });
      passed.on("error", () => response.headersSent ? response.end() : response.writeHead(502).end());
      response.on("close", () => passed.destroy());
      return void request.pipe(passed);
    }
    const wanted = path.join(DIST, decodeURIComponent(pathname));
    const inside = wanted.startsWith(DIST);
    const file = [wanted, path.join(wanted, "index.html")].find((name) => inside && fs.existsSync(name) && fs.statSync(name).isFile());
    response.setHeader("Content-Type", KINDS[path.extname(file ?? ".html")] ?? "application/octet-stream");
    fs.createReadStream(file ?? path.join(DIST, "index.html")).pipe(response);
  });
  return new Promise((resolve) => site.listen(8090, "0.0.0.0", () => resolve(site)));
}

async function startAll() {
  if (!fs.existsSync(path.join(DIST, "officer/index.html"))) throw new Error("Build the website first.");
  const safe = {
    APP_ENV: "development", DATABASE_URL: "", SUPABASE_URL: "", NOTIFICATION_MODE: "mock", CITIZEN_OTP_PROVIDER: "mock",
    DEV_CITIZEN_MOCK_OTP: "123456", LANGFUSE_PUBLIC_KEY: "", LANGFUSE_SECRET_KEY: "", TWILIO_ACCOUNT_SID: "", TWILIO_AUTH_TOKEN: "",
  };
  const startDemo = () => startServer({ api: DEMO, web: WEB, settings: { ...safe, DEMO_SERVER_URL: "", CITIZEN_OTP_NETWORK_MAX_ATTEMPTS: "3000" } });
  const servers = await Promise.all([
    startDemo(),
    startServer({ api: REAL, web: WEB, settings: { ...safe, DEMO_SERVER_URL: DEMO, JWT_SECRET: "only-for-this-local-look-at-the-demo-0001" } }),
  ]);
  const site = await website();
  return {
    stop: () => {
      servers.forEach((server) => server.kill());
      site.closeAllConnections();
      site.close();
    },
    stopDemo: () => servers[0].kill(),
    startDemo: async () => (servers[0] = await startDemo()),
  };
}

const problems = [];
const check = (name, ok, more = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : ` ${more}`}`);
  if (!ok) problems.push(name);
};

async function story(shots, own) {
  fs.mkdirSync(shots, { recursive: true });
  const browser = await chromium.launch({ channel: "chrome" });
  const watch = (page, who) => {
    page.on("pageerror", (error) => check(`${who}: no error on the page`, false, error.message));
    // Nothing of the demo may ever go to the real addresses.
    page.on("request", (request) => {
      const { pathname, port } = new URL(request.url());
      if (port === "8090" && pathname.startsWith("/api/") && !pathname.startsWith("/api/demo/")) check(`${who}: only the demo is asked`, false, pathname);
    });
  };
  const desk = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const hand = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 });
  const [laptop, phone] = [await desk.newPage(), await hand.newPage()];
  let number = 0;
  const look = async (page, name) => {
    await wait(500);
    const words = await page.evaluate(() => document.body.innerText);
    check(`${name}: no word about a demo, Gemini or keys`, !/\bdemo\b|gemini|api key|made-up/i.test(words), words.match(/.{0,40}(\bdemo\b|gemini|api key|made-up).{0,40}/i)?.[0]);
    check(`${name}: nothing is wider than the screen`, await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({ path: path.join(shots, `${String(++number).padStart(2, "0")}-${name}.png`) });
  };
  try {
    // A person who works on the real server in this browser stays signed in there.
    await desk.addInitScript(() => localStorage.setItem("takrarsathi_officer_session", "a-real-login"));
    watch(laptop, "laptop");
    watch(phone, "phone");
    await laptop.goto(`${WEB}/officer/#/demo`);
    await laptop.getByText("Waiting for the complaint").waitFor();
    await wait(1500);
    await look(laptop, "offices-waiting");

    await phone.goto(`${has("--phone") ? after("--phone") : WEB}/?demo=1`);
    await phone.getByRole("button", { name: "Continue" }).waitFor();
    await phone.getByText("English", { exact: true }).click();
    await look(phone, "phone-sign-in");
    await phone.getByRole("button", { name: "Continue" }).click();
    await phone.getByLabel("Code", { exact: false }).first().waitFor();
    await look(phone, "phone-code");
    await phone.getByRole("button", { name: "Continue" }).click();
    const box = phone.getByRole("textbox");
    const say = async (words) => {
      await box.fill(words);
      await box.press("Enter");
    };
    await box.waitFor();
    await look(phone, "phone-chat");
    await say("Pipe burst, road damaged, street light off");
    await phone.getByText("Is the problem where you are now?").waitFor();
    await say("Taroda village, Nanded");
    await phone.getByRole("button", { name: "A few days" }).click();
    await phone.getByRole("button", { name: "Yes, register it" }).waitFor();
    await look(phone, "phone-summary");
    await phone.getByRole("button", { name: "Yes, register it" }).click();
    const heading = laptop.locator("#story-title");
    await laptop.waitForFunction(() => /^GRV-/.test(document.getElementById("story-title")?.textContent ?? ""), null, { timeout: 10_000 });
    const id = await heading.textContent();
    check("the complaint appears on the laptop by itself", /^GRV-\d{4}-\d+$/.test(id), id);
    await look(phone, "phone-filed");
    await look(laptop, "offices-arrived");

    const bar = laptop.getByRole("navigation", { name: "Offices" });
    const at = async (name) => {
      await bar.getByText(name, { exact: true }).waitFor({ timeout: 10_000 }).catch(() => undefined);
      check(`"Next office" leads to ${name}`, (await bar.innerText()).includes(name), await bar.innerText().catch(() => "no bar"));
    };
    const next = () => bar.getByRole("button", { name: "Next office" }).click();
    const turnOf = (name) => laptop.waitForFunction((n) => document.querySelector('[aria-current="step"]')?.textContent?.includes(n), name, { timeout: 10_000 }).then(() => check(`now it is the turn of ${name}`, true), () => check(`now it is the turn of ${name}`, false));
    const gold = () => bar.locator("[data-turn]").waitFor({ timeout: 10_000 }).then(() => check("the bar shows that another office is next", true), () => check("the bar shows that another office is next", false));
    const toCitizen = async () => {
      await gold();
      await next();
      await turnOf("Citizen");
    };

    await laptop.getByRole("button", { name: "Open Grievance officer" }).click();
    await at("Grievance officer");
    await laptop.getByRole("button", { name: "Work of several offices" }).click();
    await look(laptop, "grievance-officer");
    await laptop.getByRole("button", { name: "Give out these tasks" }).click();
    await laptop.getByText("The tasks were given to the offices.").waitFor();
    await laptop.getByRole("button", { name: "Start work", exact: true }).click();
    await gold();
    await look(laptop, "grievance-officer-done");

    const task = async (office, title, tab) => {
      await next();
      await at(office);
      if (tab) await laptop.getByRole("button", { name: "Work of several offices" }).click();
      const mine = laptop.getByRole("listitem", { name: title });
      await mine.getByRole("button", { name: "Start", exact: true }).click();
      await look(laptop, office.toLowerCase().replace(" ", "-"));
      await mine.getByRole("button", { name: /done/i }).click();
      await mine.getByRole("textbox").fill("Repaired and checked.");
      await mine.locator('button[type="submit"]').click();
      await gold();
    };
    await task("Water Supply", "Repair the pipe", true);
    await task("Public Works", "Repair the road");
    await task("Electricity", "Check and repair the streetlight");

    const fix = async (office, words, restart) => {
      if (restart) await laptop.getByRole("button", { name: `Open ${office}` }).click();
      else await next();
      await at(office);
      if (restart) await laptop.getByRole("button", { name: "Restart work" }).click();
      await laptop.locator("#case-answer").fill(words);
      await look(laptop, `${office.toLowerCase().replace(" ", "-")}-${restart ? "again" : "fixed"}`);
      await laptop.getByRole("button", { name: "Mark as fixed" }).click();
      await toCitizen();
    };
    const answer = async (name) => {
      const button = phone.getByRole("button", { name }).last();
      await button.waitFor({ timeout: 15_000 });
      await look(phone, "phone-is-it-fixed");
      await button.click();
    };
    const openNow = (name) => laptop.getByRole("button", { name: `Open ${name}` }).waitFor({ timeout: 10_000 });

    await fix("Water Supply", "The pipe, the road and the light are repaired.");
    await look(laptop, "offices-citizen-answers");
    await answer("No, not fixed");
    await openNow("Supervisor");
    await fix("Supervisor", "The light was repaired again.", true);
    await answer("No, not fixed");
    await openNow("District head");
    await look(laptop, "offices-district-head");
    await fix("District head", "I went there myself. Everything is repaired.", true);
    await answer("Yes, it is fixed");
    await laptop.getByText("The complaint is closed.").waitFor({ timeout: 10_000 });
    check("the number never changed", (await heading.textContent()) === id);
    await look(laptop, "offices-closed");
    await look(phone, "phone-closed");
    check("the real login is untouched", (await laptop.evaluate(() => localStorage.getItem("takrarsathi_officer_session"))) === "a-real-login");

    const others = await fetch(`${REAL}/api/auth/officer/demo`, { method: "POST", headers: { "Content-Type": "application/json" }, body: '{"role":"district_head"}' }).then((r) => r.json());
    const real = await fetch(`${REAL}/api/admin/queue`, { headers: { Authorization: `Bearer ${others.access_token}` } }).then((r) => r.json());
    check("the real server has no complaint", Array.isArray(real) && !real.some((g) => g.grievance_id === id), JSON.stringify(real).slice(0, 80));

    for (const width of [360, 768, 1280, 1920]) {
      await laptop.setViewportSize({ width, height: width < 700 ? 780 : 900 });
      await look(laptop, `offices-at-${width}`);
      await laptop.getByRole("button", { name: /Water Supply/ }).first().click();
      await at("Water Supply");
      await laptop.getByRole("heading", { level: 1 }).first().waitFor();
      await look(laptop, `office-at-${width}`);
      await bar.getByRole("button", { name: "All offices" }).click();
      await heading.waitFor();
    }

    if (own) {
      own.stopDemo();
      const words = (text, ms) => laptop.getByText(text).waitFor({ timeout: ms }).then(() => true, () => false);
      check("without the second server the page says so", await words("No connection. Trying again.", 15_000));
      await own.startDemo();
      check("and it goes on by itself when it is back, empty", await words("Waiting for the complaint", 20_000));
    }
  } catch (error) {
    check("the story went on to its end", false, error.message);
    await laptop.screenshot({ path: path.join(shots, "stopped-laptop.png") });
    await phone.screenshot({ path: path.join(shots, "stopped-phone.png") });
  } finally {
    await browser.close();
  }
}

const running = await fetch(`${WEB}/api/health`).then((answer) => answer.ok, () => false);
const own = running ? null : await startAll();
if (has("--serve")) {
  console.log(`Ready. All offices: ${WEB}/officer/#/demo   Citizen: ${WEB}/?demo=1`);
} else {
  await story(has("--shots") ? after("--shots") : path.join(DIST, "../guided-shots"), own);
  own?.stop();
  console.log(problems.length ? `${problems.length} problems` : "The whole story works.");
  process.exit(problems.length ? 1 : 0);
}

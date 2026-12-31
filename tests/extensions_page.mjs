// The page "Extensions" in a real browser, on its own server in memory. Every step has to come from the server, none may be red.
//   cd frontend/admin-web && VITE_API_BASE_URL=http://127.0.0.1:8321 npx vite build --outDir <folder>
//   node tests/extensions_page.mjs --dist <folder> --shots <folder>
import fs from "node:fs";
import path from "node:path";
import { caller, chromium, option, serve, startServer, wait } from "./browser.mjs";

const [API, WEB] = ["http://127.0.0.1:8321", "http://localhost:8322"];
const SHOTS = path.resolve(option("--shots") ?? "shots-extensions");
fs.mkdirSync(SHOTS, { recursive: true });
const problems = [];
const check = (name, ok, more = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : ` ${more}`}`);
  if (!ok) problems.push(name);
};
const [server, site] = [await startServer({ api: API, web: WEB }), await serve(path.resolve(option("--dist")), WEB)];
const call = caller(API);
const role = (name, more = {}) => call("/api/auth/officer/demo", { method: "POST", body: { role: name, ...more } });
const browser = await chromium.launch({ channel: "chrome" });
async function officerPage(session, size, hash) {
  const context = await browser.newContext({ viewport: size });
  await context.addInitScript((kept) => localStorage.setItem("takrarsathi_officer_session", kept), JSON.stringify({ token: session.access_token, officer: session.officer }));
  const page = await context.newPage();
  page.setDefaultTimeout(15_000);
  page.on("pageerror", (error) => check("no error on the page", false, error.message));
  await page.goto(`${WEB}/#/${hash}`);
  await page.getByRole("heading", { level: 1 }).first().waitFor();
  return page;
}
const look = async (page, name) => {
  await wait(450);
  check(`${name}: nothing is wider than the screen`, await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  const words = await page.locator("main").innerText();
  check(`${name}: no demo, Gemini or key words`, !/\bdemo\b|gemini|api key/i.test(words), words.match(/.{0,30}(\bdemo\b|gemini|api key).{0,30}/i)?.[0]);
  await page.screenshot({ path: path.join(SHOTS, `${name}.png`), fullPage: true });
};

try {
  const head = await role("district_head");
  const page = await officerPage(head, { width: 1440, height: 900 }, "overview");
  await page.locator("#officer-nav").getByRole("button", { name: "Extensions" }).click();
  await page.getByRole("heading", { name: "Seven extensions" }).waitFor();
  await look(page, "00-start");
  const list = page.getByRole("list", { name: "The seven extensions" });
  const happened = page.getByRole("list", { name: "The steps" });
  const green = happened.getByText("Works:");
  await page.getByRole("heading", { name: "V3, V3 again, then V4: still one work order" }).waitFor();
  check("before a run every step is there and none is green", (await happened.locator("> li").count()) === 7 && (await green.count()) === 0 && !/Works/.test(await list.innerText()));

  // One after the other: at some moment a step is green, one is being checked and others still wait.
  await page.getByRole("button", { name: "Run it", exact: true }).click();
  await page.getByText("The server is checking this now").waitFor();
  const [done, all] = [await green.count(), await happened.locator("> li").count()];
  check("in the middle of a run", done >= 1 && done < 6 && all === 7, `${done} of ${all}`);
  await page.screenshot({ path: path.join(SHOTS, "00-running.png") });
  await page.getByRole("button", { name: "Run it again" }).waitFor();
  check("then all are green", (await green.count()) === 7);
  await page.getByRole("button", { name: "Clear results" }).click();
  check("after clearing none is green", (await green.count()) === 0);

  await page.getByRole("button", { name: "Run all seven" }).click();
  await page.waitForFunction(() => [...document.querySelectorAll('ol[aria-label="The seven extensions"] li')].every((li) => /Works|Not complete/.test(li.innerText)), null, { timeout: 70_000 });
  const states = await list.locator("li").evaluateAll((all) => all.map((li) => li.innerText.replace(/\s+/g, " ")));
  check("all seven work", states.length === 7 && states.every((text) => /Works, (\d+) of \1 steps/.test(text)), states.join(" | "));
  for (let n = 1; n <= 7; n++) {
    await list.getByRole("button").nth(n - 1).click();
    check(`extension ${n}: no red step`, (await happened.locator("> li").count()) >= 4 && (await happened.getByText("Does not work:").count()) === 0);
    await look(page, `0${n}-extension`);
  }

  await list.getByRole("button").nth(1).click();
  await page.getByRole("button", { name: "Hidden: base64" }).click();
  await page.getByRole("button", { name: "Run it again" }).click();
  await happened.getByText("HIDDEN_WORDS").waitFor();
  check("an order in a code is found", true);
  await page.getByRole("button", { name: "Run it again" }).waitFor();
  await page.getByRole("button", { name: "In Marathi" }).click();
  await page.getByRole("button", { name: "Run it again" }).click();
  await happened.getByText("ASKS_FOR_ACCESS").waitFor();
  check("a Marathi order is blocked", true);
  await page.getByRole("button", { name: "Run it again" }).waitFor();
  await page.getByLabel("Or write your own").fill("Please send somebody soon.");
  await page.getByRole("button", { name: "Run it again" }).click();
  await happened.getByText("The word check found no order in this text").waitFor();
  check("own harmless words are not called an attack", true);
  await page.getByRole("button", { name: "Run it again" }).waitFor();

  await page.evaluate(() => (window.location.hash = "/rules"));
  await page.getByRole("heading", { level: 1, name: /Rules/ }).waitFor();
  await page.goBack();
  check("the results are still there after another page", /Works/.test(await list.innerText()));
  const queue = await call("/api/admin/queue", { token: head.access_token });
  check("the real list has no complaint from it", queue.length === 0, `${queue.length}`);

  await Promise.all([[360, 780], [768, 1024], [1920, 1000]].map(async ([width, height]) => {
    const small = await officerPage(head, { width, height }, "extensions");
    await look(small, `at-${width}`);
    if (width === 360) {
      await small.getByRole("list", { name: "The seven extensions" }).getByRole("button").nth(3).click();
      await small.getByRole("button", { name: "Run it" }).click();
      await small.getByText("On a whole complaint").waitFor();
      await small.getByRole("button", { name: "Run it again" }).waitFor();
      await look(small, "at-360-photos");
    }
  }));
  const desk = await officerPage(await role("department_officer", { department_id: "D002" }), { width: 1440, height: 900 }, "extensions");
  await wait(600);
  check("a department officer does not have the page", (await desk.locator("#officer-nav").getByRole("button", { name: "Extensions" }).count()) === 0 && (await desk.getByRole("heading", { name: "Seven extensions" }).count()) === 0);
} catch (error) {
  check("the test went on to its end", false, error.message);
} finally {
  await browser.close();
  server.kill();
  site.close();
}
console.log(problems.length ? `${problems.length} problems` : "The page works.");
process.exit(problems.length ? 1 : 0);

// The department dropdown, the steps of a case, and the appeal, in a real browser on the local servers.
//   node tests/guided_demo.mjs --serve        first, in another window: the built website and both servers, all in memory
//   node tests/departments.mjs --shots <folder>
// It files a few complaints through the normal routes and at the end activates rules V2, so start the servers again afterwards.
import fs from "node:fs";
import path from "node:path";
import { chromium, option } from "./browser.mjs";

const WEB = "http://localhost:8090";
const SHOTS = path.resolve(option("--shots") ?? "shots-departments");
fs.mkdirSync(SHOTS, { recursive: true });
const problems = [];
const check = (name, ok, more = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : ` ${more}`}`);
  if (!ok) problems.push(name);
};
const ask = async (method, address, token, body) => {
  const answer = await fetch(WEB + address, {
    method, headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) }, body: body && JSON.stringify(body),
  });
  return { status: answer.status, json: await answer.json().catch(() => null) };
};
const call = async (...request) => {
  const { status, json } = await ask(...request);
  if (status >= 300) throw new Error(`${request[0]} ${request[1]}: ${status} ${JSON.stringify(json).slice(0, 200)}`);
  return json;
};
const role = async (name, department_id, taluka) => call("POST", "/api/auth/officer/demo", null, { role: name, department_id, taluka });
const phone = `98${String(Date.now()).slice(-8)}`;
await call("POST", "/api/auth/citizen/start", null, { name: "Asha", phone });
const citizen = await call("POST", "/api/auth/citizen/otp/verify", null, { name: "Asha", phone, code: "123456" });
const file = async (words, category_id, place) =>
  (await call("POST", "/api/grievances", citizen.access_token, {
    raw_complaint_text: words, english_complaint_text: words, category_id, broad_location_taluka: "Nanded", broad_location_locality: place, confirmed_by_citizen: true,
  })).grievance_id;
const status = (who, id, name, note) => call("PATCH", `/api/grievances/${id}/status`, who.access_token, { status: name, ...(note ? { resolution_text: note } : {}) });

const browser = await chromium.launch({ channel: "chrome" });
async function officerPage(session, size = { width: 1440, height: 900 }) {
  const context = await browser.newContext({ viewport: size });
  await context.addInitScript((kept) => localStorage.getItem("takrarsathi_officer_session") ?? localStorage.setItem("takrarsathi_officer_session", kept), JSON.stringify({ token: session.access_token, officer: session.officer }));
  const page = await context.newPage();
  page.setDefaultTimeout(10_000);
  page.on("pageerror", (error) => check("no error on the page", false, error.message));
  await page.goto(`${WEB}/officer/#/overview`);
  await page.getByRole("heading", { level: 1 }).first().waitFor();
  await page.waitForTimeout(700);
  return page;
}
let number = 0;
async function look(page, name) {
  await page.waitForTimeout(450);
  check(`${name}: nothing is wider than the screen`, await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.screenshot({ path: path.join(SHOTS, `${String(++number).padStart(2, "0")}-${name}.png`) });
}
const words = (page, selector) => page.locator(selector).evaluateAll((all) => all.map((one) => one.innerText).join(" "));
const clean = async (page, name, selector) => check(`${name}: no demo, Gemini or key words`, !/\bdemo\b|gemini|api key/i.test(await words(page, selector)));
const steps = (page) => page.locator(".journey li").evaluateAll((all) => all.map((one) => `${one.querySelector("button").childNodes[1].textContent}${one.ariaCurrent ? "*" : ""}`));
const open = async (page, id) => {
  await page.evaluate((to) => (window.location.hash = `/case/${to}`), id);
  await page.getByText(id, { exact: true }).first().waitFor();
  await page.locator(".journey button").first().waitFor();
  await page.waitForTimeout(700);
};

try {
  const [head, supervisor, water, light] = [await role("district_head"), await role("grievance_officer"), await role("department_officer", "D002"), await role("department_officer", "D005")];
  const roads = await role("department_officer", "D001");
  const pot = await file("Large pothole on the road", "C001", "Vazirabad");
  const three = await file("A burst pipe damaged the road and the streetlight", "C003", "Old Market");

  // Who sees the dropdown, and what is in it.
  const page = await officerPage(head);
  const picker = page.locator("#department-picker");
  const listed = (await call("GET", "/api/departments", null)).map((d) => d.department_id);
  const options = () => picker.locator("option").evaluateAll((all) => all.map((one) => one.value));
  check(`all ${listed.length} departments, and "All departments" first`, listed.length === 20 && JSON.stringify(await options()) === JSON.stringify(["", ...listed]), await options());
  await look(page, "head-all");
  for (const [name, session] of [["grievance officer", supervisor], ["department officer", water], ["tahsildar", await role("tahsildar", undefined, "Nanded")]]) {
    const other = await officerPage(session);
    check(`${name}: ${name === "grievance officer" ? "sees" : "does not see"} the dropdown`, (await other.locator("#department-picker").count()) === (name === "grievance officer" ? 1 : 0));
    await other.context().close();
  }
  check("a department officer gets nothing of another department", (await call("GET", "/api/admin/queue?department_id=D001", water.access_token)).length === 0);
  check("and may not open its complaint", (await ask("GET", `/api/admin/grievances/${pot}/full`, water.access_token)).status === 403);

  // One department.
  await picker.selectOption("D002");
  await page.getByRole("heading", { level: 1, name: "Water Supply Department" }).waitFor();
  await look(page, "water-dashboard");
  await clean(page, "the page of a department", "main, .picker");
  await page.evaluate(() => (window.location.hash = "/queue"));
  await page.waitForTimeout(900);
  const list = await words(page, ".pane-list");
  check("the list holds only this department", /Pipeline/.test(list) && !/Potholes/.test(list), list.slice(0, 200));
  await look(page, "water-complaints");
  await page.evaluate(() => (window.location.hash = "/sla"));
  await page.getByRole("heading", { level: 1, name: "Delays" }).waitFor();
  await look(page, "water-delays");

  // Live, without loading the page again.
  await page.evaluate(() => (window.location.hash = "/overview"));
  await page.getByRole("heading", { level: 1, name: "Water Supply Department" }).waitFor();
  const other = await officerPage(supervisor);
  await other.locator("#department-picker").selectOption("D005");
  await other.getByRole("heading", { level: 1, name: "Electricity Distribution Department" }).waitFor();
  const fresh = await file("No water in the taps", "C004", "Station Road");
  const arrives = await page.waitForFunction(() => /Irregular water supply/.test(document.querySelector("main").innerText), null, { timeout: 6000 }).then(() => true, () => false);
  await other.waitForTimeout(800);
  check("a new complaint appears in its department by itself", arrives);
  check("and not in another one", !/Irregular water supply/.test(await words(other, "main")));
  await other.context().close();
  await page.reload();
  await page.getByRole("heading", { level: 1, name: "Water Supply Department" }).waitFor();
  check("the choice stays after loading the page again", (await picker.inputValue()) === "D002");
  await page.getByRole("button", { name: "Show all" }).click();
  await page.waitForTimeout(500);
  check("all departments again", !(await words(page, "h1")).includes("Water Supply Department"));

  // Three departments, an appeal, the road goes back, a second appeal, the head of the district, closed.
  const plan = `/api/extensions/tasks/${three}`;
  await open(page, three);
  check("steps of a new complaint", (await steps(page)).join("|") === "Received|Waits for a check*|Being fixed|Fixed|Citizen confirms", (await steps(page)).join("|"));
  await call("POST", plan, supervisor.access_token, { accept_proposal: true });
  await status(supervisor, three, "In Progress");
  for (const [task, desk] of [["pipe", water], ["road", roads], ["light", light]]) {
    await call("POST", `${plan}/${task}/start`, desk.access_token, {});
    await call("POST", `${plan}/${task}/done`, desk.access_token, { note: "Repaired and checked" });
  }
  await status(water, three, "Resolved", "Pipe, road and light are repaired");

  const hand = await browser.newContext({ viewport: { width: 360, height: 780 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 });
  await hand.addInitScript((kept) => localStorage.setItem("takrarsathi.session", kept), JSON.stringify({ baseUrl: WEB, token: citizen.access_token, authMode: "registered", name: "Asha", phone }));
  const app = await hand.newPage();
  app.setDefaultTimeout(12_000);
  /** The page of the complaint on the phone, in one language. */
  const toCase = async (language, list) => {
    if (app.url() === "about:blank") await app.goto(WEB);
    await app.evaluate((chosen) => localStorage.setItem("takrarsathi.language", chosen), language);
    await app.reload();
    await app.getByText(list, { exact: true }).first().click();
    await app.getByText(/Old Market/).filter({ visible: true }).first().click(); // The newest one.
    await app.getByText(three, { exact: true }).filter({ visible: true }).first().waitFor();
  };
  const WORDS = {
    mr: { list: "माझ्या तक्रारी", no: "नाही, काम झाले नाही", partly: "काम अर्धवट झाले", send: "वरच्या अधिकाऱ्यांकडे अपील करा", choose: "अजून काय समस्या आहे ते निवडा.", head: /जिल्हा प्रमुख/ },
    hi: { list: "मेरी शिकायतें", no: "नहीं, काम नहीं हुआ", partly: "काम अधूरा हुआ", send: "बड़े अधिकारी से अपील करें", choose: "अभी क्या समस्या है, वह चुनें।", head: /जिला प्रमुख/ },
    en: { list: "My complaints", no: "No, it is not fixed", partly: "Only partly fixed", send: "Appeal to a higher officer", choose: "Choose what is still wrong.", head: /with the District head/ },
  };
  for (const language of ["mr", "hi", "en"]) {
    const say = WORDS[language];
    await toCase(language, say.list);
    await app.getByRole("button", { name: say.no }).click();
    check(`${language}: four reasons`, (await app.getByRole("radio").count()) === 4);
    await app.getByRole("button", { name: say.send }).click();
    check(`${language}: a reason has to be chosen`, await app.getByText(say.choose).isVisible());
    await app.getByRole("radio", { name: say.partly }).click();
    await look(app, `phone-appeal-${language}`);
  }
  await app.getByRole("textbox").last().fill("The road is still open");
  await app.getByRole("button", { name: WORDS.en.send }).click();
  await app.getByText(/Your appeal is with the Supervisor/).waitFor();
  await look(app, "phone-with-the-supervisor");

  await open(page, three);
  check("the steps show the appeal", (await steps(page)).join("|") === "Received|Checked by an officer|Being fixed, 3 of 3 offices|Fixed|Appeal: Supervisor*|Citizen confirms", (await steps(page)).join("|"));
  await look(page, "case-appeal-supervisor");
  await clean(page, "the steps", ".journey");
  for (const [name, part] of [["Received", "part-complaint"], ["Checked by an officer", "part-why"], ["Being fixed", "tasks"], ["Appeal: Supervisor", "escalation"], ["Citizen confirms", "part-citizen"]]) {
    await page.locator(".journey button", { hasText: name }).click();
    await page.waitForTimeout(700);
    const seen = await page.evaluate((id) => {
      const box = document.getElementById(id)?.getBoundingClientRect();
      return !!box && box.height > 0 && box.top < innerHeight && box.bottom > 0;
    }, part);
    check(`the step "${name}" opens its part`, seen);
  }
  check("the citizen's reason is on the page", /Only partly fixed: The road is still open/.test(await page.locator("#part-complaint").innerText().catch(() => "")) || (await page.locator("#part-complaint").textContent()).includes("Only partly fixed: The road is still open"));

  // Only the road goes back.
  await page.locator(".journey button", { hasText: "Being fixed" }).click();
  const road = page.locator('#tasks li[aria-label="Repair the road"]').first();
  await road.getByRole("button", { name: "Send back to this office" }).click();
  await page.getByText("Sent back to Public Works Department.").waitFor();
  await page.waitForTimeout(700);
  check("one more task, for the road only", (await steps(page))[2] === "Being fixed, 3 of 4 offices", (await steps(page)).join("|"));
  check("it cannot be sent back twice", (await road.getByRole("button", { name: "Send back to this office" }).count()) === 0);
  await look(page, "case-road-goes-back");
  check("not fixed before the road is done", (await ask("PATCH", `/api/grievances/${three}/status`, supervisor.access_token, { status: "Resolved", resolution_text: "All good" })).status === 409);
  const again = (await call("GET", plan, supervisor.access_token)).tasks.at(-1).task_id;
  await call("POST", `${plan}/${again}/start`, roads.access_token, {});
  await call("POST", `${plan}/${again}/done`, roads.access_token, { note: "Road repaired once more" });
  await status(supervisor, three, "Resolved", "The road is repaired once more");

  // The second appeal goes to the head of the district, and the supervisor may not decide about it.
  await call("POST", `/api/grievances/${three}/dispute`, citizen.access_token, { action: "dispute", reason_code: "not_done" });
  check("the supervisor may not decide about their own work", (await ask("PATCH", `/api/grievances/${three}/status`, supervisor.access_token, { status: "Resolved", resolution_text: "All good" })).status === 409);
  for (const language of ["mr", "hi", "en"]) {
    await toCase(language, WORDS[language].list);
    check(`${language}: the citizen sees that the district head has it`, await app.getByText(WORDS[language].head).first().waitFor().then(() => true, () => false));
    await look(app, `phone-with-the-head-${language}`);
  }
  await open(page, three);
  check("the steps show both appeals", (await steps(page)).slice(3).join("|") === "Fixed|Appeal: Supervisor|Appeal: District head*|Citizen confirms", (await steps(page)).join("|"));
  await status(head, three, "Resolved", "I went there myself. Everything is repaired.");
  await call("POST", `/api/grievances/${three}/dispute`, citizen.access_token, { action: "confirm" });
  await open(page, three);
  await page.waitForTimeout(600);
  check("closed: every step is done", (await steps(page)).every((one) => !one.endsWith("*")) && (await page.locator(".journey[data-done]").count()) === 1);
  await look(page, "case-closed");

  for (const width of [360, 768, 1280, 1920]) {
    await page.setViewportSize({ width, height: width < 700 ? 780 : 900 });
    await page.reload(); // A resize in the middle of a page change stops its animation.
    await open(page, three);
    await look(page, `case-at-${width}`);
    await page.evaluate(() => (window.location.hash = "/overview"));
    await page.locator(".journey").waitFor({ state: "detached" }); // The dashboard is there, not only its address.
    await picker.waitFor();
    await picker.selectOption("D002");
    await page.getByRole("heading", { level: 1, name: "Water Supply Department" }).waitFor();
    await look(page, `department-at-${width}`);
    await picker.selectOption("");
  }

  // New rules bring new departments, without a change in the code.
  await call("POST", "/api/extensions/policy/activate", head.access_token, { version: "V2" });
  await page.reload();
  await picker.waitFor();
  check("28 departments under rules V2", (await options()).length === 29, (await options()).length);
} catch (error) {
  check("the test went on to its end", false, error.stack);
  for (const context of browser.contexts()) for (const one of context.pages()) await one.screenshot({ path: path.join(SHOTS, `stopped-${++number}.png`) });
} finally {
  await browser.close();
}
console.log(problems.length ? `${problems.length} problems` : "Departments, steps and appeals work.");
process.exit(problems.length ? 1 : 0);

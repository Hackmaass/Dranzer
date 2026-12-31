// How long does an officer wait for a new complaint? The list is open in a real browser, and a citizen files.
//   cd frontend/admin-web && VITE_API_BASE_URL=http://127.0.0.1:18557 npx vite build --outDir <folder>
//   node tests/live_queue.mjs --dist <folder>
import path from "node:path";
import { caller, chromium, option, serve, startServer, wait } from "./browser.mjs";

const [API, WEB] = ["http://127.0.0.1:18557", "http://localhost:18559"];
const MOST = 1500; // Milliseconds from the answer to the citizen to the line in the officer's list, without the way to a far database.
const CODE = "246810";
const [server, site] = [
  await startServer({ api: API, web: WEB, settings: { CITIZEN_OTP_PROVIDER: "mock", DEV_CITIZEN_MOCK_OTP: CODE } }),
  await serve(path.resolve(option("--dist")), WEB),
];
const call = caller(API);
const browser = await chromium.launch({ channel: "chrome" });
let bad = 0;
try {
  const head = await call("/api/auth/officer/demo", { method: "POST", body: { role: "district_head" } });
  const context = await browser.newContext();
  await context.addInitScript((kept) => localStorage.setItem("takrarsathi_officer_session", kept), JSON.stringify({ token: head.access_token, officer: head.officer }));
  const page = await context.newPage();
  await page.goto(`${WEB}/#/queue`);
  await page.locator("#officer-nav").waitFor();
  await wait(1500);
  const person = { name: "Asha", phone: "9876543210" };
  await call("/api/auth/citizen/start", { method: "POST", body: person });
  const { access_token: token } = await call("/api/auth/citizen/otp/verify", { method: "POST", body: { ...person, code: CODE } });
  for (const [n, text] of ["Large pothole on the road near the school", "Water pipe is leaking beside the market", "Street light is broken near the bus stand"].entries()) {
    const start = Date.now();
    await call("/api/grievances", { method: "POST", token, body: {
      raw_complaint_text: text, english_complaint_text: text, category_id: ["C001", "C003", "C009"][n], broad_location_taluka: "Nanded",
      broad_location_locality: `Ward ${n + 1}`, confirmed_by_citizen: true } });
    const answered = Date.now();
    await page.getByText(`Ward ${n + 1}, Nanded`).first().waitFor({ timeout: 10_000 });
    const shown = Date.now() - answered;
    console.log(`${shown <= MOST ? "ok  " : "FAIL"} complaint ${n + 1}: saved after ${answered - start} ms, on the officer's screen ${shown} ms later`);
    bad += shown > MOST;
    await wait(1200);
  }
} catch (error) {
  bad += 1;
  console.error(error.message);
  if (option("--shot")) await browser.contexts()[0]?.pages()[0]?.screenshot({ path: option("--shot") });
} finally {
  await browser.close();
  site.close();
  server.kill();
}
process.exit(bad ? 1 : 0);

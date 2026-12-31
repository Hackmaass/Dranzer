/** What both browser tests need: an own server with made-up data in memory, the built pages, and the browser. */
import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const driver = process.env.PLAYWRIGHT_CORE;
export const { chromium } = await import(driver ? pathToFileURL(path.join(driver, "index.mjs")).href : "playwright-core");

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
export const PASSCODE = "journey-officer-passcode";

export const option = (name) => {
  const at = process.argv.indexOf(name);
  return at < 0 ? undefined : process.argv[at + 1];
};
export const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
export function check(truth, message) {
  if (!truth) throw new Error(message);
}

/** Talks to the test server like the app or the dashboard does. */
export const caller = (api) => async (address, { token, method = "GET", body } = {}) => {
  const answer = await fetch(api + address, {
    method,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  check(answer.ok, `${method} ${address}: ${answer.status} ${await answer.clone().text()}`);
  return answer.status === 204 ? null : answer.json();
};

/** Never the live system: no database, no messages, and without `real` no AI either. */
export async function startServer({ api, web, real = false, settings = {} }) {
  const env = {
    ...process.env, PYTHONUTF8: "1", APP_ENV: "development", DATABASE_URL: "", SUPABASE_URL: "", NOTIFICATION_MODE: "mock",
    DEMO_OFFICER_PASSCODE: PASSCODE, ALLOWED_ORIGINS: web, PUBLIC_BASE_URL: "", LANGFUSE_PUBLIC_KEY: "",
    LANGFUSE_SECRET_KEY: "", WORK_ORDER_WEBHOOK_URL: "", TWILIO_VERIFY_SERVICE_SID: "", CITIZEN_OTP_PROVIDER: "twilio",
    ...(real ? {} : { GEMINI_API_KEY: "", SARVAM_API_KEY: "", ELEVENLABS_API_KEY: "" }),
    ...settings,
  };
  const backend = path.join(ROOT, "Backend");
  const python = path.join(backend, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
  const server = spawn(python, ["-m", "uvicorn", "app.main:app", "--port", new URL(api).port, "--log-level", "warning"], {
    cwd: backend, env, stdio: "inherit",
  });
  for (let i = 0; i < 80; i++) {
    if (await caller(api)("/api/health").catch(() => null)) return server;
    await wait(500);
  }
  server.kill();
  throw new Error("The server did not start.");
}

const KINDS = {
  ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".woff2": "font/woff2",
  ".ico": "image/x-icon", ".svg": "image/svg+xml", ".webp": "image/webp", ".json": "application/json",
};
/** The built pages, like Vercel serves them: every unknown address opens the app. */
export function serve(folder, web) {
  const site = http.createServer((request, response) => {
    const wanted = path.join(folder, decodeURIComponent(new URL(request.url, web).pathname));
    const file = wanted.startsWith(folder) && fs.existsSync(wanted) && fs.statSync(wanted).isFile() ? wanted : path.join(folder, "index.html");
    response.setHeader("Content-Type", KINDS[path.extname(file)] ?? "application/octet-stream");
    fs.createReadStream(file).pipe(response);
  });
  return new Promise((resolve) => site.listen(Number(new URL(web).port), "127.0.0.1", () => resolve(site)));
}

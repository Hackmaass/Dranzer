/** Draws the small stones of both apps again after a change in paint.ts: `node scripts/landing/bake.mjs` (esbuild comes from admin-web, Chrome from tests/browser.mjs). */
import { writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { chromium } from "../../../../Other_Files/tests/browser.mjs";

const here = (path) => fileURLToPath(new URL(path, import.meta.url));
const { build } = createRequire(here("../../../admin-web/package.json"))("esbuild");
const { outputFiles } = await build({ entryPoints: [here("paint.ts")], bundle: true, write: false, globalName: "paint", format: "iife" });
const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage();
await page.addScriptTag({ content: outputFiles[0].text });
const files = await page.evaluate(`Object.entries(paint.stones()).map(([name, el]) => [name, el.toDataURL("image/webp", 0.92).split(",")[1]])`);
for (const [name, data] of files)
  for (const folder of ["../../assets/stones", "../../../admin-web/public/stones"]) writeFileSync(here(`${folder}/${name}.webp`), Buffer.from(data, "base64"));
await browser.close();

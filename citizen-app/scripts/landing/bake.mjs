/** Paints public/landing and assets/stones again after a change in paint.ts: `node scripts/landing/bake.mjs` (esbuild comes from admin-web, Chrome from tests/browser.mjs). */
import { writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { chromium } from "../../../tests/browser.mjs";

const here = (path) => fileURLToPath(new URL(path, import.meta.url));
const { build } = createRequire(here("../../../admin-web/package.json"))("esbuild");
const { outputFiles } = await build({ entryPoints: [here("paint.ts")], bundle: true, write: false, globalName: "paint", format: "iife" });
const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage();
await page.addScriptTag({ content: outputFiles[0].text });
for (const [call, quality] of [["stonePaint(1024, 1652)", 0.86], ["soil(1024)", 0.72], ["asphalt(512)", 0.7], ["treeLine()", 0.6], ["wall(768)", 0.7], ["stones()", 0.86]]) {
  const files = await page.evaluate(`Object.entries(paint.${call}).map(([name, el]) => [name, el.toDataURL("image/webp", ${quality}).split(",")[1]])`);
  for (const [name, data] of files) writeFileSync(here(`../../${call === "stones()" ? "assets/stones" : "public/landing"}/${name}.webp`), Buffer.from(data, "base64"));
}
await browser.close();

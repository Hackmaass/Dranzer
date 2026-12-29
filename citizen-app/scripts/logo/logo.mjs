/** Paints every logo picture of the two apps from the SVGs of logo.py:  node logo.mjs <folder with the SVGs>  (needs Chrome and playwright-core) */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const driver = process.env.PLAYWRIGHT_CORE;
const { chromium } = await import(driver ? pathToFileURL(path.join(driver, "index.mjs")).href : "playwright-core");
const from = path.resolve(process.argv[2]);
const app = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const office = path.resolve(app, "../admin-web/public");

const PAINT = "#1B4DA6";
/** File, width, height, picture, how much of the height it fills, paint behind it. */
const PICTURES = [
  [`${app}/assets/icon.png`, 1024, 1024, "mark-light", 0.62, PAINT],
  [`${app}/assets/splash-icon.png`, 1024, 1024, "mark-light", 0.46, PAINT],
  [`${app}/assets/takrarsathi-logo.png`, 1024, 1024, "tile-round", 1],
  [`${app}/assets/android-icon-background.png`, 1024, 1024, null, 0, PAINT],
  [`${app}/assets/android-icon-foreground.png`, 1024, 1024, "mark-light", 0.46], // Android may cut everything outside the middle two thirds.
  [`${app}/assets/android-icon-monochrome.png`, 1024, 1024, "mark-white", 0.46],
  [`${app}/assets/favicon.png`, 64, 64, "tile-round", 1],
  [`${app}/assets/mark.png`, 192, 228, "mark-light", 1],
  [`${app}/assets/word.png`, 0, 228, "word-light", 1],
  [`${office}/favicon.png`, 64, 64, "tile-round", 1],
];

const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage();
for (const [file, wide, height, name, fill, paint] of PICTURES) {
  const svg = name ? fs.readFileSync(path.join(from, `${name}.svg`), "utf8") : "";
  const [, , w, h] = (svg.match(/viewBox="([^"]+)"/)?.[1] ?? "0 0 1 1").split(" ").map(Number);
  const width = wide || Math.round((height * w) / h);
  await page.setViewportSize({ width, height });
  await page.setContent(`<style>*{margin:0}body{display:grid;place-items:center;height:100vh;background:${paint ?? "transparent"}}svg{display:block;height:${fill * 100}vh}</style>${svg}`);
  await page.screenshot({ path: file, omitBackground: true });
}
fs.copyFileSync(path.join(from, "mark-light.svg"), `${office}/logo.svg`);
fs.copyFileSync(path.join(from, "word-light.svg"), `${office}/word.svg`);
await browser.close();

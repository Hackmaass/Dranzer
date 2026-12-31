/**
 * Government schemes, the helper and the profile in a real browser, at 360 x 800 and on a wide screen, in all three languages.
 * It starts its own server with made-up data in memory and without AI keys, and never talks to the live system.
 *
 *   node tests/schemes.mjs --web <folder> --shots <folder>
 *   --web    a browser build made with EXPO_PUBLIC_API_URL=http://127.0.0.1:18655
 */
import fs from "node:fs";
import path from "node:path";
import { check, chromium, option, serve, startServer } from "../../../Other_Files/tests/browser.mjs";

const API = "http://127.0.0.1:18655";
const WEB = "http://127.0.0.1:18656";
const SHOTS = path.resolve(option("--shots") ?? "schemes-shots");
fs.mkdirSync(SHOTS, { recursive: true });

const WORDS = {
  mr: { language: "मराठी", name: "तुमचं नाव (हवं तर)", phone: "मोबाईल नंबर", go: "पुढे जा", schemes: "सरकारी योजना", profile: "प्रोफाइल आणि सेटिंग्ज", start: "सुरू करा", next: "पुढे", other: "इतर", woman: "महिला", village: "गावात", yes: "हो", income: "₹21,000 पर्यंत", home: "स्वतःचं पक्कं घर", widow: "विधवा", no: "नाही", helper: "मदतनीसाला विचारा", ask: "योजनांबद्दल विचारा", send: "पाठवा", question: "घरकुल", pension: "श्रावणबाळ सेवा राज्य निवृत्तीवेतन", back: "मागे", likely: "लागू पडू शकते", forget: "माझी उत्तरं पुसा", keep: "माझी उत्तरं या फोनवर ठेवा", download: "माझी माहिती डाउनलोड करा", logOut: "लॉग आउट", chat: "चॅटवर परत", list: "माझ्या तक्रारी" },
  hi: { language: "हिन्दी", name: "आपका नाम (चाहें तो)", phone: "मोबाइल नंबर", go: "आगे बढ़ें", schemes: "सरकारी योजनाएँ", profile: "प्रोफ़ाइल और सेटिंग्स", start: "शुरू करें", next: "आगे", other: "अन्य", woman: "महिला", village: "गाँव में", yes: "हाँ", income: "₹21,000 तक", home: "अपना पक्का घर", widow: "विधवा", no: "नहीं", helper: "सहायक से पूछें", ask: "योजनाओं के बारे में पूछें", send: "भेजें", question: "आवास", pension: "श्रावणबाल सेवा राज्य पेंशन", back: "पीछे", likely: "लागू हो सकती है", forget: "मेरे जवाब मिटाएँ", keep: "मेरे जवाब इस फ़ोन पर रखें", download: "मेरा डेटा डाउनलोड करें", logOut: "लॉग आउट", chat: "चैट पर वापस", list: "मेरी शिकायतें" },
  en: { language: "English", name: "Your name (if you like)", phone: "Mobile number", go: "Continue", schemes: "Government schemes", profile: "Profile and settings", start: "Start", next: "Next", other: "Other", woman: "Woman", village: "Village", yes: "Yes", income: "Up to ₹21,000", home: "Own proper house", widow: "Widow", no: "No", helper: "Ask the helper", ask: "Ask about schemes", send: "Send", question: "house", pension: "Shravan Bal Seva Pension", back: "Back", likely: "May fit you", forget: "Delete my answers", keep: "Keep my answers on this device", download: "Download my data", logOut: "Log out", chat: "Back to the chat", list: "My complaints" },
};

async function run(browser, language, size) {
  const w = WORDS[language];
  const phone = size.width < 1000;
  const context = await browser.newContext({ viewport: size, hasTouch: phone, isMobile: phone, reducedMotion: "reduce", acceptDownloads: true });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(String(error)));
  const tap = (name, role = "button") => page.getByRole(role, { name, exact: true }).filter({ visible: true }).first().click();
  const shot = async (name) => {
    await page.waitForTimeout(350);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth);
    check(wide <= size.width, `${language} ${name} is ${wide} wide`);
    await page.screenshot({ path: path.join(SHOTS, `${language}-${size.width}-${name}.png`) });
  };
  const kept = () => page.evaluate(() => localStorage.getItem("takrarsathi.about") ?? sessionStorage.getItem("takrarsathi.about"));
  await page.goto(WEB);
  await page.getByRole("button", { name: w.language, exact: true }).click();
  await page.locator(".vp-report").click();
  await page.getByLabel(w.name).fill("Asha");
  await page.getByLabel(w.phone).fill("9876543210");
  await tap(w.go);
  await page.getByText("Asha").first().waitFor();
  await shot("1-chat");
  await tap(w.schemes);
  await page.getByText(w.pension).first().waitFor();
  await shot("2-schemes");

  await tap(w.start);
  await page.getByRole("textbox").filter({ visible: true }).fill("70");
  await shot("3-question");
  await tap(w.next);
  for (const answer of [w.other, w.woman, w.village, w.home, w.yes, w.income]) await tap(answer, "radio");
  await tap(w.widow, "checkbox");
  await shot("4-several");
  await tap(w.next);
  await tap(w.no, "radio");
  await page.getByText(w.likely, { exact: true }).first().waitFor();
  await shot("5-fitting");
  check(JSON.parse(await kept()).age === 70, "The answers are not kept on the device");

  await page.getByRole("button", { name: w.pension }).filter({ visible: true }).first().click();
  await page.getByText("1,500").filter({ visible: true }).first().waitFor();
  await shot("6-scheme");
  await tap(w.back);
  await tap(w.helper);
  await shot("7-helper");
  const field = page.getByRole("textbox", { name: w.ask }).filter({ visible: true });
  await field.fill(w.question);
  const answered = page.waitForResponse((r) => r.url() === `${API}/api/schemes/ask`);
  await tap(w.send);
  const said = await (await answered).json();
  check(said.cards.length, `No scheme for "${w.question}": ${JSON.stringify(said)}`);
  await page.getByText(said.text).first().waitFor();
  await shot("8-answer");
  // Without internet the words come back into the field.
  await context.route(`${API}/api/schemes/ask`, (route) => route.abort());
  await field.fill("abc");
  await tap(w.send);
  await page.waitForFunction((label) => [...document.querySelectorAll("input,textarea")].some((one) => one.getAttribute("aria-label") === label && one.value === "abc"), w.ask);

  await tap(w.profile);
  await shot("9-profile");
  const file = page.waitForEvent("download");
  await page.getByRole("button", { name: w.download }).click(); // Its explanation belongs to its name.
  const mine = JSON.parse(fs.readFileSync(await (await file).path(), "utf8"));
  check(mine.about.age === 70 && Array.isArray(mine.chat) && Array.isArray(mine.complaints), "The file with the own data is not complete");
  await tap(w.keep, "switch");
  check((await kept()) === null, "The answers are still kept after switching it off");
  await tap(w.keep, "switch");
  check(await kept(), "The answers are not kept after switching it on");
  await shot("10-privacy");
  await tap(w.forget);
  check((await kept()) === null, "The answers are not deleted");
  await tap(w.chat);
  if (phone) {
    await tap(w.list);
    await shot("11-list");
  }
  // The next person on this phone finds nothing.
  await tap(w.profile);
  await page.evaluate(() => [localStorage, sessionStorage].forEach((store) => store.getItem("takrarsathi.session") && store.setItem("takrarsathi.about", '{"age":70}')));
  await tap(w.logOut);
  await tap(w.logOut);
  await page.locator(".vp-report").waitFor();
  await page.waitForTimeout(200);
  check((await kept()) === null, "The answers stay after logging out");
  check(!errors.length, errors.join("\n"));
  await context.close();
  console.log(`${language} ${size.width}: ok`);
}

const server = await startServer({ api: API, web: WEB, settings: { SCHEME_WATCH_HOURS: "0" } });
const site = await serve(path.resolve(option("--web")), WEB);
const browser = await chromium.launch({ channel: "chrome" });
try {
  const all = await Promise.allSettled([
    ...Object.keys(WORDS).map((language) => run(browser, language, { width: 360, height: 800 })),
    run(browser, "en", { width: 1440, height: 900 }),
  ]);
  const wrong = all.filter((one) => one.status === "rejected");
  for (const one of wrong) console.error(one.reason);
  if (wrong.length) process.exitCode = 1;
} finally {
  await browser.close();
  site.close();
  server.kill();
}

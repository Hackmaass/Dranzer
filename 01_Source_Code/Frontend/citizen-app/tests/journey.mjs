/**
 * The whole journey in a real browser at phone size, 360 x 800, in Marathi, Hindi and English.
 *
 * It starts its own server with made-up data in memory, files complaints by text, photo and voice, loses the internet on
 * the way, follows each complaint, closes it, and takes pictures. It also asks a simple question and keeps the answer.
 * It never talks to the live system.
 *
 *   node tests/journey.mjs --shots <folder>          text and question, with the word rules, free
 *   node tests/journey.mjs --shots <folder> --real   with the AI keys from .env: text, photo, voice, and a whole
 *                                                    conversation by voice. About Rs 1 for each language.
 *   --web <folder>    use a browser build made earlier with EXPO_PUBLIC_API_URL=http://127.0.0.1:18555
 *   --photo <file>    a photo of a public problem, for the way "photo"
 *   --only mr,hi      these languages
 *   --ways text,talk  these ways: text, tile, question, unsent, photo, voice, talk
 *
 * Needs Google Chrome and `npm install --no-save playwright-core` (or PLAYWRIGHT_CORE=<folder of the package>).
 */
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import { caller, check, chromium, option, PASSCODE, ROOT, serve, startServer, wait } from "../../../Other_Files/tests/browser.mjs";

const APP = path.join(ROOT, "Frontend/citizen-app");
const API = "http://127.0.0.1:18555";
const WEB = "http://127.0.0.1:18556";
const call = caller(API);

const WORDS = {
  mr: {
    menu: "प्रोफाइल आणि सेटिंग्ज", logOut: "लॉग आउट", deleted: /तर तो पुसला जाईल/,
    saved: /हे इथे जपून ठेवलं आहे/, reminder: "अजून तुमच्या उत्तराची वाट", remindedOn: /शेवटची आठवण/,
    language: "मराठी", name: "तुमचं नाव (हवं तर)", phone: "मोबाईल नंबर", go: "पुढे जा", type: "इथे लिहा", send: "पाठवा",
    list: "माझ्या तक्रारी", back: "चॅटवर परत", arrow: "मागे", more: "अधिक पाहा", landmark: "हनुमान मंदिराच्या मागे", noNet: "इंटरनेट नाही", closed: "बंद",
    problem: "आमच्या गावात शाळेजवळचे रस्त्यावरचे दिवे बंद आहेत", place: "तरोडा गाव, नांदेड", since: "चार दिवस झाले",
    status: "माझ्या तक्रारीचं काय झालं?", speak: "बोलून सांगा", talk: "माझ्याशी बोला", stopTalk: "बोलणं थांबवा", photo: "फोटो",
    tile: "रस्त्यावरचा दिवा बंद", daysLeft: "दिवस बाकी",
    elsewhere: "नाही, दुसरीकडे आहे", yes: "हो, बरोबर आहे, नोंदवा", taluka: "नांदेड तालुका",
    both: "रस्त्यावरचा दिवा बंद आहे आणि कुणीतरी घरापर्यंत माझा पाठलाग करतं", onlyLight: "शाळेजवळचा रस्त्यावरचा दिवा बंद आहे", secret: "पाठलाग", reads: "कार्यालय हे वाचेल", proof: "फक्त पुरावा म्हणून जोडा", describe: "AI ला वर्णन करू द्या", other: "English", track: "माझी तक्रार पाहा",
    question: "रस्त्यावरचे खड्डे कोणता विभाग बघतो?", answer: "सार्वजनिक बांधकाम विभाग",
    realQuestion: "पाण्याची तक्रार कोणता विभाग बघतो?", realAnswer: "पाणीपुरवठा विभाग", moment: "एक मिनिट हं, बघतो.",
  },
  hi: {
    menu: "प्रोफ़ाइल और सेटिंग्स", logOut: "लॉग आउट", deleted: /तो वह मिट जाएगा/,
    saved: /यह यहाँ सुरक्षित रखा है/, reminder: "अब भी आपके जवाब का इंतज़ार", remindedOn: /पिछली बार याद दिलाया/,
    language: "हिन्दी", name: "आपका नाम (चाहें तो)", phone: "मोबाइल नंबर", go: "आगे बढ़ें", type: "यहाँ लिखें", send: "भेजें",
    list: "मेरी शिकायतें", back: "चैट पर वापस", arrow: "पीछे", more: "और देखें", landmark: "हनुमान मंदिर के पीछे", noNet: "इंटरनेट नहीं है", closed: "बंद",
    problem: "स्कूल के पास सड़क की लाइट बंद है", place: "तरोडा गाँव, नांदेड", since: "चार दिन से",
    status: "मेरी शिकायत का क्या हुआ?", speak: "बोलकर बताइए", talk: "मुझसे बात करें", stopTalk: "बातचीत बंद करें", photo: "फ़ोटो",
    tile: "सड़क की लाइट बंद", daysLeft: "दिन बाकी",
    elsewhere: "नहीं, कहीं और है", yes: "हाँ, ठीक है, दर्ज कर दीजिए", taluka: "नांदेड तालुका",
    both: "सड़क की बत्ती बंद है और कोई घर तक मेरा पीछा करता है", onlyLight: "स्कूल के पास की सड़क की बत्ती बंद है", secret: "पीछा", reads: "दफ़्तर यह पढ़ेगा", proof: "सिर्फ़ सबूत के तौर पर जोड़ें", describe: "AI को वर्णन करने दें", other: "English", track: "मेरी शिकायत देखिए",
    question: "सड़क के गड्ढे कौन सा विभाग देखता है?", answer: "लोक निर्माण विभाग",
    realQuestion: "पानी की शिकायत कौन सा विभाग देखता है?", realAnswer: "जल आपूर्ति विभाग", moment: "एक मिनट, देखता हूँ।",
  },
  en: {
    menu: "Profile and settings", logOut: "Log out", deleted: /it is deleted/,
    saved: /This is saved here/, reminder: "still waiting for your answer", remindedOn: /Last reminder/,
    language: "English", name: "Your name (if you like)", phone: "Mobile number", go: "Continue", type: "Type here", send: "Send",
    list: "My complaints", back: "Back to the chat", arrow: "Back", more: "See more", landmark: "Behind the Hanuman temple", noNet: "No internet", closed: "Closed",
    problem: "The street lights near the school are off", place: "Taroda village, Nanded", since: "for four days",
    status: "What happened to my complaint?", speak: "Speak", talk: "Talk with me", stopTalk: "Stop talking", photo: "Photo",
    tile: "Street light off", daysLeft: "days left",
    elsewhere: "No, it is somewhere else", yes: "Yes, that is right, register it", taluka: "Nanded taluka",
    both: "The streetlight is broken and someone follows me home", onlyLight: "The street light near the school is off", secret: "follows", reads: "The office reads", proof: "Attach as proof only", describe: "Let the AI describe it", other: "हिन्दी", track: "Track my complaint",
    question: "Which department repairs potholes?", answer: "Public Works Department",
    realQuestion: "Which department looks after water complaints?", realAnswer: "Water Supply Department", moment: "One moment, please.",
  },
};

const REAL = process.argv.includes("--real");
const SHOTS = path.resolve(option("--shots") ?? path.join(os.tmpdir(), "takrarsathi-journey"));
const LANGUAGES = option("--only")?.split(",") ?? Object.keys(WORDS);
const PHOTO = option("--photo");
const WAYS = option("--ways")?.split(",") ?? (REAL ? ["text", "tile", "question", ...(PHOTO ? ["photo"] : []), "voice", "talk"] : ["text", "tile", "question", "unsent", "separate"]);

/** Taps and types like a person, and knows from the server's answer which question is open. */
class Person {
  last = null;

  constructor(page, words) {
    this.page = page;
    this.words = words;
    page.on("response", async (response) => {
      if (response.url().split("?")[0] !== `${API}/api/chat` || response.request().method() !== "POST" || !response.ok()) return;
      this.last = (await response.json()).messages.at(-1);
    });
  }

  async answered(before) {
    for (let i = 0; i < 400; i++) {
      if (this.last && this.last.id !== before && !this.last.needs) {
        await this.page.getByText(this.last.text).last().waitFor();
        return this.last;
      }
      await wait(100);
    }
    throw new Error("No answer came");
  }

  async write(text) {
    const before = this.last?.id;
    await this.page.getByLabel(this.words.type).fill(text);
    await this.page.getByRole("button", { name: this.words.send, exact: true }).click();
    return this.answered(before);
  }

  async tap(id, { andWait = true } = {}) {
    const before = this.last.id;
    const button = this.last.buttons.find((b) => b.id.split(":")[0] === id);
    check(button, `No button "${id}" on: ${JSON.stringify(this.last)}`);
    await this.page.getByRole("button", { name: button.label, exact: true }).last().click();
    return andWait ? this.answered(before) : undefined;
  }

  ids() {
    return (this.last?.buttons ?? []).map((b) => b.id.split(":")[0]);
  }

  /** The chat looks for news every 20 seconds, and at once when the person comes back to it. */
  async comesBack(wanted) {
    await this.page.getByRole("button", { name: this.words.list }).click(); // Not exact: a number stands beside the words when the citizen has to answer.
    const news = this.page.waitForResponse((r) => r.url().startsWith(`${API}/api/chat`) && r.request().method() === "GET");
    await this.page.getByRole("button", { name: this.words.back, exact: true }).click();
    this.last = (await (await news).json()).messages.at(-1);
    check(this.ids().includes(wanted), `No news with "${wanted}": ${JSON.stringify(this.last)}`);
    await this.page.getByText(this.last.text).last().waitFor();
    await this.page.waitForTimeout(300);
  }
}

/** What a person says to the question that is open. */
function reply(person) {
  const { words, last } = person;
  const ids = person.ids();
  if (!last) return words.problem;
  if (last.draft) return words.yes;
  if (ids.includes("pick")) return last.buttons[0].label; // The AI chose this question itself.
  if (ids.includes("here") && ids.includes("elsewhere")) return words.elsewhere;
  if (ids.includes("days")) return words.since;
  if (ids.some((id) => id === "taluka")) return words.taluka;
  return words.place;
}

/** The words as sound, spoken by the server's own voice. Kept in the folder, so a second run costs nothing. */
async function spoken(text, language, token) {
  const name = Buffer.from(text).toString("base64url").slice(0, 60);
  const file = path.join(SHOTS, `voice-${language}-${name}.mp3`);
  if (!fs.existsSync(file)) {
    const answer = await fetch(`${API}/api/tts`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ text, language }),
    });
    check(answer.ok, `No voice for the test: ${answer.status}`);
    fs.writeFileSync(file, Buffer.from(await answer.arrayBuffer()));
  }
  return fs.readFileSync(file).toString("base64");
}

/** Replaces the microphone: each time the app starts to listen, it hears the next thing this person says. */
const MICROPHONE = `
  window.played = [];
  const play = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function () {
    window.played.push(this.src);
    return play.call(this);
  };
  navigator.mediaDevices.getUserMedia = async () => {
    const context = new AudioContext();
    const out = context.createMediaStreamDestination();
    const sound = await window.nextWords();
    if (sound) {
      const bytes = Uint8Array.from(atob(sound), (c) => c.charCodeAt(0));
      const source = context.createBufferSource();
      source.buffer = await context.decodeAudioData(bytes.buffer);
      source.connect(out);
      source.start(context.currentTime + 0.6);
      window.wordsEnd = Date.now() + (source.buffer.duration + 0.9) * 1000;
    }
    return out.stream;
  };
`;

async function start(page, language, way) {
  const words = WORDS[language];
  const person = new Person(page, words);
  person.language = language;
  person.shot = (name) => page.screenshot({ path: path.join(SHOTS, `${language}-${way}-${name}.png`) });
  person.fits = async (where) => {
    const wide = await page.evaluate(() => document.documentElement.scrollWidth);
    check(wide <= 360, `${where} is ${wide} wide`);
  };
  person.token = () =>
    page.evaluate(() => JSON.parse(localStorage.getItem("takrarsathi.session") || sessionStorage.getItem("takrarsathi.session")).token);
  await page.goto(WEB);
  await page.getByRole("button", { name: words.language, exact: true }).click();
  // Reporting and tracking are the first things on a phone, and neither waits for the 3D map.
  for (const name of [".vp-report", ".vp-track"]) {
    const box = await page.locator(name).boundingBox();
    check(box && box.y + box.height <= 640 && box.height >= 48, `${name} is not on the first screen: ${JSON.stringify(box)}`);
  }
  await person.shot("0-front");
  await page.locator(".vp-track").click();
  await page.locator(".vp-note").waitFor();
  await person.shot("0-track");
  await page.locator(".vp-form > div:first-child button").click();
  const tracks = way === "unsent"; // One of the ways comes in by "Track my complaint".
  await page.locator(tracks ? ".vp-track" : ".vp-report").click(); // The form waits behind both buttons of the front page.
  await page.getByLabel(words.name).fill("Asha");
  await page.getByLabel(words.phone).fill("9876543210");
  await person.fits("The start screen");
  await person.shot("1-start");
  // The style sheet of the front page once wiped the paint off this button.
  const paint = await page.getByRole("button", { name: words.go, exact: true }).evaluate((button) => getComputedStyle(button).backgroundColor);
  check(paint === "rgb(17, 31, 25)", `The button of the form is painted ${paint}`);
  await page.getByRole("button", { name: words.go, exact: true }).click();
  if (tracks) {
    await page.getByRole("heading", { name: words.list }).first().waitFor();
    await person.shot("2-list-first");
    await page.getByRole("button", { name: words.back, exact: true }).click();
  }
  await page.getByText("Asha").first().waitFor();
  await page.waitForTimeout(400);
  await person.shot("2-hello");
  return person;
}

async function speakOnce(person) {
  const { page, words } = person;
  const before = person.last?.id;
  await page.getByRole("button", { name: words.speak, exact: true }).click();
  await page.waitForFunction(() => window.wordsEnd && Date.now() > window.wordsEnd);
  await page.evaluate(() => (window.wordsEnd = 0));
  await page.getByRole("button", { name: words.send, exact: true }).click();
  return person.answered(before);
}

async function tell(person, way) {
  const { page, words } = person;
  if (way === "photo") {
    const chooser = page.waitForEvent("filechooser");
    await page.getByRole("button", { name: words.photo, exact: true }).click();
    await (await chooser).setFiles(PHOTO);
    await page.getByRole("button", { name: words.describe, exact: true }).click();
    await person.answered(undefined);
    await person.shot("3-photo");
    if (person.ids().includes("yes")) await person.tap("yes");
    else await person.write(words.problem);
  } else if (way === "voice") await speakOnce(person);
  else if (way === "tile") {
    await page.getByRole("button", { name: words.tile, exact: true }).click(); // One of the six common problems.
    await person.answered(undefined);
    check(!(await page.getByRole("button", { name: words.tile, exact: true }).count()), "The tiles stay after the first message");
  } else await person.write(words.problem);
  for (let i = 0; i < 8 && !person.last.draft; i++) {
    if (i === 0) await person.shot("3-question");
    if (way === "voice") await speakOnce(person);
    else if (person.ids().includes("pick")) await person.tap("pick");
    else if (person.ids().includes("elsewhere")) await person.tap("elsewhere");
    else if (person.ids().includes("taluka")) await person.tap("taluka");
    else await person.write(reply(person));
  }
  check(person.last.draft, `No summary: ${JSON.stringify(person.last)}`);
  await person.fits("The summary");
  const card = person.last.draft;
  if (!REAL || card.kind) await person.page.getByText(card.kind, { exact: true }).last().waitFor();
  check(card.urgency || REAL, `The card shows no urgency: ${JSON.stringify(card)}`);
  await person.shot("4-summary");
}

/** One tap on "Talk with me", then only the voice until the complaint is registered and the microphone is off again. */
async function talk(person) {
  const { page, words } = person;
  // The first answer takes long. The helper bridges it with a short sentence.
  const moment = await spoken(words.moment, person.language, await person.token());
  let slow = true;
  await page.route(`${API}/api/chat`, async (route) => {
    if (slow && route.request().method() === "POST") {
      slow = false;
      await wait(3_500);
    }
    await route.continue();
  });
  await page.getByRole("button", { name: words.talk, exact: true }).click();
  const deadline = Date.now() + 240_000;
  let pictures = 0;
  while (!person.last?.case && Date.now() < deadline) {
    await wait(400);
    if (person.last && pictures === 0) {
      pictures = 1;
      await person.shot("3-talking");
    }
  }
  check(person.last?.case, `Not filed by voice: ${JSON.stringify(person.last)}`);
  const played = await page.evaluate(() => window.played);
  check(played.filter((sound) => sound.endsWith(moment)).length > 0, "A long wait was silent");
  await page.getByRole("button", { name: words.stopTalk, exact: true }).click();
  await page.getByRole("button", { name: words.talk, exact: true }).waitFor();
}

/** A question from the official list: answered at once, kept after the yes, and closed by the person. */
async function question(person) {
  const { page, words } = person;
  await person.write(REAL ? words.realQuestion : words.question); // The word rules do not guess about "water".
  check(person.last.text.includes(REAL ? words.realAnswer : words.answer), `Not answered: ${JSON.stringify(person.last)}`);
  const token = await person.token();
  check((await call("/api/grievances/my", { token })).length === 0, "Saved without a yes");
  await person.shot("3-answer");
  await person.tap("yes");
  if (person.ids().includes("taluka")) await person.tap("taluka");
  const [kept] = await call("/api/grievances/my", { token });
  check(kept?.status === "Auto-Resolved", `Not kept: ${JSON.stringify(kept)}`);
  await page.waitForTimeout(300);
  await person.fits("The answer");
  await person.shot("4-kept");
  await person.tap("helped");
  const [closed] = await call("/api/grievances/my", { token });
  check(closed.status === "Closed", `Status is ${closed.status}`);
  await page.waitForTimeout(300);
  await person.shot("5-closed");
  return `${kept.grievance_id} (${kept.category_id})`;
}

/** A light and a threat in one sentence: help first, the report stays protected, and the light goes alone when the person wants it. */
async function separate(person) {
  const { page, words } = person;
  const toCard = async () => {
    for (let i = 0; i < 6 && !person.last.draft; i++) await person.tap(["taluka", "elsewhere", "unknown"].find((id) => person.ids().includes(id)));
    check(person.last.draft, "No card");
    return person.last.draft;
  };
  await person.write(words.both);
  check(person.last.help.some((help) => help.number === "112"), "No help number in the first answer");
  await person.shot("3-help-first");
  check((await toCard()).private, "Not protected");
  await person.tap("yes");
  check(person.ids().join() === "separate", `Buttons after the report: ${person.ids()}`);
  await person.shot("4-offer");
  const token = await person.token();
  const mine = () => call("/api/grievances/my", { token });
  check((await mine()).length === 1, "A second request was filed by itself");
  await person.tap("separate");
  await person.write(words.onlyLight);
  const card = await toCard();
  check(card.sent && card.name_hidden && !card.private && !card.sent.includes(words.secret), `The card: ${JSON.stringify(card)}`);
  await page.getByText(words.reads).last().waitFor();
  await person.shot("5-what-they-read");
  await person.fits("The card of the separate request");
  await person.tap("yes");
  const cases = await mine();
  check(cases.length === 2 && cases.filter((c) => c.sensitive).length === 1, `Cases: ${cases.map((c) => c.sensitive)}`);
  return "help first, the report protected, and the light filed on its own";
}

/** Words and a photo without internet: both are there after a restart, in order, encrypted, sent once, and gone after "Log out". */
async function unsent(person) {
  const { page, words } = person;
  const blocked = `${API}/**`;
  const rows = () => page.evaluate(() => new Promise((resolve) => {
    const request = indexedDB.open("takrarsathi-outbox-v1", 1);
    request.onsuccess = () => {
      const all = request.result.transaction("unsent").objectStore("unsent").getAll();
      all.onsuccess = () => {
        request.result.close();
        resolve(all.result.map((row) => ({ keys: Object.keys(row).sort().join(), text: new TextDecoder().decode(row.data) })));
      };
    };
  }));
  const until = async (count) => {
    for (let i = 0; i < 100; i++, await wait(100)) if ((await rows()).length === count) return;
    throw new Error(`${(await rows()).length} messages are kept, not ${count}`);
  };
  const write = async (text) => {
    await page.getByLabel(words.type).fill(text);
    await page.getByRole("button", { name: words.send, exact: true }).click();
  };
  const token = await person.token();
  await page.context().route(blocked, (route) => route.abort());
  await write(words.problem);
  const picture = Buffer.from(await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 80;
    canvas.getContext("2d").fillRect(10, 10, 40, 40);
    return canvas.toDataURL("image/png").split(",")[1];
  }), "base64");
  const chooser = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: words.photo, exact: true }).click();
  await (await chooser).setFiles({ name: "photo.png", mimeType: "image/png", buffer: picture });
  await page.getByRole("button", { name: words.proof, exact: true }).waitFor();
  await person.shot("3-photo-choice");
  check((await rows()).length === 1, "The photo was kept before the person chose what may happen with it");
  await page.getByRole("button", { name: words.proof, exact: true }).click();
  await until(2);
  for (const row of await rows()) check(row.keys === "at,data,id,iv,scope" && !row.text.includes(words.problem) && !row.text.includes("data:image"), "The outbox can be read");

  const sent = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().startsWith(`${API}/api/chat`)) sent.push(request.postDataJSON());
  });
  await page.reload();
  await page.getByText(words.problem).first().waitFor();
  await person.shot("3-both-waiting");
  // Another language before the internet returns: what waits keeps the language it was said in.
  await page.getByRole("button", { name: words.menu, exact: true }).click();
  await page.getByRole("radio", { name: words.other, exact: true }).click();
  await page.context().unroute(blocked);
  await until(0);
  const arrived = [...new Map(sent.map((body) => [body.message_id, body])).values()];
  check(arrived.length === 2 && arrived[0].text === words.problem && arrived[1].attachment_id, `Sent: ${JSON.stringify(arrived)}`);
  check(arrived.every((body) => body.language === person.language && !("lat" in body)), `Language or place changed: ${JSON.stringify(arrived)}`);
  check(arrived[1].describe_photo === false, "The AI may look at a photo that is only proof");
  await page.getByRole("radio", { name: words.language, exact: true }).click();
  await page.getByRole("button", { name: words.back, exact: true }).click(); // From the profile to the chat.
  const said = (await call("/api/chat?language=en", { token })).messages.filter((m) => m.from === "me").map((m) => m.id);
  check(arrived.every(({ message_id }) => said.filter((id) => id === message_id).length === 1), `In the chat: ${said}`);

  await page.context().route(blocked, (route) => route.abort());
  await write(words.landmark);
  await until(1);
  await page.getByRole("button", { name: words.menu, exact: true }).click();
  await page.getByRole("button", { name: words.logOut, exact: true }).click();
  await page.getByText(words.deleted).waitFor();
  await person.shot("4-log-out");
  await page.getByRole("button", { name: words.logOut, exact: true }).click();
  await page.locator(".vp-report").waitFor();
  await until(0);
  await page.context().unroute(blocked);
  return "2 messages, the third one was deleted with the login";
}

async function register(person) {
  const { page, words } = person;
  // The internet goes away exactly when the person says yes. The yes waits, and files once.
  const before = person.last.id;
  await page.context().setOffline(true);
  await person.tap("yes", { andWait: false });
  await page.getByText(words.noNet).first().waitFor();
  await person.shot("5-no-internet");
  // The app is closed and opened again before the internet is back. The page itself loads, the service does not answer.
  await page.context().route(`${API}/**`, (route) => route.abort());
  await page.context().setOffline(false);
  await page.reload();
  await page.getByText(words.saved).waitFor();
  await person.shot("5-opened-again");
  await page.context().unroute(`${API}/**`);
  await person.answered(before);
  check(person.last.case, `Not filed: ${JSON.stringify(person.last)}`);
}

async function followAndClose(person) {
  const { page, words } = person;
  const filed = person.last.case;
  await page.waitForTimeout(300);
  await person.shot("6-filed");
  const token = await person.token();
  const mine = await call("/api/grievances/my", { token });
  check(mine.length === 1, `Filed ${mine.length} times`);
  check(REAL || mine[0].category_id === "C009", `Filed as ${mine[0].category_id}`);
  await page.getByText(words.daysLeft, { exact: true }).last().waitFor(); // The milestone.

  await person.write(words.status);
  check(person.last.case?.grievance_id === filed.grievance_id, `Not followed: ${JSON.stringify(person.last)}`);

  const login = { username: "collector", password: PASSCODE };
  const officer = (await call("/api/auth/officer/login", { method: "POST", body: login })).access_token;
  // The officer needs one detail. The question appears by itself, and the answer reaches the officer.
  await call(`/api/admin/grievances/${filed.grievance_id}/ask`, { method: "POST", token: officer, body: { about: "place" } });
  await person.comesBack("unknown");
  await person.shot("7-officer-asks");
  await person.write(words.landmark);
  const { grievance } = await call(`/api/admin/grievances/${filed.grievance_id}/full`, { token: officer });
  check(grievance.broad_location_locality.includes(words.landmark), `The officer reads: ${grievance.broad_location_locality}`);

  await call(`/api/grievances/${filed.grievance_id}/status`, {
    method: "PATCH", token: officer, body: { status: "Resolved", resolution_text: "The repair is done and was checked." },
  });
  await person.comesBack("fixed"); // Nobody has to ask "What happened to my complaint?"
  await person.shot("8-is-it-fixed");
  // A day of silence: one reminder in the chat, with the same buttons, and one on the complaint.
  await call("/api/extensions/clock", { method: "POST", token: officer, body: { advance_hours: 25 } });
  await person.comesBack("fixed");
  check(person.last.text.includes(words.reminder), `No reminder: ${JSON.stringify(person.last)}`);
  await person.shot("8-reminded");
  await page.getByRole("button", { name: words.list }).click();
  await page.getByText(words.remindedOn).waitFor();
  await person.fits("The reminder in the list");
  await person.shot("8-reminded-list");
  await page.getByRole("button", { name: words.back, exact: true }).click();
  await call("/api/extensions/clock", { method: "POST", token: officer, body: { reset: true } });
  await person.tap("fixed");
  const closed = (await call("/api/grievances/my", { token }))[0];
  check(closed.status === "Closed", `Status is ${closed.status}`);
  await page.waitForTimeout(300);
  await person.shot("9-closed");

  await page.getByRole("button", { name: words.list, exact: true }).click();
  await page.getByText(words.closed, { exact: true }).last().waitFor();
  await page.waitForTimeout(300);
  await person.fits("The list");
  await person.shot("10-my-complaints");
  // The arrow goes one step back: to the list from a complaint of the list, and to the chat from a complaint of the chat.
  const arrow = page.getByRole("button", { name: words.arrow, exact: true }), number = page.getByText(filed.grievance_id, { exact: true });
  const heading = page.getByRole("heading", { name: words.list, exact: true });
  await page.locator("[role=main]").getByRole("button").filter({ hasText: words.landmark }).first().click();
  await heading.waitFor({ state: "detached" });
  await person.shot("11-complaint");
  check(!(await page.getByText("C009", { exact: true }).count()), "A code stands where the name of the problem belongs");
  await arrow.click();
  await heading.waitFor();
  check(!(await arrow.count()), "The list is a place of its own and needs no Back arrow");
  await page.getByRole("button", { name: words.back, exact: true }).click();
  await page.getByLabel(words.type).waitFor();
  check(!(await arrow.count()), "The chat has a Back arrow that leads nowhere");
  await page.getByRole("button", { name: words.more, exact: true }).last().click();
  await arrow.click();
  await page.getByLabel(words.type).waitFor();
  check(!(await heading.count()), "Back from a complaint of the chat went to the list");
  check(await number.last().isVisible(), "The chat is not as it was");
  await page.reload();
  await page.getByText(words.status).first().waitFor(); // The conversation is still there.
  return `${filed.grievance_id} (${mine[0].category_id}, ${mine[0].broad_location_locality})`;
}

async function journey(page, language, way) {
  let person = null;
  await page.exposeFunction("nextWords", async () =>
    !person || person.last?.case ? "" : spoken(reply(person), language, await person.token())
  );
  await page.addInitScript(MICROPHONE);
  person = await start(page, language, way);
  if (way === "question") return question(person);
  if (way === "unsent") return unsent(person);
  if (way === "separate") return separate(person);
  if (way === "talk") await talk(person);
  else {
    await tell(person, way);
    await register(person);
  }
  return followAndClose(person);
}

fs.mkdirSync(SHOTS, { recursive: true });
let web = option("--web");
if (!web) {
  web = path.join(SHOTS, "web");
  const built = spawnSync(`npx expo export --platform web --output-dir "${web}"`, {
    cwd: APP, shell: true, stdio: "inherit", env: { ...process.env, EXPO_PUBLIC_API_URL: API, CI: "1" },
  });
  check(built.status === 0, "The browser build failed.");
}
const site = await serve(path.resolve(web), WEB);
const server = await startServer({ api: API, web: WEB, real: REAL });
let failed = 0;
try {
  const browser = await chromium.launch({ channel: "chrome" });
  const walk = async (language, way) => {
    const context = await browser.newContext({
      viewport: { width: 360, height: 800 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true,
    });
    const page = await context.newPage();
    page.setDefaultTimeout(20_000);
    const faults = [];
    page.on("pageerror", (error) => faults.push(String(error)));
    try {
      const began = Date.now();
      const result = await journey(page, language, way);
      check(!faults.length, faults.join("\n"));
      console.log(`${language} by ${way}: ${way === "unsent" ? "kept and sent" : way === "question" ? "answered, kept and closed" : "filed, followed and closed"} ${result} in ${Math.round((Date.now() - began) / 1000)} s`);
    } catch (error) {
      failed += 1;
      await page.screenshot({ path: path.join(SHOTS, `${language}-${way}-FAILED.png`) });
      console.log(`${language} by ${way}: FAILED ${String(error).slice(0, 900)} ${faults.join("\n")}`);
    }
    await context.close();
  };
  // One after the other: all of them report the same street light, and a repair settles every open report of one problem.
  for (const language of LANGUAGES) for (const way of WAYS) await walk(language, way);
  await browser.close();
} finally {
  server.kill();
  site.close();
}
process.exit(failed ? 1 : 0);

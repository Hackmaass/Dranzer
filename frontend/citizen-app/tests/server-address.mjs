/** Which server does the phone app talk to? The sslip.io name often fails to resolve on some networks. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
const WEBSITE = "https://www.takraarsathi.in";

assert.equal(JSON.parse(read("eas.json")).build.preview.env.EXPO_PUBLIC_API_URL, WEBSITE, "the Android build");
assert.match(read("src/api/client.ts"), new RegExp(`PRODUCTION_COMMAND_CENTRE_URL = "${WEBSITE}"`), "the address without a setting");
assert.doesNotMatch(
  read("src/context/CitizenAuthContext.tsx"), /^\s*setBaseUrl\(saved/m, "an old saved address must not outlive an app update"
);
console.log("3 server address checks passed");

/**
 * The guided demo: these pages talk to a second server with made-up cases, for this browser tab only.
 * It begins at "#/demo". The login of a real officer is kept under another name and is never touched.
 */
const FLAG = "takrarsathi_guided";
const asked = () => window.location.hash === "#/demo";
if (asked()) sessionStorage.setItem(FLAG, "1");

export const GUIDED = sessionStorage.getItem(FLAG) === "1";
export const GUIDED_API = "/api/demo";

/** The official records call some officers and systems "demo". Nobody needs that word on the screen. */
export const plainWords = (json: string) => json.replace(/ \(Demo\)/g, "").replace(/demo backend/g, "office system");

// Everything read from the real server has to go first, so the page starts anew.
window.addEventListener("hashchange", () => {
  if (!GUIDED && asked()) window.location.reload();
});

export function leaveGuided() {
  for (const key of Object.keys(sessionStorage)) if (key.startsWith(FLAG)) sessionStorage.removeItem(key);
  window.location.hash = "";
  window.location.reload();
}

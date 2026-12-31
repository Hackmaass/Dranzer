import { Platform } from "react-native";

/**
 * The website with "?demo=1": this page talks to a second server with made-up cases. The installed app never does.
 * Its login and its unsent messages have their own names, so those of a real person are not touched.
 */
export const GUIDED = Platform.OS === "web" && new URLSearchParams(window.location.search).get("demo") === "1";

/** Filled in already. The number is a new one each time, so two phones never share a chat, and nothing is ever sent to it. */
export const FILLED = GUIDED
  ? { name: "Asha", phone: `98765${String(Math.floor(Math.random() * 100000)).padStart(5, "0")}`, code: "123456" }
  : { name: "", phone: "", code: "" };

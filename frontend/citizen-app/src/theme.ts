import { Platform, StyleSheet } from "react-native";

const web = Platform.OS === "web";
/** One family for both scripts. The Android app keeps the phone's own letters. */
export const bodyFont = web ? "Anek, 'Noto Sans Devanagari', system-ui, sans-serif" : undefined;

/**
 * Flat paint: a white page and one bottle-green frame. The same as in the dashboard and on the front page.
 * Gold means "waits for you" or "soon late". Black means "going on". Red is for danger and missed days only, green for "you said it is fixed".
 */
export const color = {
  canvas: "#FFFFFF",
  surface: "#FFFFFF",
  onPaint: "#FFFFFF",
  onRoom: "#D5E8DD",
  tint: "#E3EFE7",
  ink: "#111F19",
  paint: "#0F6247",
  paintPressed: "#0B4A36",
  room: "#0B4A36",
  muted: "#3A4840",
  line: "#D9E1DA",
  control: "#6B7A70",
  going: "#22302A",
  yellow: "#F0B429",
  amber: "#6B4300",
  amberTint: "#FDE9B0",
  red: "#B3201E",
  redTint: "#FDD9D2",
  green: "#2A8038",
  greenTint: "#D0ECC9",
} as const;

/** The four states, in the paint of the stones. Gold has ink on it, the others white. */
export const state = {
  waiting: { backgroundColor: color.yellow, color: color.ink },
  working: { backgroundColor: color.going, color: color.onPaint },
  done: { backgroundColor: color.green, color: color.onPaint },
} as const;
/** Only for what opens above the page. */
export const floating = "0px 12px 32px -8px rgba(8, 32, 24, 0.35)";

/** Spacing follows 8, type follows 14 / 16 / 20 / 32, every control is at least 48 high. */
export const ui = StyleSheet.create({
  h1: { fontFamily: bodyFont, fontSize: 32, lineHeight: 42, fontWeight: "700", letterSpacing: web ? -0.5 : 0, color: color.ink },
  h2: { fontFamily: bodyFont, fontSize: 21, lineHeight: 31, fontWeight: "700", color: color.ink },
  body: { fontFamily: bodyFont, fontSize: 17, lineHeight: 27, color: color.ink },
  strong: { fontFamily: bodyFont, fontSize: 17, lineHeight: 26, fontWeight: "600", color: color.ink },
  small: { fontFamily: bodyFont, fontSize: 15, lineHeight: 23, color: color.muted },
  label: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, fontWeight: "600", color: color.ink, marginBottom: 6 },
  card: { backgroundColor: color.surface, borderColor: color.line, borderWidth: 1, borderRadius: 6, padding: 20 },
  input: {
    minHeight: 52,
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderColor: color.control,
    borderWidth: 1,
    borderRadius: 6,
    backgroundColor: color.surface,
    fontFamily: bodyFont,
    fontSize: 17,
    color: color.ink,
    outlineColor: color.ink,
  },
  page: { width: "100%", maxWidth: 640, alignSelf: "center", padding: 16, paddingBottom: 40, gap: 20 },
});

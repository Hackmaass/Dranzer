import { Platform, StyleSheet } from "react-native";

const web = Platform.OS === "web";
/** One family for both scripts. The Android app keeps the phone's own letters. */
export const bodyFont = web ? "Anek, 'Noto Sans Devanagari', system-ui, sans-serif" : undefined;

/**
 * Flat paint: a pale blue page, white sheets, and the enamel blue of the plates. The same as in the dashboard and on the front page.
 * Gold means "waits for you" or "soon late". Red is for danger and missed days only, green for "you said it is fixed".
 */
export const color = {
  canvas: "#DFE8F6",
  surface: "#FFFFFF",
  onPaint: "#FFFFFF",
  onRoom: "#EAF1FB",
  tint: "#D3E3FC",
  ink: "#0E1E40",
  paint: "#1650C8",
  paintPressed: "#103C96",
  room: "#143A82",
  muted: "#34435F",
  line: "#CDDBF0",
  control: "#697A99",
  yellow: "#F0B429",
  amber: "#6B4300",
  amberTint: "#FDE9B0",
  red: "#B3201E",
  redTint: "#FDD9D2",
  green: "#1E7A46",
  greenTint: "#C9EED9",
} as const;

/** The four states, in the paint of the stones. Gold has ink on it, the others white. */
export const state = {
  waiting: { backgroundColor: color.yellow, color: color.ink },
  working: { backgroundColor: color.paint, color: color.onPaint },
  done: { backgroundColor: color.green, color: color.onPaint },
} as const;
/** Only for what opens above the page. */
export const floating = "0px 12px 32px -8px rgba(14, 30, 64, 0.35)";

/** Spacing follows 8, type follows 14 / 16 / 20 / 32, every control is at least 48 high. */
export const ui = StyleSheet.create({
  h1: { fontFamily: bodyFont, fontSize: 32, lineHeight: 42, fontWeight: "700", letterSpacing: web ? -0.5 : 0, color: color.ink },
  h2: { fontFamily: bodyFont, fontSize: 21, lineHeight: 31, fontWeight: "700", color: color.ink },
  body: { fontFamily: bodyFont, fontSize: 17, lineHeight: 27, color: color.ink },
  strong: { fontFamily: bodyFont, fontSize: 17, lineHeight: 26, fontWeight: "600", color: color.ink },
  small: { fontFamily: bodyFont, fontSize: 15, lineHeight: 23, color: color.muted },
  label: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, fontWeight: "600", color: color.ink, marginBottom: 6 },
  card: { backgroundColor: color.surface, borderRadius: 6, padding: 20 },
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

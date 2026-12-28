import { Platform, StyleSheet } from "react-native";

const web = Platform.OS === "web";
/** One family for both scripts. The Android app keeps the phone's own letters. */
export const bodyFont = web ? "Anek, 'Noto Sans Devanagari', system-ui, sans-serif" : undefined;
/** What a sign painter would paint: headings and the numbers on the stones. It has one weight, so it is never made bold. */
export const headingFont = web ? "Yatra, Anek, 'Noto Sans Devanagari', sans-serif" : undefined;
export const headingWeight = web ? "400" : "700";

/**
 * A district road's kilometre stone: black paint on whitewash, and the yellow of a work helmet.
 * Yellow means "your turn": the button to press, a question, a day that is near. Red is for danger and missed days only,
 * green for "you said it is fixed".
 */
export const color = {
  canvas: "#E9E5D8",
  surface: "#FCFAF3",
  lime: "#F1ECDD",
  tint: "#DFD8C3",
  ink: "#14110D",
  muted: "#544D40",
  line: "#CFC8B5",
  control: "#7C7462",
  yellow: "#FFB400",
  yellowPressed: "#E8A200",
  amber: "#6E4300",
  amberTint: "#FFF1C9",
  red: "#B3201E",
  redTint: "#FDEEEC",
  green: "#1E7A46",
  greenTint: "#E6F4EB",
} as const;

/** Spacing follows 8, type follows 14 / 16 / 20 / 30, every control is at least 48 high. */
export const ui = StyleSheet.create({
  h1: { fontFamily: headingFont, fontSize: 34, lineHeight: 44, fontWeight: headingWeight, color: color.ink },
  h2: { fontFamily: headingFont, fontSize: 23, lineHeight: 33, fontWeight: headingWeight, color: color.ink },
  body: { fontFamily: bodyFont, fontSize: 17, lineHeight: 27, color: color.ink },
  strong: { fontFamily: bodyFont, fontSize: 17, lineHeight: 26, fontWeight: "600", color: color.ink },
  small: { fontFamily: bodyFont, fontSize: 15, lineHeight: 23, color: color.muted },
  label: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, fontWeight: "600", color: color.ink, marginBottom: 6 },
  card: { backgroundColor: color.surface, borderRadius: 4, padding: 20 },
  input: {
    minHeight: 52,
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderColor: color.control,
    borderWidth: 1,
    borderRadius: 4,
    backgroundColor: color.surface,
    fontFamily: bodyFont,
    fontSize: 17,
    color: color.ink,
    outlineColor: color.ink,
  },
  page: { width: "100%", maxWidth: 640, alignSelf: "center", padding: 16, paddingBottom: 40, gap: 20 },
});

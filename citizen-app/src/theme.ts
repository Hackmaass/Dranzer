import { Platform, StyleSheet } from "react-native";

const web = Platform.OS === "web";
/** One family for both scripts. The Android app keeps the phone's own letters. */
export const bodyFont = web ? "Anek, 'Noto Sans Devanagari', system-ui, sans-serif" : undefined;

/**
 * White, ink, and one blue: the blue is the cap of a district road's kilometre stone and everything that can be pressed.
 * Yellow means "your turn": a question, a day that is near. Red is for danger and missed days only,
 * green for "you said it is fixed".
 */
export const color = {
  canvas: "#F3F5F8",
  surface: "#FFFFFF",
  onPaint: "#FFFFFF",
  tint: "#E6EBF0",
  ink: "#14284A",
  paint: "#17427F",
  paintPressed: "#10325F",
  muted: "#47546A",
  line: "#D3DAE4",
  control: "#6B7688",
  yellow: "#FFB400",
  amber: "#6E4300",
  amberTint: "#FFF1C9",
  red: "#B3201E",
  redTint: "#FDEEEC",
  green: "#1E7A46",
  greenTint: "#E6F4EB",
} as const;

/** Spacing follows 8, type follows 14 / 16 / 20 / 30, every control is at least 48 high. */
export const ui = StyleSheet.create({
  h1: { fontFamily: bodyFont, fontSize: 30, lineHeight: 42, fontWeight: "700", color: color.ink },
  h2: { fontFamily: bodyFont, fontSize: 21, lineHeight: 31, fontWeight: "700", color: color.ink },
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

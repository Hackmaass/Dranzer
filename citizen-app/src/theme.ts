import { Platform, StyleSheet } from "react-native";

const web = Platform.OS === "web";
export const headingFont = web ? "Outfit, Noto Sans Devanagari, system-ui" : undefined;
export const bodyFont = web ? "Plus Jakarta Sans, Noto Sans Devanagari, system-ui" : undefined;

/** The same colours as the officer dashboard. Amber is for attention, red for danger only. */
export const color = {
  canvas: "#F6F8F6",
  surface: "#FFFFFF",
  brand: "#0B5D3B",
  brandDark: "#0A4029",
  brandTint: "#E7F1EB",
  brandLine: "#9DC4AD",
  ink: "#14211B",
  muted: "#52625A",
  line: "#DEE5E0",
  control: "#7C8C83",
  amber: "#8A4B08",
  amberTint: "#FFF6E8",
  red: "#A61B1B",
  redTint: "#FDF1F0",
} as const;

/** Spacing follows 8, type follows 14 / 16 / 20 / 28, every control is at least 48 high. */
export const ui = StyleSheet.create({
  h1: { fontFamily: headingFont, fontSize: 28, lineHeight: 38, fontWeight: "600", color: color.ink },
  h2: { fontFamily: bodyFont, fontSize: 20, lineHeight: 30, fontWeight: "600", color: color.ink },
  body: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, color: color.ink },
  strong: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, fontWeight: "600", color: color.ink },
  small: { fontFamily: bodyFont, fontSize: 14, lineHeight: 22, color: color.muted },
  label: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, fontWeight: "600", color: color.ink, marginBottom: 8 },
  card: {
    backgroundColor: color.surface,
    borderColor: color.line,
    borderWidth: 1,
    borderRadius: 12,
    padding: 16,
  },
  input: {
    minHeight: 48,
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderColor: color.control,
    borderWidth: 1,
    borderRadius: 8,
    backgroundColor: color.surface,
    fontFamily: bodyFont,
    fontSize: 16,
    color: color.ink,
    outlineColor: color.brand,
  },
  page: { width: "100%", maxWidth: 640, alignSelf: "center", padding: 16, paddingBottom: 40, gap: 24 },
});

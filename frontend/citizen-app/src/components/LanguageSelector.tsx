import React, { useContext } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { bodyFont, color, Inside } from "../theme";

const OPTIONS: Array<{ code: AppLanguage; label: string }> = [
  { code: "mr", label: "मराठी" },
  { code: "hi", label: "हिन्दी" },
  { code: "en", label: "English" },
];

export function LanguageSelector({
  value,
  onChange,
}: {
  value: AppLanguage;
  onChange: (lang: AppLanguage) => void;
}) {
  const inside = useContext(Inside);
  return (
    <View accessibilityRole="radiogroup" accessibilityLabel={TRANSLATIONS[value].language} style={[styles.row, inside && styles.track]}>
      {OPTIONS.map((opt) => {
        const active = value === opt.code;
        return (
          <Pressable
            key={opt.code}
            accessibilityRole="radio"
            accessibilityState={{ checked: active }}
            aria-checked={active}
            onPress={() => onChange(opt.code)}
            style={[styles.option, active && styles.active, inside && styles.pill, inside && active && styles.gold]}
          >
            {/* Three names share one row. Larger than this, "English" breaks in two. */}
            <Text {...{ lang: opt.code }} maxFontSizeMultiplier={1.4} style={[styles.text, active && styles.textActive, inside && active && styles.onGold]}>{opt.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", alignSelf: "stretch", borderWidth: 1, borderColor: color.control, borderRadius: 6, overflow: "hidden" },
  option: { flex: 1, minHeight: 48, paddingHorizontal: 8, alignItems: "center", justifyContent: "center", backgroundColor: color.surface },
  active: { backgroundColor: color.room },
  track: { borderWidth: 0, borderRadius: 28, padding: 4, backgroundColor: color.tint },
  pill: { borderRadius: 24, backgroundColor: "transparent" },
  gold: { backgroundColor: color.yellow },
  onGold: { color: color.ink, fontWeight: "700" },
  text: { fontFamily: bodyFont, fontSize: 18, lineHeight: 28, color: color.ink, fontWeight: "500" },
  textActive: { color: color.onPaint, fontWeight: "600" },
});

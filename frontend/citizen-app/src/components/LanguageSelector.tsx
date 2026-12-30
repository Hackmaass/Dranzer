import React from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { bodyFont, color } from "../theme";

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
  return (
    <View accessibilityRole="radiogroup" accessibilityLabel={TRANSLATIONS[value].language} style={styles.row}>
      {OPTIONS.map((opt) => {
        const active = value === opt.code;
        return (
          <Pressable
            key={opt.code}
            accessibilityRole="radio"
            accessibilityState={{ checked: active }}
            aria-checked={active}
            onPress={() => onChange(opt.code)}
            style={[styles.option, active && styles.active]}
          >
            {/* Three names share one row. Larger than this, "English" breaks in two. */}
            <Text {...{ lang: opt.code }} maxFontSizeMultiplier={1.4} style={[styles.text, active && styles.textActive]}>{opt.label}</Text>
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
  text: { fontFamily: bodyFont, fontSize: 18, lineHeight: 28, color: color.ink, fontWeight: "500" },
  textActive: { color: color.onPaint, fontWeight: "600" },
});

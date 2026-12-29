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
            <Text {...{ lang: opt.code }} style={[styles.text, active && styles.textActive]}>{opt.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", alignSelf: "stretch", gap: 8 },
  option: { flex: 1, minHeight: 52, paddingHorizontal: 8, alignItems: "center", justifyContent: "center", borderRadius: 4, borderWidth: 1, borderColor: color.paint },
  active: { backgroundColor: color.paint },
  text: { fontFamily: bodyFont, fontSize: 18, lineHeight: 28, color: color.ink, fontWeight: "500" },
  textActive: { color: color.onPaint, fontWeight: "600" },
});

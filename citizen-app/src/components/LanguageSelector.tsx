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
            <Text style={[styles.text, active && styles.textActive]}>{opt.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", alignSelf: "stretch", borderRadius: 8, borderWidth: 1, borderColor: color.control, backgroundColor: color.surface, overflow: "hidden" },
  option: { flex: 1, minHeight: 46, paddingHorizontal: 12, alignItems: "center", justifyContent: "center" },
  active: { backgroundColor: color.brand },
  text: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, color: color.ink, fontWeight: "500" },
  textActive: { color: "#FFFFFF", fontWeight: "600" },
});

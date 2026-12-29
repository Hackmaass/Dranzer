import React from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import type { CategoryItem } from "../api/client";
import { Brand } from "../components/Brand";
import { districtName, TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { bodyFont, color } from "../theme";

/** The installed app: whoever has it knows what it is for, so it opens at the form. The browser gets Landing.web.tsx. */
export function Landing({ language, children }: { language: AppLanguage; onChangeLanguage: (language: AppLanguage) => void; categories: CategoryItem[]; children: React.ReactNode }) {
  return (
    <ScrollView style={styles.canvas} keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets>
      <View style={styles.welcome}>
        <Brand onDark language={language} place={districtName(language)} />
        <Text accessibilityRole="header" style={styles.title}>
          {TRANSLATIONS[language].signInTitle}
        </Text>
      </View>
      {children}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  canvas: { flex: 1, backgroundColor: color.canvas },
  welcome: { backgroundColor: color.room, paddingHorizontal: 20, paddingTop: 16, paddingBottom: 28, gap: 14 },
  title: { fontFamily: bodyFont, fontSize: 32, lineHeight: 43, fontWeight: "700", color: color.onPaint },
});

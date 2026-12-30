import React, { useCallback, useEffect, useRef } from "react";
import { KeyboardAvoidingView, ScrollView, StyleSheet, Text, View } from "react-native";
import type { CategoryItem } from "../api/client";
import { Brand } from "../components/Brand";
import { useKeyboardOpen } from "../components/useKeyboardOpen";
import { districtName, TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { bodyFont, color } from "../theme";

/** The installed app: whoever has it knows what it is for, so it opens at the form, which fits on one
 * small screen. With the keyboard open the title makes room for it. The browser gets Landing.web.tsx. */
export function Landing({
  language,
  typingAt = 0,
  children,
}: {
  language: AppLanguage;
  onChangeLanguage: (language: AppLanguage) => void;
  categories: CategoryItem[];
  /** Where the field stands that the person types in. On a short phone it goes to the top, so that "Continue" below it stays above the keyboard. */
  typingAt?: number;
  children: React.ReactNode;
}) {
  const typing = useKeyboardOpen();
  const page = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const follow = useCallback(() => {
    if (typing) page.current?.scrollTo({ y: typingAt, animated: false });
  }, [typing, typingAt]);
  useEffect(follow, [follow]);
  return (
    <KeyboardAvoidingView style={styles.canvas} behavior="padding">
      <View style={styles.welcome}>
        <Brand onDark language={language} place={districtName(language)} />
        {typing ? null : (
          <Text accessibilityRole="header" style={styles.title}>
            {TRANSLATIONS[language].signInTitle}
          </Text>
        )}
      </View>
      <ScrollView ref={page} keyboardShouldPersistTaps="handled" onLayout={follow} onContentSizeChange={follow}>
        {children}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  canvas: { flex: 1, backgroundColor: color.canvas },
  welcome: { backgroundColor: color.room, paddingHorizontal: 16, paddingTop: 6, paddingBottom: 10, gap: 4 },
  title: { fontFamily: bodyFont, fontSize: 24, lineHeight: 33, fontWeight: "700", color: color.onPaint },
});

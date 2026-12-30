import React, { useCallback, useEffect, useRef } from "react";
import { KeyboardAvoidingView, ScrollView, StyleSheet, Text, View } from "react-native";
import type { CategoryItem } from "../api/client";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { BackButton } from "../components/Back";
import { Brand } from "../components/Brand";
import { useKeyboardOpen } from "../components/useKeyboardOpen";
import { districtName, TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { color, Inside, round, tall } from "../theme";

/** The installed app: whoever has it knows what it is for, so it opens at the form, which fits on one
 * small screen: gold with the question, and the form on a white sheet, as in the dialog of the front page. With the keyboard open the title makes room for it. The browser gets Landing.web.tsx. */
export function Landing({
  language,
  typingAt = 0,
  onBack,
  children,
}: {
  language: AppLanguage;
  onChangeLanguage: (language: AppLanguage) => void;
  categories: CategoryItem[];
  /** Where the field stands that the person types in. On a short phone it goes to the top, so that "Continue" below it stays above the keyboard. */
  typingAt?: number;
  /** From the code to the number. */
  onBack?: () => void;
  children: React.ReactNode;
}) {
  const typing = useKeyboardOpen();
  const { bottom } = useSafeAreaInsets();
  const page = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const follow = useCallback(() => {
    if (typing) page.current?.scrollTo({ y: typingAt, animated: false });
  }, [typing, typingAt]);
  useEffect(follow, [follow]);
  return (
    <KeyboardAvoidingView style={styles.canvas} behavior="padding">
      <View style={styles.welcome}>
        <Inside.Provider value>
          <View style={styles.head}>
            {onBack ? <BackButton label={TRANSLATIONS[language].back} onPress={onBack} /> : null}
            <Brand language={language} place={districtName(language)} />
          </View>
        </Inside.Provider>
        {typing ? null : (
          <Text accessibilityRole="header" maxFontSizeMultiplier={1.2} style={styles.title}>
            {TRANSLATIONS[language].signInTitle}
          </Text>
        )}
      </View>
      <ScrollView ref={page} style={styles.sheet} contentContainerStyle={{ paddingBottom: typing ? 0 : bottom }} keyboardShouldPersistTaps="handled" onLayout={follow} onContentSizeChange={follow}>
        {children}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  canvas: { flex: 1, backgroundColor: color.yellow },
  welcome: { paddingHorizontal: 16, paddingTop: 6, paddingBottom: 8, gap: 4 },
  head: { flexDirection: "row", alignItems: "center", gap: 12 },
  title: { ...tall(42), color: color.ink },
  sheet: { backgroundColor: color.surface, borderTopLeftRadius: round.pane, borderTopRightRadius: round.pane },
});

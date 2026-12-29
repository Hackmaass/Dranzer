import React from "react";
import { Image, StyleSheet, Text, View } from "react-native";
import type { AppLanguage } from "../i18n/translations";
import { bodyFont, color } from "../theme";

/** In Marathi and Hindi the logo is the name itself: its first letter is the stone. */
export function Brand({ language, place }: { language: AppLanguage; place: string }) {
  if (language !== "en")
    return <Image accessibilityRole="image" accessibilityLabel="Takrarsathi" source={require("../../assets/word.png")} style={styles.word} />;
  return (
    <View style={styles.brand}>
      <Image source={require("../../assets/mark.png")} style={styles.logo} />
      <View style={styles.words}>
        <Text style={styles.name}>Takrarsathi</Text>
        {place ? <Text style={styles.place}>{place}</Text> : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  brand: { flexDirection: "row", alignItems: "center", gap: 12, flexShrink: 1 },
  words: { flexShrink: 1 },
  logo: { width: 34, height: 40 },
  word: { width: 112, height: 40 },
  name: { fontFamily: bodyFont, fontSize: 20, lineHeight: 26, fontWeight: "700", color: color.lime },
  place: { fontFamily: bodyFont, fontSize: 14, lineHeight: 22, color: color.lime },
});

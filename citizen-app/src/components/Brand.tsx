import React from "react";
import { Image, StyleSheet, Text, View } from "react-native";
import type { AppLanguage } from "../i18n/translations";
import { bodyFont, color } from "../theme";

/** In Marathi and Hindi the logo is the name itself: its first letter is the stone. */
export function Brand({ language, place, onDark = false, small = false }: { language: AppLanguage; place: string; onDark?: boolean; /** On a narrow phone the mark stands alone. */ small?: boolean }) {
  // The letters of the logo are white, so on the light page they stand on a tile.
  const tile = !onDark && styles.tile;
  if (language !== "en")
    return (
      <View style={tile}>
        <Image accessibilityRole="image" accessibilityLabel="Nivaran" source={require("../../assets/word.png")} style={[styles.word, !onDark && styles.wordSmall]} />
      </View>
    );
  return (
    <View style={styles.brand}>
      <View style={[tile, !onDark && styles.square]} accessible={small} accessibilityLabel={small ? "Nivaran" : undefined}>
        <Image source={require("../../assets/mark.png")} style={[styles.logo, !onDark && styles.logoSmall]} />
      </View>
      {small ? null : (
        <View style={styles.words}>
          <Text style={[styles.name, !onDark && { color: color.ink }]}>Nivaran</Text>
          {place ? <Text style={[styles.place, !onDark && { color: color.muted }]}>{place}</Text> : null}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  brand: { flexDirection: "row", alignItems: "center", gap: 10, flexShrink: 1 },
  words: { flexShrink: 1 },
  tile: { height: 44, alignSelf: "flex-start", alignItems: "center", justifyContent: "center", paddingHorizontal: 12, borderRadius: 6, backgroundColor: color.room },
  square: { width: 44, paddingHorizontal: 0 },
  logoSmall: { width: 26, height: 31 },
  wordSmall: { width: 90, height: 32 },
  logo: { width: 34, height: 40 },
  word: { width: 112, height: 40 },
  name: { fontFamily: bodyFont, fontSize: 22, lineHeight: 27, fontWeight: "700", color: color.onPaint },
  place: { fontFamily: bodyFont, fontSize: 14, lineHeight: 20, color: color.onRoom },
});

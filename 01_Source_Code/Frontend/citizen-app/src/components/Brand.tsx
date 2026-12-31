import React, { useContext } from "react";
import { Image, StyleSheet, Text, View } from "react-native";
import type { AppLanguage } from "../i18n/translations";
import { bodyFont, color, Inside } from "../theme";

export function Brand({ language, place, onDark = false, small = false }: { language: AppLanguage; place: string; onDark?: boolean; /** On a narrow phone the mark stands alone. */ small?: boolean }) {
  // The letters of the logo are white, so on the light page they stand on a tile.
  const tile = [!onDark && styles.tile, useContext(Inside) && styles.inside];
  return (
    <View style={styles.brand}>
      <View style={[...tile, !onDark && styles.square]} accessible={small} accessibilityLabel={small ? "Takrarsathi" : undefined}>
        <Image source={require("../../assets/mark.png")} style={[styles.logo, !onDark && styles.logoSmall]} />
      </View>
      {small ? null : (
        <View style={styles.words}>
          <Text style={[styles.name, !onDark && { color: color.ink }]}>{language === "en" ? "Takrarsathi" : "तक्रारसाथी"}</Text>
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
  inside: { width: 48, height: 48, borderRadius: 16, backgroundColor: color.ink },
  square: { width: 44, paddingHorizontal: 0 },
  logoSmall: { width: 26, height: 31 },
  logo: { width: 34, height: 40 },
  name: { fontFamily: bodyFont, fontSize: 22, lineHeight: 27, fontWeight: "700", color: color.onPaint },
  place: { fontFamily: bodyFont, fontSize: 14, lineHeight: 20, color: color.onRoom },
});

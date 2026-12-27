import React from "react";
import { Image, StyleSheet, Text, View } from "react-native";
import { bodyFont, headingFont } from "../theme";

export function Brand({ place }: { place: string }) {
  return (
    <View style={styles.brand}>
      <Image source={require("../../assets/mark.png")} style={styles.logo} />
      <View style={styles.words}>
        <Text style={styles.name}>Nivaran</Text>
        {place ? <Text style={styles.place}>{place}</Text> : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  brand: { flexDirection: "row", alignItems: "center", gap: 12, flexShrink: 1 },
  words: { flexShrink: 1 },
  logo: { width: 40, height: 40, borderRadius: 8 },
  name: { fontFamily: headingFont, fontSize: 20, lineHeight: 26, fontWeight: "600", color: "#FFFFFF" },
  place: { fontFamily: bodyFont, fontSize: 14, lineHeight: 22, color: "#D5E5DB" },
});

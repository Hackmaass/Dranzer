import React from "react";
import { Image, StyleSheet, View } from "react-native";
import { color } from "../theme";
import { Icon, type IconName } from "./Icon";

/** The head of a screen: the green of the bar above it, with the hills of Mahur. Words on it are white. */
export function Band({ width = 640, children }: { width?: number; children: React.ReactNode }) {
  return (
    <View style={styles.band}>
      <Image aria-hidden source={require("../../assets/land.webp")} resizeMode="cover" style={styles.hills} />
      <View style={[styles.inside, { maxWidth: width }]}>{children}</View>
    </View>
  );
}

/** What kind of work it is, as a picture. It has no colour of its own, and the words always stand beside it. */
export function KindIcon({ icon, size = 26, tint = color.paint }: { icon: IconName; size?: number; tint?: string }) {
  return (
    <View aria-hidden>
      <Icon name={icon} size={size} tint={tint} />
    </View>
  );
}

const styles = StyleSheet.create({
  band: { backgroundColor: color.room, overflow: "hidden" },
  hills: { position: "absolute", top: 0, left: 0, width: "100%", height: "100%", opacity: 0.55 },
  inside: { width: "100%", alignSelf: "center", paddingHorizontal: 16, paddingTop: 12, paddingBottom: 20, gap: 12 },
});

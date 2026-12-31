import React from "react";
import { StyleSheet, View } from "react-native";
import { color, round } from "../theme";
import { Icon, type IconName } from "./Icon";

/** The head of a screen. Gold with ink on it when it is the person's turn, else ink with white on it. */
export function Band({ width = 640, turn, children }: { width?: number; turn: boolean; children: React.ReactNode }) {
  return (
    <View style={[styles.band, { maxWidth: width }, turn && styles.turn]}>
      <View style={styles.inside}>{children}</View>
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

/** The same picture on a quiet round ground, for the tiles and cards behind the login. Gold stays for what is to be pressed. */
export function KindRound({ icon, size = 48 }: { icon: IconName; size?: number }) {
  return (
    <View aria-hidden style={[styles.round, { width: size, height: size, borderRadius: size / 2 }]}>
      <Icon name={icon} size={Math.round(size * 0.54)} tint={color.paint} />
    </View>
  );
}

const styles = StyleSheet.create({
  round: { alignItems: "center", justifyContent: "center", backgroundColor: color.tint },
  /** The gap at the sides is that of the cards below it. */
  band: { width: "100%", alignSelf: "center", backgroundColor: color.ink, borderRadius: round.pane, overflow: "hidden" },
  turn: { backgroundColor: color.yellow },
  inside: { paddingHorizontal: 18, paddingTop: 16, paddingBottom: 18, gap: 12 },
});

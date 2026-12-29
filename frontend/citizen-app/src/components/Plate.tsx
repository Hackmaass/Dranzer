import React from "react";
import { StyleSheet, View, type StyleProp, type ViewStyle } from "react-native";
import { color } from "../theme";
import { Icon, type IconName } from "./Icon";

/** An enamel plate, as on a street corner: flat blue with a thin white line inside its edge. Words on it are white. */
export function Plate({ style, children }: { style?: StyleProp<ViewStyle>; children: React.ReactNode }) {
  return (
    <View style={[styles.plate, style]}>
      <View aria-hidden style={styles.line} />
      {children}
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
  plate: { borderRadius: 6, backgroundColor: color.room },
  line: { position: "absolute", top: 5, right: 5, bottom: 5, left: 5, borderWidth: 1.5, borderColor: "rgba(255, 255, 255, 0.75)", borderRadius: 3, pointerEvents: "none" },
});

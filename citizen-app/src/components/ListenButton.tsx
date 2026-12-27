import React from "react";
import { Pressable, StyleSheet, Text } from "react-native";
import type { Strings } from "../i18n/translations";
import { color, ui } from "../theme";
import { Icon } from "./Icon";

export function ListenButton({ on, onPress, t }: { on: boolean; onPress: () => void; t: Strings }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={on ? t.stopPlay : t.listen}
      onPress={onPress}
      style={({ pressed }) => [styles.button, pressed && { backgroundColor: color.brandTint }]}
    >
      <Icon name={on ? "stop" : "speaker"} size={20} tint={color.brand} />
      <Text style={[ui.small, styles.text]}>{on ? t.stopPlay : t.listen}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: { flexDirection: "row", alignItems: "center", alignSelf: "flex-start", gap: 6, minHeight: 48, paddingHorizontal: 8, marginLeft: -8, borderRadius: 8 },
  text: { color: color.brand, fontWeight: "600" },
});

import React, { useEffect, useRef } from "react";
import { BackHandler, Pressable, StyleSheet } from "react-native";
import { color, pane } from "../theme";
import { Icon } from "./Icon";

/** The phone's Back key takes the same step as the arrow on the screen. What opened last closes first. */
export function useBack(open: boolean, go: () => void) {
  const latest = useRef(go);
  useEffect(() => {
    latest.current = go;
  });
  useEffect(() => {
    if (!open) return;
    const key = BackHandler.addEventListener("hardwareBackPress", () => {
      latest.current();
      return true;
    });
    return () => key.remove();
  }, [open]);
}

/** Always at the top left, where the name of the app stands on the first screen. */
export function BackButton({ label, onPress }: { label: string; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} style={({ pressed }) => [styles.button, pressed && { opacity: 0.7 }]}>
      <Icon name="back" tint={color.ink} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: { ...pane, width: 48, height: 48, borderRadius: 24, alignItems: "center", justifyContent: "center" },
});

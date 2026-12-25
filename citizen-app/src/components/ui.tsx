import React, { useEffect, useRef, useState } from "react";
import {
  AccessibilityInfo,
  Animated,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
  type StyleProp,
  type ViewStyle,
} from "react-native";
import { bodyFont, color, ui } from "../theme";

export function Button({
  label,
  onPress,
  kind = "plain",
  disabled = false,
  busy = false,
  accessibilityLabel,
  style,
}: {
  label: string;
  onPress: () => void;
  kind?: "primary" | "plain" | "quiet";
  disabled?: boolean;
  busy?: boolean;
  accessibilityLabel?: string;
  style?: StyleProp<ViewStyle>;
}) {
  const off = disabled || busy;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel || label}
      accessibilityState={{ disabled: off, busy }}
      disabled={off}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        kind === "primary" && styles.primary,
        kind === "quiet" && styles.quiet,
        pressed && (kind === "primary" ? styles.primaryPressed : styles.pressed),
        off && styles.off,
        style,
      ]}
    >
      <Text style={[styles.text, kind === "primary" && styles.textPrimary, kind === "quiet" && styles.textQuiet]}>
        {label}
      </Text>
    </Pressable>
  );
}

export function Notice({ tone, children }: { tone: "info" | "attention" | "danger"; children: string }) {
  return (
    <View
      accessibilityLiveRegion="polite"
      role={tone === "danger" ? "alert" : undefined}
      style={[
        styles.notice,
        tone === "attention" && { backgroundColor: color.amberTint },
        tone === "danger" && { backgroundColor: color.redTint },
      ]}
    >
      <Text
        style={[
          ui.body,
          tone === "attention" && { color: color.amber },
          tone === "danger" && { color: color.red },
        ]}
      >
        {children}
      </Text>
    </View>
  );
}

export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(true);
  useEffect(() => {
    let active = true;
    AccessibilityInfo.isReduceMotionEnabled()
      .then((value) => active && setReduced(value))
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);
  return reduced;
}

/** Grey blocks the size of the real content, so nothing jumps when it arrives. */
export function Skeleton({ height, width = "100%" }: { height: number; width?: ViewStyle["width"] }) {
  const reduced = useReducedMotion();
  const opacity = useRef(new Animated.Value(1)).current;
  useEffect(() => {
    if (reduced) return;
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(opacity, { toValue: 0.5, duration: 700, useNativeDriver: Platform.OS !== "web" }),
        Animated.timing(opacity, { toValue: 1, duration: 700, useNativeDriver: Platform.OS !== "web" }),
      ])
    );
    loop.start();
    return () => loop.stop();
  }, [opacity, reduced]);
  return <Animated.View style={{ height, width, opacity, borderRadius: 4, backgroundColor: color.line }} />;
}

export function UndoRow({ text, action, onUndo }: { text: string; action: string; onUndo: () => void }) {
  return (
    <View accessibilityLiveRegion="polite" style={styles.undo}>
      <Text style={ui.body}>{text}</Text>
      <Button kind="quiet" label={action} onPress={onUndo} />
    </View>
  );
}

const styles = StyleSheet.create({
  button: {
    minHeight: 48,
    paddingHorizontal: 16,
    paddingVertical: 10,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: 8,
    borderWidth: 1,
    borderColor: color.control,
    backgroundColor: color.surface,
  },
  primary: { backgroundColor: color.brand, borderColor: color.brand },
  primaryPressed: { backgroundColor: color.brandDark },
  quiet: { backgroundColor: "transparent", borderColor: "transparent", paddingHorizontal: 8 },
  pressed: { backgroundColor: color.brandTint },
  off: { opacity: 0.55 },
  text: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, fontWeight: "600", color: color.ink, textAlign: "center" },
  textPrimary: { color: "#FFFFFF" },
  textQuiet: { color: color.brand },
  notice: { borderRadius: 8, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: color.brandTint },
  undo: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8, minHeight: 48 },
});

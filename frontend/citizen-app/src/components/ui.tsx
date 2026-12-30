import React, { useContext, useEffect, useRef, useState } from "react";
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
import type { OpenQuestion } from "../api/client";
import { fill, formatDate, TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { bodyFont, color, Inside, round, ui } from "../theme";

export function Button({
  label,
  onPress,
  kind = "plain",
  disabled = false,
  busy = false,
  onDark = false,
  accessibilityLabel,
  style,
}: {
  label: string;
  onPress: () => void;
  kind?: "primary" | "plain" | "quiet";
  disabled?: boolean;
  busy?: boolean;
  /** A quiet button on the green. */
  onDark?: boolean;
  accessibilityLabel?: string;
  style?: StyleProp<ViewStyle>;
}) {
  const off = disabled || busy;
  const inside = useContext(Inside);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel || label}
      accessibilityState={{ disabled: off, busy }}
      disabled={off}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        inside && styles.pill,
        kind === "primary" && styles.primary,
        inside && kind === "primary" && styles.ink,
        kind === "quiet" && styles.quiet,
        pressed && (kind === "primary" ? (inside ? styles.inkPressed : styles.primaryPressed) : styles.pressed),
        pressed && styles.smaller,
        off && styles.off,
        style,
      ]}
    >
      <Text style={[styles.text, kind === "primary" && styles.textPrimary, kind === "quiet" && styles.textQuiet, onDark && { color: color.onPaint }]}>
        {label}
      </Text>
      {inside && kind === "primary" ? <View style={styles.sun}><View style={styles.dot} /></View> : null}
    </Pressable>
  );
}

export function Notice({ tone, children }: { tone: "info" | "attention" | "danger"; children: string }) {
  const inside = useContext(Inside);
  return (
    <View
      accessibilityLiveRegion="polite"
      role={tone === "danger" ? "alert" : undefined}
      style={[
        styles.notice,
        inside && { borderRadius: round.part },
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

/** What we still want to know from the person, and when they were last reminded. */
export function ReminderNote({ question, language }: { question: OpenQuestion; language: AppLanguage }) {
  const t = TRANSLATIONS[language];
  const last = question.reminders.at(-1);
  return (
    <Notice tone="attention">
      {[
        question.question === "fixed" ? t.remindFixed : t.remindDetail,
        question.prompt,
        last && `${fill(t.remindedOn, { date: formatDate(last.sent_at, language) })}.`,
      ]
        .filter(Boolean)
        .join(" ")}
    </Notice>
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

/** One fact: its name on the left, the fact on the right, a line above. */
export function Fact({ label, value }: { label: string; value: string }) {
  return value ? (
    <View style={styles.fact}>
      <Text style={[ui.small, styles.factName]}>{label}</Text>
      <Text style={[ui.strong, styles.factValue]}>{value}</Text>
    </View>
  ) : null;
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
  return <Animated.View style={{ height, width, opacity, borderRadius: 10, backgroundColor: color.line }} />;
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
    minHeight: 52,
    paddingHorizontal: 20,
    paddingVertical: 10,
    alignItems: "center",
    justifyContent: "center",
    borderRadius: 6,
    borderWidth: 1,
    borderColor: color.control,
    backgroundColor: color.surface,
  },
  pill: { borderRadius: round.pill, paddingHorizontal: 22 },
  /** The black pill of the front page. */
  ink: { flexDirection: "row", gap: 14, paddingRight: 8, backgroundColor: color.ink, borderColor: color.ink },
  /** The sun at the end of the pill, as on "Enter". */
  sun: { width: 34, height: 34, borderRadius: 17, marginLeft: "auto", alignItems: "center", justifyContent: "center", backgroundColor: color.yellow },
  dot: { width: 7, height: 7, borderRadius: 4, backgroundColor: color.ink },
  inkPressed: { backgroundColor: color.going, borderColor: color.going },
  primary: { backgroundColor: color.paint, borderColor: color.paint },
  primaryPressed: { backgroundColor: color.paintPressed },
  quiet: { backgroundColor: "transparent", borderColor: "transparent", paddingHorizontal: 8 },
  pressed: { backgroundColor: color.tint },
  smaller: { transform: [{ scale: 0.97 }] },
  off: { opacity: 0.55 },
  text: { flexShrink: 1, fontFamily: bodyFont, fontSize: 17, lineHeight: 26, fontWeight: "600", color: color.ink, textAlign: "center" },
  textPrimary: { color: color.onPaint },
  textQuiet: { color: color.ink, textDecorationLine: "underline" },
  notice: { borderRadius: 6, paddingHorizontal: 16, paddingVertical: 12, backgroundColor: color.tint },
  fact: { flexDirection: "row", alignItems: "baseline", gap: 12, paddingVertical: 6, borderTopWidth: 1, borderTopColor: color.line },
  factName: { width: "36%" },
  factValue: { flex: 1 },
  undo: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8, minHeight: 48 },
});

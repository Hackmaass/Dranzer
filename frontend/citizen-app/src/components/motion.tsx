import React, { useEffect, useRef } from "react";
import { AccessibilityInfo, Animated, Easing, Platform, StyleSheet, View, type StyleProp, type ViewStyle } from "react-native";

const native = Platform.OS !== "web";
export const OUT = Easing.bezier(0.23, 1, 0.32, 1);

// Known before the first picture in a browser. A phone answers a moment later, long before anything here moves.
let still = !native && matchMedia("(prefers-reduced-motion: reduce)").matches;
if (native) void AccessibilityInfo.isReduceMotionEnabled().then((value) => (still = value)).catch(() => {});

/** Something that has just come: it glides the last few points into its place. `on` false: it was already there. */
export function Arrive({ on = true, x = 0, y = 0, style, children }: { on?: boolean; x?: number; y?: number; style?: StyleProp<ViewStyle>; children: React.ReactNode }) {
  const way = useRef(new Animated.Value(on ? 0 : 1)).current;
  useEffect(() => {
    if (on) Animated.timing(way, { toValue: 1, duration: 300, easing: OUT, useNativeDriver: native }).start();
    // Only when it first appears.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const from = (distance: number) => way.interpolate({ inputRange: [0, 1], outputRange: [still ? 0 : distance, 0] });
  return <Animated.View style={[style, { opacity: way, transform: [{ translateX: from(x) }, { translateY: from(y) }] }]}>{children}</Animated.View>;
}

/**
 * A pill over a row of words. It glides to the word that is chosen now. Its children are the same row in the colour for
 * the pill, and stay where they are, so each letter changes colour exactly at the edge.
 */
export function Slide({ x, width, style, children }: { x: number; width: number; style: StyleProp<ViewStyle>; children: React.ReactNode }) {
  const left = useRef(new Animated.Value(x)).current;
  const wide = useRef(new Animated.Value(width)).current;
  useEffect(() => {
    // The width cannot be moved by the phone's own driver.
    const to = (value: Animated.Value, toValue: number) => Animated.timing(value, { toValue, duration: still ? 0 : 240, easing: OUT, useNativeDriver: false });
    const move = Animated.parallel([to(left, x), to(wide, width)]);
    move.start();
    return () => move.stop();
  }, [x, width, left, wide]);
  return (
    <Animated.View aria-hidden importantForAccessibility="no-hide-descendants" style={[style, { overflow: "hidden", pointerEvents: "none", width: wide, transform: [{ translateX: left }] }]}>
      <Animated.View style={{ position: "absolute", top: 0, left: 0, width: 2000, transform: [{ translateX: Animated.multiply(left, -1) }] }}>{children}</Animated.View>
    </Animated.View>
  );
}

/** A bar that fills from the left up to its end. */
export function Fill({ on, delay, style }: { on: boolean; delay: number; style: StyleProp<ViewStyle> }) {
  const way = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const move = Animated.timing(way, { toValue: on ? 1 : 0, duration: still ? 0 : 420, delay: still ? 0 : delay, easing: OUT, useNativeDriver: native });
    move.start();
    return () => move.stop();
  }, [on, delay, way]);
  return <Animated.View style={[style, { transformOrigin: "left", transform: [{ scaleX: way }] }]} />;
}

const BARS = 15;
const MIDDLE = (BARS - 1) / 2;

/** The person's own voice: each sound starts in the middle and runs to both ends. It proves that the microphone hears them. */
export function Voice({ level, tint }: { level: () => number; tint: string }) {
  const bars = useRef(Array.from({ length: BARS }, () => new Animated.Value(0.1))).current;
  const now = useRef(level);
  now.current = level;
  useEffect(() => {
    const heard = new Array<number>(MIDDLE + 1).fill(0.1);
    const timer = setInterval(() => {
      // From a quiet room (-55 decibels) to a voice near the phone (-18).
      heard.unshift(Math.min(1, Math.max(0.1, (now.current() + 55) / 37)));
      heard.pop();
      bars.forEach((bar, i) => {
        const far = Math.abs(i - MIDDLE);
        Animated.timing(bar, { toValue: Math.max(0.1, heard[far] * (1 - far * 0.07)), duration: 90, easing: Easing.linear, useNativeDriver: native }).start();
      });
    }, 80);
    return () => clearInterval(timer);
  }, [bars]);
  return (
    <View aria-hidden style={styles.voice}>
      {bars.map((bar, i) => (
        <Animated.View key={i} style={[styles.bar, { backgroundColor: tint, transform: [{ scaleY: bar }] }]} />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  voice: { flexDirection: "row", alignItems: "center", gap: 4, height: 48 },
  bar: { width: 5, height: 48, borderRadius: 3 },
});

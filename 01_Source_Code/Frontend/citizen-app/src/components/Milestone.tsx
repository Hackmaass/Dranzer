import React, { useContext } from "react";
import { ImageBackground, StyleSheet, Text, View } from "react-native";
import { daysUntil, type Stage, type Strings } from "../i18n/translations";
import { bodyFont, color, Inside } from "../theme";
import { Icon } from "./Icon";
import { Fill } from "./motion";

/** Drawn by scripts/landing/bake.mjs. */
const CAPS = {
  black: require("../../assets/stones/black.webp"),
  yellow: require("../../assets/stones/yellow.webp"),
  red: require("../../assets/stones/red.webp"),
  green: require("../../assets/stones/green.webp"),
};

/** The words on the stone, also for a screen reader and the voice. */
export function stoneWords(due: string, t: Strings): { big: string; small: string; cap: keyof typeof CAPS } {
  const days = daysUntil(due);
  if (days === 0) return { big: t.today, small: t.lastDay, cap: "yellow" };
  const one = Math.abs(days) === 1;
  return days < 0
    ? { big: `${-days}`, small: one ? t.dayLate : t.daysLate, cap: "red" }
    : { big: `${days}`, small: one ? t.dayLeft : t.daysLeft, cap: one ? "yellow" : "black" };
}

/** A kilometre stone: how many days are left on the promise. */
export function Stone({ stage, due, t, small: isSmall = false }: { stage: Stage; due: string; t: Strings; /** In a list. */ small?: boolean }) {
  const done = stage === "fixed" || stage === "closed";
  const { big, small, cap } = stoneWords(due, t);
  return (
    <ImageBackground
      source={CAPS[!done ? cap : stage === "closed" ? "green" : "yellow"]}
      style={[styles.stone, isSmall && styles.stoneSmall]}
      accessible
      accessibilityLabel={done ? undefined : `${big} ${small}`}
    >
      <View style={[styles.face, isSmall && styles.faceSmall]}>
        {done ? (
          <Icon name="check" size={isSmall ? 28 : 40} tint={color.ink} />
        ) : (
          <>
            <Text maxFontSizeMultiplier={1} style={[styles.big, isSmall && styles.bigSmall, big.length > 2 && (isSmall ? styles.wordSmall : styles.word)]}>{big}</Text>
            <Text maxFontSizeMultiplier={1} style={[styles.small, isSmall && styles.smallSmall]}>{small}</Text>
          </>
        )}
      </View>
    </ImageBackground>
  );
}

/** The way of one complaint, from top to bottom. What there is to know or to do stands at the step where it is now. */
export function Steps({ stage, t, now, children }: { stage: Stage; t: Strings; /** The name of the present state. */ now: string; children: React.ReactNode }) {
  const here = stage === "received" ? 0 : stage === "working" || stage === "reopened" ? 1 : 3;
  const names = [t.stReceived, t.stWorking, t.stepFixed, t.stepConfirm];
  return (
    <View role="list">
      {names.map((name, i) => {
        const passed = i < here || stage === "closed";
        return (
          <View key={name} role="listitem" style={styles.leg}>
            <View style={styles.rail}>
              <View style={[styles.post, passed && styles.postPassed, i === here && (stage === "fixed" || stage === "reopened" ? styles.postTurn : styles.postHere), stage === "closed" && styles.postClosed]}>
                {passed ? <Icon name="check" size={18} tint={color.onPaint} /> : null}
              </View>
              {i < 3 ? <View style={[styles.line, i < here && styles.linePassed]} /> : null}
            </View>
            {i === here ? (
              <View style={styles.legHere}>
                <Text style={styles.legNow}>{now}</Text>
                {children}
              </View>
            ) : (
              <Text style={[styles.legName, passed && { color: color.ink }]}>{name}</Text>
            )}
          </View>
        );
      })}
    </View>
  );
}

const REACHED: Record<Stage, number> = { received: 1, working: 2, reopened: 2, fixed: 3, closed: 4 };

/** The four steps of a complaint, the same in the chat, in the list and on its own page. */
export function Way({ stage, t, named = false, onDark = false }: { stage: Stage; t: Strings; named?: boolean; onDark?: boolean }) {
  const reached = REACHED[stage];
  const inside = useContext(Inside);
  const steps = [t.stReceived, t.stWorking, t.stepFixed, t.stepConfirm];
  return (
    <View style={styles.way} accessible accessibilityLabel={`${reached} / 4, ${steps[reached - 1]}`}>
      {steps.map((name, i) => (
        <View key={name} style={styles.step}>
          <View style={[styles.bar, inside && styles.barRound, onDark && styles.barOnDark]}>
            <Fill on={i < reached} delay={i * 90} style={[styles.done, stage === "closed" && { backgroundColor: color.green }, onDark && { backgroundColor: color.onPaint }]} />
          </View>
          {named ? <Text style={[styles.name, onDark && { color: color.onRoom }, i === reached - 1 && styles.nameNow, onDark && i === reached - 1 && { color: color.onPaint }]}>{name}</Text> : null}
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  leg: { flexDirection: "row", gap: 16 },
  rail: { width: 28, alignItems: "center" },
  post: { width: 28, height: 28, borderRadius: 14, borderWidth: 2, borderColor: color.control, backgroundColor: color.surface, alignItems: "center", justifyContent: "center" },
  postPassed: { borderColor: color.paint, backgroundColor: color.paint },
  postHere: { borderColor: color.paint, borderWidth: 8 },
  postTurn: { borderColor: color.ink, backgroundColor: color.yellow },
  postClosed: { borderWidth: 0, backgroundColor: color.green },
  line: { flex: 1, width: 4, minHeight: 22, backgroundColor: color.line },
  linePassed: { backgroundColor: color.paint },
  legHere: { flex: 1, gap: 12, paddingBottom: 28 },
  legNow: { fontFamily: bodyFont, fontSize: 24, lineHeight: 30, fontWeight: "700", color: color.ink },
  legName: { flex: 1, fontFamily: bodyFont, fontSize: 17, lineHeight: 28, color: color.muted, paddingBottom: 22 },
  stone: { width: 82, height: 110 },
  stoneSmall: { width: 60, height: 80 },
  faceSmall: { marginTop: 28, marginBottom: 4 },
  bigSmall: { fontSize: 25, lineHeight: 26 },
  wordSmall: { fontSize: 17, lineHeight: 22 },
  smallSmall: { fontSize: 12, lineHeight: 14 },
  face: { flex: 1, marginTop: 39, marginBottom: 6, alignItems: "center", justifyContent: "center" },
  big: { fontFamily: bodyFont, fontSize: 38, lineHeight: 39, fontWeight: "700", color: color.ink },
  word: { fontSize: 23, lineHeight: 30 },
  small: { fontFamily: bodyFont, fontSize: 13, lineHeight: 17, fontWeight: "600", color: color.ink, textAlign: "center" },
  way: { flexDirection: "row", gap: 6 },
  step: { flex: 1, gap: 6 },
  bar: { height: 6, backgroundColor: color.line, overflow: "hidden" },
  barRound: { height: 8, borderRadius: 4 },
  barOnDark: { backgroundColor: "rgba(255, 255, 255, 0.3)" },
  done: { height: "100%", backgroundColor: color.paint },
  name: { fontFamily: bodyFont, fontSize: 14, lineHeight: 20, color: color.muted },
  nameNow: { color: color.ink, fontWeight: "700" },
});

import React from "react";
import { ImageBackground, StyleSheet, Text, View } from "react-native";
import { daysUntil, type Stage, type Strings } from "../i18n/translations";
import { bodyFont, color, headingFont, headingWeight } from "../theme";
import { Icon } from "./Icon";
import { Fill } from "./motion";

/** Painted by scripts/landing/bake.mjs, from the same whitewash as the stone on the front page. */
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

/** A painted kilometre stone: how many days are left on the promise. */
export function Stone({ stage, due, t }: { stage: Stage; due: string; t: Strings }) {
  const done = stage === "fixed" || stage === "closed";
  const { big, small, cap } = stoneWords(due, t);
  return (
    <ImageBackground
      source={CAPS[!done ? cap : stage === "closed" ? "green" : "yellow"]}
      style={styles.stone}
      accessible
      accessibilityLabel={done ? undefined : `${big} ${small}`}
    >
      <View style={styles.face}>
        {done ? (
          <Icon name="check" size={40} tint={color.ink} />
        ) : (
          <>
            <Text style={[styles.big, big.length > 2 && styles.word]}>{big}</Text>
            <Text style={styles.small}>{small}</Text>
          </>
        )}
      </View>
    </ImageBackground>
  );
}

const REACHED: Record<Stage, number> = { received: 1, working: 2, reopened: 2, fixed: 3, closed: 4 };

/** The four steps of a complaint, the same in the chat, in the list and on its own page. */
export function Way({ stage, t, named = false }: { stage: Stage; t: Strings; named?: boolean }) {
  const reached = REACHED[stage];
  const steps = [t.stReceived, t.stWorking, t.stepFixed, t.stepConfirm];
  return (
    <View style={styles.way} accessible accessibilityLabel={`${reached} / 4, ${steps[reached - 1]}`}>
      {steps.map((name, i) => (
        <View key={name} style={styles.step}>
          <View style={styles.bar}>
            <Fill on={i < reached} delay={i * 90} style={[styles.done, stage === "closed" && { backgroundColor: color.green }]} />
          </View>
          {named ? <Text style={[styles.name, i === reached - 1 && styles.nameNow]}>{name}</Text> : null}
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  stone: { width: 82, height: 110 },
  face: { flex: 1, marginTop: 39, marginBottom: 6, alignItems: "center", justifyContent: "center" },
  big: { fontFamily: headingFont, fontSize: 38, lineHeight: 39, fontWeight: headingWeight, color: color.ink },
  word: { fontSize: 23, lineHeight: 30 },
  small: { fontFamily: bodyFont, fontSize: 13, lineHeight: 17, fontWeight: "600", color: color.ink, textAlign: "center" },
  way: { flexDirection: "row", gap: 6 },
  step: { flex: 1, gap: 6 },
  bar: { height: 8, borderRadius: 1, backgroundColor: color.line, overflow: "hidden" },
  done: { height: 8, backgroundColor: color.ink },
  name: { fontFamily: bodyFont, fontSize: 14, lineHeight: 20, color: color.muted },
  nameNow: { color: color.ink, fontWeight: "700" },
});

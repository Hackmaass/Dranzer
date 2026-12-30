import React from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import type { Scheme, SchemeFit } from "../api/client";
import { Icon, type IconName } from "../components/Icon";
import { KindRound } from "../components/Plate";
import type { AppLanguage } from "../i18n/translations";
import { bodyFont, color, ui } from "../theme";
import type { SchemeWords } from "./words";

/** One scheme in a list: the picture, its name, what it gives, and how it fits. */
export function SchemeRow({ scheme, fit, first, language, w, onPress }: { scheme: Scheme; fit?: SchemeFit["fit"]; first: boolean; language: AppLanguage; w: SchemeWords; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={({ pressed }) => [styles.row, !first && styles.line, pressed && { backgroundColor: color.amberTint }]}>
      <KindRound icon={scheme.icon as IconName} size={44} />
      <View style={styles.words}>
        <Text style={styles.name}>{scheme.name[language]}</Text>
        <Text numberOfLines={2} style={ui.small}>{scheme.gives[language]}</Text>
        {fit ? <FitTag fit={fit} w={w} /> : null}
      </View>
      <Icon name="next" size={20} tint={color.muted} />
    </Pressable>
  );
}

export function FitTag({ fit, w }: { fit: SchemeFit["fit"]; w: SchemeWords }) {
  return <Text style={[styles.tag, fit === "likely" && styles.likely, fit === "ask" && styles.ask]}>{w[fit]}</Text>;
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 14, paddingVertical: 14 },
  line: { borderTopWidth: 1, borderTopColor: color.line },
  words: { flex: 1, gap: 2 },
  name: { fontFamily: bodyFont, fontSize: 17, lineHeight: 24, fontWeight: "700", color: color.ink },
  tag: { alignSelf: "flex-start", marginTop: 4, paddingHorizontal: 10, borderRadius: 13, overflow: "hidden", fontFamily: bodyFont, fontSize: 14, lineHeight: 24, fontWeight: "600", backgroundColor: color.tint, color: color.ink },
  likely: { backgroundColor: color.green, color: color.onPaint },
  ask: { backgroundColor: color.amberTint, color: color.amber },
});

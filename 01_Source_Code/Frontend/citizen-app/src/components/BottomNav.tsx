import React from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { bodyFont, color } from "../theme";
import { Icon, type IconName } from "./Icon";

export interface Place {
  id: string;
  icon: IconName;
  label: string;
  /** What a screen reader says, when that is more than the label. */
  spoken: string;
  count?: number;
  countSays?: string;
}

/** The places of the app: a black bar under the thumb, or a row at the head of the black column on a wide screen. Gold says "you are here". */
export function BottomNav({ places, open, onOpen, bottom = 0, column = false }: { places: Place[]; open: string; onOpen: (id: string) => void; bottom?: number; column?: boolean }) {
  return (
    <View role="navigation" style={[styles.bar, column ? styles.column : { paddingBottom: 6 + bottom }]}>
      {places.map(({ id, icon, label, spoken, count, countSays }) => {
        const here = id === open;
        return (
          <Pressable
            key={id}
            accessibilityRole="button"
            accessibilityLabel={count ? `${spoken}, ${count}, ${countSays}` : spoken}
            {...({ "aria-current": here ? "page" : undefined } as object)}
            onPress={() => onOpen(id)}
            style={({ pressed }) => [styles.place, pressed && { opacity: 0.75 }]}
          >
            <View style={[styles.pill, here && styles.here]}>
              <Icon name={icon} size={24} tint={here ? color.ink : color.onRoom} />
              {count ? <Text maxFontSizeMultiplier={1} style={styles.count}>{count}</Text> : null}
            </View>
            <Text numberOfLines={1} maxFontSizeMultiplier={1.15} style={[styles.label, here && styles.labelHere]}>{label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { flexDirection: "row", backgroundColor: color.ink, paddingTop: 6, paddingHorizontal: 4 },
  column: { paddingHorizontal: 12, paddingBottom: 8 },
  place: { flex: 1, minWidth: 0, minHeight: 52, alignItems: "center", justifyContent: "center", gap: 2 },
  pill: { width: 56, height: 30, borderRadius: 15, alignItems: "center", justifyContent: "center" },
  here: { backgroundColor: color.yellow },
  count: { position: "absolute", top: -3, right: 4, minWidth: 18, height: 18, borderRadius: 9, overflow: "hidden", textAlign: "center", fontFamily: bodyFont, fontSize: 12, lineHeight: 18, fontWeight: "700", backgroundColor: color.red, color: color.onPaint },
  label: { fontFamily: bodyFont, fontSize: 13, lineHeight: 18, fontWeight: "600", color: color.onRoom },
  labelHere: { color: color.yellow },
});

import React, { useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import type { SchemeAbout } from "../api/client";
import { Icon } from "../components/Icon";
import { Button } from "../components/ui";
import { bodyFont, color, round, ui } from "../theme";
import { CHOICES, choiceLabel, type SchemeWords } from "./words";

type Field = keyof SchemeAbout;

/** One question about the person, with large answers. The age is typed, "life" takes several answers, the others go on at once. */
export function Question({ field, about, w, onAnswer, onSkip }: { field: Field; about: SchemeAbout; w: SchemeWords; onAnswer: (about: SchemeAbout) => void; onSkip?: () => void }) {
  const [age, setAge] = useState(about.age === undefined ? "" : String(about.age));
  const [life, setLife] = useState<string[]>(about.life ?? []);
  const years = /^\d{1,3}$/.test(age) && Number(age) <= 120 ? Number(age) : null;
  const why = w.why[field];
  const several = field === "life";
  const chosen = (value: string) => (several ? life.includes(value) : about[field] === value);

  return (
    <View style={styles.question}>
      <View style={styles.head}>
        <Text accessibilityRole="header" style={ui.h2}>{w.q[field]}</Text>
        {why ? <Text style={ui.small}>{why}</Text> : null}
      </View>
      {field === "age" ? (
        <TextInput
          accessibilityLabel={w.q.age}
          value={age}
          onChangeText={(text) => setAge(text.replace(/[०-९]/g, (d) => String(d.charCodeAt(0) - 0x966)).replace(/\D/g, ""))}
          inputMode="numeric"
          maxLength={3}
          onSubmitEditing={() => years !== null && onAnswer({ ...about, age: years })}
          style={[ui.input, styles.age]}
        />
      ) : (
        <View accessibilityRole={several ? undefined : "radiogroup"} style={styles.choices}>
          {CHOICES[field].map((value) => {
            const on = chosen(value);
            return (
              <Pressable
                key={value}
                accessibilityRole={several ? "checkbox" : "radio"}
                accessibilityState={{ checked: on }}
                aria-checked={on}
                onPress={() =>
                  several ? setLife((all) => (on ? all.filter((one) => one !== value) : [...all, value])) : onAnswer({ ...about, [field]: value })
                }
                style={({ pressed }) => [styles.choice, on && styles.on, pressed && { opacity: 0.8 }]}
              >
                <Text style={[ui.strong, styles.choiceText]}>{choiceLabel(field, value, w)}</Text>
                {on ? <Icon name="check" size={20} tint={color.ink} /> : null}
              </Pressable>
            );
          })}
        </View>
      )}
      <View style={styles.foot}>
        {onSkip ? <Button kind="quiet" label={w.skip} onPress={onSkip} /> : null}
        {field === "age" ? <Button kind="primary" label={w.next} disabled={years === null} onPress={() => years !== null && onAnswer({ ...about, age: years })} style={styles.next} /> : null}
        {several ? <Button kind="primary" label={life.length ? w.next : w.noneOf} onPress={() => onAnswer({ ...about, life: life as SchemeAbout["life"] })} style={styles.next} /> : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  question: { gap: 16 },
  head: { gap: 4 },
  age: { width: 120, borderRadius: round.part, fontFamily: bodyFont, fontSize: 28, lineHeight: 36, fontWeight: "700", textAlign: "center" },
  choices: { gap: 8 },
  choice: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 12, minHeight: 52, paddingHorizontal: 16, paddingVertical: 10, borderRadius: round.part, borderWidth: 1, borderColor: color.control, backgroundColor: color.surface },
  on: { backgroundColor: color.yellow, borderColor: color.ink },
  choiceText: { flexShrink: 1 },
  foot: { flexDirection: "row", alignItems: "center", gap: 12 },
  next: { flex: 1 },
});

import React, { useState } from "react";
import { Linking, Platform, Pressable, ScrollView, Share, StyleSheet, Text, View } from "react-native";
import { citizenApi, type SchemeAbout } from "../api/client";
import { useBack } from "../components/Back";
import { Icon, type IconName } from "../components/Icon";
import { LanguageSelector } from "../components/LanguageSelector";
import { Button, Notice } from "../components/ui";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import { errorText, TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { Question } from "../schemes/Questions";
import type { AboutStore } from "../schemes/useAbout";
import { answerText, QUESTIONS, SCHEME_WORDS } from "../schemes/words";
import { color, pane, tall, ui } from "../theme";

export function ProfileScreen({
  onLeave, language, onChangeLanguage, store, unsent, onErase,
}: {
  /** The phone's Back key when nothing is open here. */
  onLeave: () => void;
  language: AppLanguage;
  onChangeLanguage: (language: AppLanguage) => void;
  store: AboutStore;
  /** A message still waits on this device. Logging out deletes it. */
  unsent: boolean;
  onErase: () => Promise<void>;
}) {
  const t = TRANSLATIONS[language];
  const w = SCHEME_WORDS[language];
  const { signOut, authMode, citizenName, citizenPhone, baseUrl, getActiveToken } = useCitizenAuth();
  const [field, setField] = useState<keyof SchemeAbout | null>(null);
  const [asking, setAsking] = useState<"erase" | "logOut" | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useBack(true, () => {
    if (field === null && asking === null) return onLeave();
    setField(null);
    setAsking(null);
  });
  const { about, prefs } = store;
  const said = QUESTIONS.some((one) => about[one] !== undefined);

  const logOut = () => (authMode === "registered" && !unsent ? signOut() : setAsking("logOut"));
  const erase = async () => {
    setNote(null);
    try {
      await onErase();
      setAsking(null);
    } catch (error) {
      setNote(errorText(error, language));
    }
  };

  const download = async () => {
    const token = getActiveToken();
    if (!token || busy) return;
    setBusy(true);
    setNote(null);
    try {
      const [complaints, chat] = await Promise.all([citizenApi.getMyGrievances(baseUrl, token), citizenApi.readChat(baseUrl, token, language)]);
      const text = JSON.stringify({ saved_at: new Date().toISOString(), name: citizenName, phone: citizenPhone, about, complaints, chat: chat.messages }, null, 2);
      if (Platform.OS === "web") {
        const address = URL.createObjectURL(new Blob([text], { type: "application/json" }));
        const link = Object.assign(document.createElement("a"), { href: address, download: "takrarsathi-my-data.json" });
        link.click();
        setTimeout(() => URL.revokeObjectURL(address), 10_000);
      } else await Share.share({ title: w.dataTitle, message: text });
    } catch (error) {
      setNote(errorText(error, language) || w.failed);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ScrollView style={styles.fill} contentContainerStyle={styles.page} keyboardShouldPersistTaps="handled">
      <Text accessibilityRole="header" style={[ui.h1, tall(40)]}>{w.profile}</Text>
      <View style={styles.who}>
        <View style={styles.face}><Icon name="person" size={28} tint={color.ink} /></View>
        <View style={styles.fill}>
          <Text style={[ui.h2, styles.light]}>{authMode === "anonymous" ? w.noNumber : citizenName || citizenPhone}</Text>
          {authMode !== "anonymous" && citizenName ? <Text style={[ui.body, styles.light]}>{citizenPhone}</Text> : null}
          <Text style={[ui.small, styles.quiet]}>{authMode === "anonymous" ? w.noNumberText : authMode === "registered" ? w.checkedNumber : w.unchecked}</Text>
        </View>
      </View>
      {note ? <Notice tone="attention">{note}</Notice> : null}

      <Section title={w.settings}>
        <View style={styles.pad}><LanguageSelector value={language} onChange={onChangeLanguage} /></View>
        <Switch label={w.readAloud} on={prefs.readAloud} says={[w.keepOn, w.keepOff]} onPress={() => store.savePrefs({ readAloud: !prefs.readAloud })} />
      </Section>

      <Section title={w.about} text={w.aboutText}>
        {QUESTIONS.map((one, i) =>
          field === one ? (
            <View key={one} style={[styles.pad, i > 0 && styles.line]}>
              <Question
                field={one}
                about={about}
                w={w}
                onSkip={() => {
                  store.saveAbout({ ...about, [one]: undefined });
                  setField(null);
                }}
                onAnswer={(next) => {
                  store.saveAbout(next);
                  setField(null);
                }}
              />
            </View>
          ) : (
            <Pressable key={one} accessibilityRole="button" accessibilityHint={w.edit} onPress={() => setField(one)} style={({ pressed }) => [styles.row, i > 0 && styles.line, pressed && styles.pressed]}>
              <View style={styles.fill}>
                <Text style={ui.small}>{w.q[one]}</Text>
                <Text style={[ui.strong, about[one] === undefined && styles.unsaid]}>{answerText(one, about, w)}</Text>
              </View>
              <Icon name="next" size={20} tint={color.muted} />
            </Pressable>
          )
        )}
      </Section>

      <Section title={w.privacy}>
        <Switch label={w.keep} text={w.keepText} on={prefs.keep} says={[w.keepOn, w.keepOff]} onPress={() => store.savePrefs({ keep: !prefs.keep })} />
        {[...w.facts, t.eraseNote].map((fact) => (
          <View key={fact} style={[styles.fact, styles.line]}>
            <Icon name="lock" size={18} tint={color.paint} />
            <Text style={[ui.small, styles.fill, { color: color.ink }]}>{fact}</Text>
          </View>
        ))}
      </Section>

      <Section title={w.yourData}>
        <Line icon="save" label={w.download} text={w.downloadText} onPress={() => void download()} />
        {said ? <Line icon="close" label={w.forget} line onPress={() => { store.saveAbout({}); setNote(w.forgotten); }} /> : null}
        {asking === "erase" ? (
          <Sure text={t.eraseNote} yes={t.eraseChat} no={t.cancel} onYes={() => void erase()} onNo={() => setAsking(null)} />
        ) : (
          <Line icon="chat" label={t.eraseChat} line onPress={() => setAsking("erase")} />
        )}
      </Section>

      <Section title={w.help}>
        <Line icon="siren" label={w.emergency} onPress={() => void Linking.openURL("tel:112")} />
        <Text style={[ui.small, styles.pad, styles.line]}>{w.prototype}</Text>
      </Section>

      {asking === "logOut" ? (
        <View style={styles.pane}>
          <Sure text={[unsent && t.logOutUnsent, authMode !== "registered" && t.logOutNote].filter(Boolean).join(" ")} yes={t.logOut} no={t.cancel} onYes={signOut} onNo={() => setAsking(null)} />
        </View>
      ) : (
        <Button label={t.logOut} onPress={logOut} />
      )}
    </ScrollView>
  );
}

function Section({ title, text, children }: { title: string; text?: string; children: React.ReactNode }) {
  return (
    <View style={styles.section}>
      <View>
        <Text accessibilityRole="header" style={ui.h2}>{title}</Text>
        {text ? <Text style={ui.small}>{text}</Text> : null}
      </View>
      <View style={styles.pane}>{children}</View>
    </View>
  );
}

function Line({ icon, label, text, line, onPress }: { icon: IconName; label: string; text?: string; line?: boolean; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={text ? `${label}. ${text}` : label} onPress={onPress} style={({ pressed }) => [styles.row, line && styles.line, pressed && styles.pressed]}>
      <Icon name={icon} size={22} tint={color.paint} />
      <View style={styles.fill}>
        <Text style={ui.strong}>{label}</Text>
        {text ? <Text style={ui.small}>{text}</Text> : null}
      </View>
    </Pressable>
  );
}

/** The state is a word too, never colour alone. */
function Switch({ label, text, on, says, onPress }: { label: string; text?: string; on: boolean; says: [string, string]; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="switch" accessibilityLabel={label} accessibilityState={{ checked: on }} aria-checked={on} onPress={onPress} style={styles.row}>
      <View style={styles.fill}>
        <Text style={ui.strong}>{label}</Text>
        {text ? <Text style={ui.small}>{text}</Text> : null}
      </View>
      <View style={styles.switch}>
        <View style={[styles.track, on && styles.trackOn]}><View style={styles.knob} /></View>
        <Text style={ui.small}>{says[on ? 0 : 1]}</Text>
      </View>
    </Pressable>
  );
}

function Sure({ text, yes, no, onYes, onNo }: { text: string; yes: string; no: string; onYes: () => void; onNo: () => void }) {
  return (
    <View accessibilityLiveRegion="polite" style={[styles.pad, styles.sure]}>
      <Text style={ui.body}>{text}</Text>
      <Button kind="primary" label={yes} onPress={onYes} />
      <Button kind="quiet" label={no} onPress={onNo} />
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  page: { width: "100%", maxWidth: 720, alignSelf: "center", paddingHorizontal: 16, paddingTop: 12, paddingBottom: 32, gap: 16 },
  who: { flexDirection: "row", alignItems: "center", gap: 14, padding: 16, borderRadius: 28, backgroundColor: color.ink },
  face: { width: 56, height: 56, borderRadius: 28, alignItems: "center", justifyContent: "center", backgroundColor: color.yellow },
  light: { color: color.onPaint },
  quiet: { color: color.onRoom },
  section: { gap: 8, marginTop: 12 },
  pane: { ...pane, overflow: "hidden" },
  pad: { padding: 16 },
  line: { borderTopWidth: 1, borderTopColor: color.line },
  row: { flexDirection: "row", alignItems: "center", gap: 14, minHeight: 60, paddingHorizontal: 16, paddingVertical: 10 },
  pressed: { backgroundColor: color.amberTint },
  unsaid: { color: color.muted, fontWeight: "400" },
  fact: { flexDirection: "row", gap: 12, paddingHorizontal: 16, paddingVertical: 12 },
  switch: { alignItems: "center", minWidth: 48 },
  track: { width: 48, height: 28, borderRadius: 14, padding: 3, backgroundColor: color.control, alignItems: "flex-start" },
  trackOn: { backgroundColor: color.paint, alignItems: "flex-end" },
  knob: { width: 22, height: 22, borderRadius: 11, backgroundColor: color.surface },
  sure: { gap: 8 },
});

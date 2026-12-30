import React, { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { citizenApi, type Scheme, type SchemeAnswer } from "../api/client";
import { MicrophoneDenied, startRecording, type Recording } from "../chat/recorder";
import { useReader } from "../chat/useTalk";
import { Icon } from "../components/Icon";
import { ListenButton } from "../components/ListenButton";
import { Arrive } from "../components/motion";
import { Button, Notice } from "../components/ui";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import { errorText, TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { bodyFont, color, floating, pane, round, ui } from "../theme";
import { Question } from "./Questions";
import { SchemeRow } from "./SchemeRow";
import type { AboutStore } from "./useAbout";
import type { SchemeWords } from "./words";

export interface Turn {
  id: number;
  /** Null: spoken, and not understood yet. */
  me: string | null;
  answer?: SchemeAnswer;
}
const LONGEST_SECONDS = 60;

/** The conversation about schemes. It is not saved anywhere: closing the app ends it. */
export function Helper({
  language, w, store, schemes, topic, turns, setTurns, active, onOpen,
}: {
  language: AppLanguage;
  w: SchemeWords;
  store: AboutStore;
  schemes: Scheme[];
  /** The scheme that the question is about. */
  topic: Scheme | null;
  turns: Turn[];
  setTurns: React.Dispatch<React.SetStateAction<Turn[]>>;
  active: boolean;
  onOpen: (id: string) => void;
}) {
  const t = TRANSLATIONS[language];
  const { baseUrl, getActiveToken } = useCitizenAuth();
  const reader = useReader(language);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [skipped, setSkipped] = useState<number | null>(null);
  const [seconds, setSeconds] = useState<number | null>(null);
  const recording = useRef<Recording | null>(null);
  const scroll = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const here = useRef(true);
  const { stop } = reader;

  const drop = () => {
    recording.current?.cancel();
    recording.current = null;
    setSeconds(null);
  };
  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false;
      recording.current?.cancel();
    };
  }, []);
  useEffect(() => {
    if (active) return;
    stop();
    drop();
  }, [active, stop]);

  const ask = async (said: { question?: string; clip?: { base64: string; mimeType: string; seconds: number } }, about = store.about) => {
    const token = getActiveToken();
    if (!token || busy) return;
    stop();
    setNote(null);
    setBusy(true);
    const id = Date.now();
    const history = turns.filter((one) => one.answer).slice(-3).flatMap((one) => [
      { who: "me" as const, text: (one.me ?? "").slice(0, 600) },
      { who: "helper" as const, text: one.answer!.text.slice(0, 1000) },
    ]);
    setTurns((all) => [...all, { id, me: said.question ?? null }]);
    try {
      const answer = await citizenApi.askSchemes(baseUrl, token, {
        question: said.question, audio_base64: said.clip?.base64, audio_mime_type: said.clip?.mimeType, audio_seconds: said.clip?.seconds,
        language, about, history, scheme_id: topic?.id,
      });
      setTurns((all) => all.map((one) => (one.id === id ? { id, me: answer.question, answer } : one)));
      if (here.current && (store.prefs.readAloud || said.clip)) void reader.read(String(id), answer.text);
    } catch (error) {
      // The words come back into the field, so nobody has to write them twice.
      setTurns((all) => all.filter((one) => one.id !== id));
      if (!here.current) return;
      if (said.question) setText(said.question);
      setNote(said.clip ? w.failed : errorText(error, language) || w.failed);
    } finally {
      if (here.current) setBusy(false);
    }
  };

  const send = () => {
    const question = text.trim();
    if (!question || busy) return;
    setText("");
    void ask({ question });
  };

  const finish = async () => {
    const current = recording.current;
    recording.current = null;
    setSeconds(null);
    const clip = await current?.stop().catch(() => null);
    if (clip) void ask({ clip });
  };
  const speak = async () => {
    stop();
    setNote(null);
    setSeconds(0);
    try {
      const started = await startRecording();
      if (here.current) recording.current = started;
      else started.cancel();
    } catch (error) {
      setSeconds(null);
      setNote(error instanceof MicrophoneDenied ? t.micDenied : t.micFailed);
    }
  };
  const listening = seconds !== null;
  useEffect(() => {
    if (!listening) return;
    const timer = setInterval(() => {
      const length = recording.current?.seconds() ?? 0;
      setSeconds(Math.floor(length));
      if (length >= LONGEST_SECONDS) void finish();
    }, 250);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listening]);

  const last = turns.at(-1);
  return (
    <View style={styles.fill}>
      <ScrollView ref={scroll} style={styles.fill} contentContainerStyle={styles.page} keyboardShouldPersistTaps="handled" accessibilityLiveRegion="polite" onContentSizeChange={() => scroll.current?.scrollToEnd({ animated: false })}>
        {topic ? <Text style={ui.strong}>{topic.name[language]}</Text> : null}
        {!turns.length ? (
          <View style={styles.examples}>
            <Text style={ui.body}>{w.helperHello}</Text>
            {w.examples.map((example) => (
              <Button key={example} label={example} onPress={() => void ask({ question: example })} style={styles.example} />
            ))}
          </View>
        ) : null}
        {turns.map((turn) => (
          <View key={turn.id} style={styles.turn}>
            {turn.me ? <View style={styles.mine}><Text style={[styles.words, { color: color.onPaint }]}>{turn.me}</Text></View> : null}
            {turn.answer ? (
              <Arrive y={12} style={styles.answer}>
                <View style={styles.theirs}>
                  <Text style={styles.words}>{turn.answer.text}</Text>
                  <ListenButton on={reader.reading === String(turn.id)} onPress={() => void reader.read(String(turn.id), turn.answer!.text)} t={t} />
                </View>
                {turn.answer.cards.length ? (
                  <View style={styles.cards}>
                    {turn.answer.cards.map((card, i) => {
                      const scheme = schemes.find((one) => one.id === card.id);
                      return scheme ? <SchemeRow key={card.id} first={!i} scheme={scheme} fit={Object.keys(store.about).length ? card.fit : undefined} language={language} w={w} onPress={() => onOpen(card.id)} /> : null;
                    })}
                  </View>
                ) : null}
                {turn === last && turn.answer.next && !busy && skipped !== turn.id ? (
                  <View style={styles.next}>
                    <Question
                      key={turn.answer.next}
                      field={turn.answer.next}
                      about={store.about}
                      w={w}
                      onSkip={() => setSkipped(turn.id)}
                      onAnswer={(about) => {
                        store.saveAbout(about);
                        void ask({ question: turn.me ?? "" }, about);
                      }}
                    />
                  </View>
                ) : null}
              </Arrive>
            ) : (
              <View style={styles.waiting}><ActivityIndicator color={color.ink} /><Text style={ui.small}>{w.thinking}</Text></View>
            )}
          </View>
        ))}
      </ScrollView>
      <View style={styles.dock}>
        {note ? <Notice tone="attention">{note}</Notice> : reader.silent ? <Notice tone="attention">{t.noVoice}</Notice> : null}
        <View style={styles.row}>
          {listening ? (
            <>
              <Button kind="quiet" label={t.cancel} onPress={drop} />
              <Button kind="primary" label={`${w.stopSpeak} 0:${String(Math.min(seconds, 59)).padStart(2, "0")}`} onPress={() => void finish()} style={styles.fill} />
            </>
          ) : (
            <>
              <TextInput
                accessibilityLabel={w.askHere}
                value={text}
                onChangeText={setText}
                placeholder={w.askHere}
                placeholderTextColor={color.muted}
                maxLength={600}
                returnKeyType="send"
                submitBehavior={Platform.OS === "web" ? "submit" : undefined}
                onSubmitEditing={send}
                style={[ui.input, styles.input]}
              />
              {text.trim() ? (
                <Pressable accessibilityRole="button" accessibilityLabel={w.send} disabled={busy} onPress={send} style={[styles.round, { backgroundColor: color.ink }, busy && { opacity: 0.5 }]}>
                  <Icon name="send" tint={color.onPaint} />
                </Pressable>
              ) : (
                <Pressable accessibilityRole="button" accessibilityLabel={w.speak} disabled={busy} onPress={() => void speak()} style={[styles.round, busy && { opacity: 0.5 }]}>
                  <Icon name="mic" tint={color.ink} />
                </Pressable>
              )}
            </>
          )}
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  page: { width: "100%", maxWidth: 720, alignSelf: "center", paddingHorizontal: 16, paddingBottom: 24, gap: 20 },
  examples: { gap: 8 },
  example: { alignItems: "flex-start" },
  turn: { gap: 12 },
  mine: { alignSelf: "flex-end", maxWidth: "88%", paddingHorizontal: 16, paddingVertical: 10, borderRadius: round.card, borderBottomRightRadius: 6, backgroundColor: color.paint },
  answer: { gap: 12 },
  theirs: { ...pane, paddingHorizontal: 16, paddingTop: 12, borderBottomLeftRadius: 6 },
  words: { fontFamily: bodyFont, fontSize: 17, lineHeight: 27, color: color.ink },
  cards: { ...pane, overflow: "hidden" },
  next: { ...pane, padding: 16 },
  waiting: { flexDirection: "row", alignItems: "center", gap: 8 },
  dock: { width: "100%", maxWidth: 720, alignSelf: "center", paddingHorizontal: 8, paddingBottom: 8, gap: 8 },
  row: { flexDirection: "row", alignItems: "center", gap: 8, padding: 8, borderRadius: round.pane + 4, backgroundColor: color.surface, boxShadow: floating },
  input: { flex: 1, minWidth: 0, borderRadius: 26, outlineColor: color.paint },
  round: { width: 52, height: 52, borderRadius: 26, alignItems: "center", justifyContent: "center", backgroundColor: color.yellow },
});

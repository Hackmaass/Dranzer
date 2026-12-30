import * as ImagePicker from "expo-image-picker";
import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Image,
  KeyboardAvoidingView,
  Linking,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  type LayoutChangeEvent,
  type TextStyle,
} from "react-native";
import type { CategoryItem, ChatMessage } from "../api/client";
import { MicrophoneDenied, startRecording, type Recording } from "../chat/recorder";
import type { Chat, Outgoing, Saying } from "../chat/useChat";
import { useReader, useTalk } from "../chat/useTalk";
import { Icon, type IconName } from "../components/Icon";
import { ListenButton } from "../components/ListenButton";
import { Stone, Way } from "../components/Milestone";
import { Arrive, Voice } from "../components/motion";
import { Band, KindIcon } from "../components/Plate";
import { Button, Fact, Notice } from "../components/ui";
import { errorText, PROBLEMS, stageText, TRANSLATIONS, type AppLanguage, type ProblemName, type Strings } from "../i18n/translations";
import { kindNamed } from "../kinds";
import { bodyFont, color, ui } from "../theme";

const LONGEST_SECONDS = 60;
// In a browser the text box grows with the words. The Android app does that by itself.
const GROWS = Platform.OS === "web" ? ({ fieldSizing: "content" } as unknown as TextStyle) : undefined;

export function ChatScreen({
  chat,
  active,
  language,
  categories,
  onOpenCase,
}: {
  chat: Chat;
  active: boolean;
  language: AppLanguage;
  categories: CategoryItem[];
  onOpenCase: (id: string) => void;
}) {
  const t = TRANSLATIONS[language];
  const talk = useTalk(chat, language);
  const reader = useReader(language);
  const [text, setText] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [choosingPhoto, setChoosingPhoto] = useState(false);
  const recording = useRef<Recording | null>(null);
  const [seconds, setSeconds] = useState<number | null>(null); // Null: not recording.
  const scroll = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const seen = useRef({ content: 0, view: 0, newest: 0 });
  const { messages, outgoing } = chat;
  // What was here when the chat opened stands still. Only what comes later glides in.
  const old = useRef<Set<string> | null>(null);
  if (messages && !old.current) old.current = new Set(messages.map((message) => message.id));
  const talking = talk.state !== "off";
  const { stop: stopTalking } = talk;
  const { stop: stopReading } = reader;

  const dropRecording = () => {
    recording.current?.cancel();
    recording.current = null;
    setSeconds(null);
  };

  // Leaving the chat frees the microphone and ends the voice.
  useEffect(() => {
    if (active) return;
    stopTalking();
    stopReading();
    dropRecording();
  }, [active, stopTalking, stopReading]);
  useEffect(() => () => recording.current?.cancel(), []);

  const say = (saying: Saying) => {
    setNote(null);
    talk.setProblem(null);
    talk.say(saying);
  };

  const sendText = () => {
    const words = text.trim();
    if (!words) return;
    setText("");
    say({ text: words });
  };

  const finishRecording = async () => {
    const current = recording.current;
    recording.current = null;
    setSeconds(null);
    const clip = await current?.stop().catch(() => null);
    if (clip) say({ clip });
  };

  const record = async () => {
    if (recording.current) return finishRecording();
    stopTalking();
    stopReading();
    setNote(null);
    setSeconds(0);
    try {
      recording.current = await startRecording();
    } catch (error) {
      setSeconds(null);
      setNote(error instanceof MicrophoneDenied ? t.micDenied : t.micFailed);
    }
  };

  const isRecording = seconds !== null;
  useEffect(() => {
    if (!isRecording) return;
    const timer = setInterval(() => {
      const length = recording.current?.seconds() ?? 0;
      setSeconds(Math.floor(length));
      if (length >= LONGEST_SECONDS) void finishRecording();
    }, 250);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isRecording]);

  const pickPhoto = async (camera: boolean) => {
    setChoosingPhoto(false);
    setNote(null);
    try {
      if (Platform.OS !== "web") {
        const permission = camera
          ? await ImagePicker.requestCameraPermissionsAsync()
          : await ImagePicker.requestMediaLibraryPermissionsAsync();
        if (!permission.granted) return setNote(t.photoDenied);
      }
      const options: ImagePicker.ImagePickerOptions = { mediaTypes: ["images"], quality: 0.6, exif: false };
      const result = camera ? await ImagePicker.launchCameraAsync(options) : await ImagePicker.launchImageLibraryAsync(options);
      const asset = result.assets?.[0];
      if (asset) say({ photo: { uri: asset.uri, mimeType: asset.mimeType || "image/jpeg" } });
    } catch {
      setNote(t.photoDenied);
    }
  };

  /** Show the end of the chat. When the newest message is longer than the screen, show where it begins. */
  const follow = (change: Partial<typeof seen.current>) => {
    Object.assign(seen.current, change);
    const end = () => {
      const { content, view, newest } = seen.current;
      scroll.current?.scrollTo({ y: Math.max(0, Math.min(content - view, newest - 16)), animated: false });
    };
    end();
    // Android tells the new size before it can scroll there, and stops at the old end. With the keyboard open that hid the buttons.
    if (Platform.OS !== "web") setTimeout(end, 80);
  };
  const isNewest = (index: number) => index === (messages?.length ?? 0) + outgoing.length - 1;
  const follows = (index: number) =>
    isNewest(index) ? (event: LayoutChangeEvent) => follow({ newest: event.nativeEvent.layout.y }) : undefined;

  // Nobody has said anything yet: the greeting is the title of the page.
  const first = messages?.length === 1 && !outgoing.length && messages[0].from === "helper" && !messages[0].buttons.length ? messages[0] : null;
  const title = first ? first.text.lastIndexOf("?") + 1 || first.text.length : 0;

  const busyMic = talking || seconds !== null;
  const actions = (big: boolean) => (
    <>
      <Action big={big} icon="mic" label={t.speak} main disabled={busyMic} onPress={() => void record()} />
      <Action
        big={big}
        icon="talk"
        label={t.talk}
        disabled={busyMic}
        onPress={() => {
          reader.stop();
          talk.start();
        }}
      />
    </>
  );
  // A phone's browser offers the camera itself.
  const photoAction = (big: boolean) => (
    <Action big={big} icon="camera" label={t.photo} disabled={busyMic} onPress={() => (Platform.OS === "web" ? void pickPhoto(false) : setChoosingPhoto(true))} />
  );

  const problem = note ?? (talk.problem ? t[talk.problem] : reader.silent ? t.noVoice : null);

  return (
    <KeyboardAvoidingView style={styles.fill} behavior={Platform.OS === "web" ? undefined : "padding"}>
      <ScrollView
        ref={scroll}
        style={styles.fill}
        contentContainerStyle={first ? undefined : styles.messages}
        keyboardShouldPersistTaps="handled"
        accessibilityLiveRegion="polite"
        onLayout={(event) => follow({ view: event.nativeEvent.layout.height })}
        onContentSizeChange={(_, content) => follow({ content })}
      >
        {!messages ? <ActivityIndicator accessibilityLabel={t.updating} color={color.ink} size="large" /> : null}
        {first ? (
          <Band width={720}>
            <Text style={styles.helloText}>
              <Text accessibilityRole="header" style={styles.helloTitle}>{first.text.slice(0, title)}</Text>
              {`\n${first.text.slice(title).trim()}`}
            </Text>
            <View style={styles.bigActions}>
              {actions(true)}
              {photoAction(true)}
            </View>
            <ListenButton on={reader.reading === first.id} onPress={() => void reader.read(first.id, first.say || first.text)} t={t} tint={color.onPaint} />
          </Band>
        ) : null}
        {(first ? [] : messages)?.map((message, index) => (
          <View key={message.id} onLayout={follows(index)}>
            <Bubble
              isNew={!old.current?.has(message.id)}
              message={message}
              photo={chat.photos[message.id]}
              last={isNewest(index)}
              t={t}
              language={language}
              categories={categories}
              reading={reader.reading === message.id}
              onListen={() => {
                stopTalking();
                void reader.read(message.id, message.say || message.text);
              }}
              onButton={(id, label) => say({ button: id, label })}
              onOpenCase={onOpenCase}
            />
          </View>
        ))}
        {messages && !outgoing.length && !messages.some((message) => message.from === "me") ? (
          <View style={[styles.common, first && [styles.middle, styles.under1]]}>
            <Text style={ui.h2}>{t.common}</Text>
            <View style={styles.tiles}>
              {(Object.keys(PROBLEMS) as ProblemName[]).map((name) => {
                const [label, sentence] = PROBLEMS[name][language];
                return (
                  <Pressable
                    key={name}
                    accessibilityRole="button"
                    accessibilityLabel={label}
                    onPress={() => say({ text: sentence })}
                    style={({ pressed }) => [styles.tile, pressed && styles.pressed]}
                  >
                    <KindIcon icon={name} size={36} />
                    <Text style={styles.tileText}>{label}</Text>
                  </Pressable>
                );
              })}
            </View>
          </View>
        ) : null}
        {outgoing.map((item, index) => (
          <View key={item.id} onLayout={follows((messages?.length ?? 0) + index)} style={styles.pending}>
            <Pending
              item={item}
              language={language}
              t={t}
              onAgain={() => chat.tryAgain(item)}
              onRemove={() => chat.remove(item)}
            />
          </View>
        ))}
      </ScrollView>

      <View style={styles.dock}>
        <View style={styles.bottom}>
          {problem ? <Notice tone="attention">{problem}</Notice> : null}
          {talking ? (
            <>
              <View style={styles.talkRow}>
                <View style={styles.round}>
                  <Icon name={talk.state === "speaking" ? "speaker" : "mic"} size={32} tint={color.onPaint} />
                </View>
                <Text accessibilityLiveRegion="polite" style={styles.talkState}>
                  {talk.state === "off" ? "" : t[talk.state]}
                </Text>
                {talk.state === "listening" ? <Voice level={talk.level} tint={color.paint} /> : null}
              </View>
              <Button label={t.talkStop} onPress={stopTalking} style={styles.talkStop} />
            </>
          ) : isRecording ? (
            <>
              <View style={styles.recording}>
                <View style={styles.dot} />
                <Text style={[ui.strong, styles.shrink]}>{t.recording}</Text>
                <Voice level={() => recording.current?.level() ?? -160} tint={color.paint} />
                <Text style={styles.time}>0:{String(Math.min(seconds, 59)).padStart(2, "0")}</Text>
              </View>
              <View style={styles.row}>
                <Button kind="quiet" label={t.cancel} onPress={dropRecording} style={styles.tall} />
                <Button kind="primary" label={t.sendVoice} onPress={() => void finishRecording()} style={[styles.fill, styles.tall]} />
              </View>
            </>
          ) : choosingPhoto ? (
            <View style={styles.row}>
              <Button label={t.takePhoto} onPress={() => void pickPhoto(true)} style={[styles.fill, styles.tall]} />
              <Button label={t.choosePhoto} onPress={() => void pickPhoto(false)} style={[styles.fill, styles.tall]} />
              <Button kind="quiet" label={t.cancel} onPress={() => setChoosingPhoto(false)} style={styles.tall} />
            </View>
          ) : (
            <>
              <View style={styles.row}>
                {first || text.trim() ? null : photoAction(false)}
                <TextInput
                  accessibilityLabel={t.typeHere}
                  value={text}
                  onChangeText={setText}
                  placeholder={t.typeHere}
                  placeholderTextColor={color.muted}
                  multiline
                  rows={Platform.OS === "web" ? 1 : undefined}
                  maxLength={2000}
                  submitBehavior="submit"
                  onSubmitEditing={sendText}
                  style={[ui.input, styles.input, GROWS]}
                />
                {text.trim() ? (
                  <Pressable accessibilityRole="button" accessibilityLabel={t.sendVoice} onPress={sendText} style={styles.send}>
                    <Icon name="send" size={24} tint={color.onPaint} />
                  </Pressable>
                ) : first ? null : (
                  actions(false)
                )}
              </View>
            </>
          )}
        </View>
      </View>
    </KeyboardAvoidingView>
  );
}

/** Large on the green of the first screen, small beside the text field later. */
function Action({ icon, label, onPress, big, main = false, disabled }: { icon: IconName; label: string; onPress: () => void; big: boolean; main?: boolean; disabled: boolean }) {
  const tint = main ? color.ink : big ? color.onPaint : color.paint;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [
        styles.action,
        big && styles.actionBig,
        main && (big ? styles.mainBig : styles.main),
        main ? styles.gold : big && styles.outlined,
        pressed && styles.pushed,
      ]}
    >
      <Icon name={icon} size={big ? (main ? 48 : 28) : 24} tint={tint} />
      <Text style={[styles.actionText, big && styles.actionTextBig, main && big && styles.mainText, { color: main ? color.ink : big ? color.onPaint : color.ink }]}>{label}</Text>
    </Pressable>
  );
}

function Bubble({
  isNew,
  message,
  photo,
  last,
  t,
  language,
  categories,
  reading,
  onListen,
  onButton,
  onOpenCase,
}: {
  isNew: boolean;
  message: ChatMessage;
  photo?: string;
  last: boolean;
  t: Strings;
  language: AppLanguage;
  categories: CategoryItem[];
  reading: boolean;
  onListen: () => void;
  onButton: (id: string, label: string) => void;
  onOpenCase: (id: string) => void;
}) {
  if (message.from === "me") {
    return (
      <View style={[styles.bubble, styles.mine]}>
        {photo ? <Image accessibilityLabel={t.photoBefore} source={{ uri: photo }} style={styles.photo} /> : null}
        {message.text ? <Text style={[styles.words, styles.onInk]}>{message.text}</Text> : null}
        {message.photo && !photo ? <Text style={[ui.small, styles.onInk]}>{t.photo}</Text> : null}
        {message.voice ? <Text style={[ui.small, styles.onInk]}>{t.voiceMessage}</Text> : null}
      </View>
    );
  }
  const { draft, case: item } = message;
  return (
    <Arrive on={isNew} y={14} style={styles.helper}>
      <View style={[styles.bubble, styles.theirs]}>
        <Text style={styles.words}>{message.text}</Text>
        {message.help.map((help) => (
          <Pressable
            key={help.number}
            accessibilityRole="button"
            onPress={() => void Linking.openURL(`tel:${help.number}`)}
            style={styles.help}
          >
            <Text style={styles.helpText}>{help.label}</Text>
          </Pressable>
        ))}
        <View style={styles.under}>
          <ListenButton on={reading} onPress={onListen} t={t} />
        </View>
      </View>
      {draft ? (
        <View style={styles.card}>
          <View style={styles.beside}>
            {draft.kind ? <KindIcon icon={kindNamed(draft.kind, language, categories)} /> : null}
            <View style={styles.cardWords}>
              <Text style={ui.small}>{t.cardWhat}</Text>
              <Text style={ui.h2}>{draft.what}</Text>
            </View>
          </View>
          <View>
            <Fact label={t.cardKind} value={draft.kind ?? ""} />
            <Fact label={t.cardPlace} value={[draft.place, draft.taluka].filter(Boolean).join(", ")} />
            <Fact label={t.cardSince} value={draft.since} />
            <Fact label={t.cardUrgency} value={draft.urgency ? t[`urgency${draft.urgency}`] : ""} />
            <Fact label={t.cardMissing} value={(draft.missing ?? []).map((name) => t[`missing_${name}`]).join(", ")} />
            <Fact label={t.cardPhoto} value={draft.photo ? t.cardPhotoYes : ""} />
            <Fact label={t.cardName} value={draft.name_hidden ? t.cardNameHidden : ""} />
          </View>
        </View>
      ) : null}
      {item ? (
        <View style={styles.card}>
          <View style={styles.beside}>
            {item.due_at ? <Stone stage={item.stage} due={item.due_at} t={t} /> : null}
            <View style={styles.cardWords}>
              <Text style={ui.h2}>{item.service}</Text>
              <Text style={ui.small}>{item.grievance_id}</Text>
            </View>
            <KindIcon icon={kindNamed(item.service, language, categories)} />
          </View>
          <Way stage={item.stage} t={t} named />
          {item.stage === "closed" || item.stage === "fixed" ? null : <Fact label={t.targetDate} value={item.due} />}
          <Button label={t.seeMore} onPress={() => onOpenCase(item.grievance_id)} />
        </View>
      ) : null}
      {last && message.buttons.length ? (
        <View style={styles.choices}>
          {message.buttons.map((button) => (
            <Button
              key={button.id}
              kind={/^(yes$|fixed:|helped:)/.test(button.id) ? "primary" : "plain"}
              label={button.label}
              onPress={() => onButton(button.id, button.label)}
            />
          ))}
        </View>
      ) : null}
    </Arrive>
  );
}

function Pending({
  item,
  language,
  t,
  onAgain,
  onRemove,
}: {
  item: Outgoing;
  language: AppLanguage;
  t: Strings;
  onAgain: () => void;
  onRemove: () => void;
}) {
  const words = item.text || item.label || (item.clip ? t.voiceMessage : "");
  const busy = item.state === "sending" || item.state === "locating";
  return (
    <>
      {words || item.photo ? (
        <View style={[styles.bubble, styles.mine]}>
          {item.photo ? <Image accessibilityLabel={t.photoBefore} source={{ uri: item.photo.uri }} style={styles.photo} /> : null}
          {words ? <Text style={[styles.words, styles.onInk]}>{words}</Text> : null}
        </View>
      ) : null}
      {item.state === "failed" ? (
        <View style={styles.failed}>
          <Notice tone="attention">{`${t.notSent} ${errorText(item.error, language)}`}</Notice>
          <View style={styles.row}>
            <Button label={t.again} onPress={onAgain} />
            <Button kind="quiet" label={t.deleteItem} onPress={onRemove} />
          </View>
        </View>
      ) : (
        <View accessibilityLiveRegion="polite" style={styles.waiting}>
          {busy ? <ActivityIndicator color={color.ink} /> : null}
          <Text style={ui.small}>{item.state === "waiting" ? (item.saved ? t.waitingSaved : t.waiting) : item.state === "locating" ? t.locating : t.thinking}</Text>
        </View>
      )}
    </>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  messages: { width: "100%", maxWidth: 720, alignSelf: "center", padding: 16, gap: 16 },
  bubble: { maxWidth: "88%", borderRadius: 6, paddingHorizontal: 16, paddingVertical: 12, gap: 8 },
  mine: { alignSelf: "flex-end", backgroundColor: color.paint },
  onInk: { color: color.onPaint },
  theirs: { alignSelf: "flex-start", backgroundColor: color.tint, paddingBottom: 0 },
  helper: { gap: 12 },
  under: { flexDirection: "row", alignItems: "center", gap: 16 },
  words: { fontFamily: bodyFont, fontSize: 18, lineHeight: 29, color: color.ink },
  photo: { width: 200, height: 150, borderRadius: 4, backgroundColor: color.line },
  card: { borderRadius: 6, borderWidth: 1, borderColor: color.line, backgroundColor: color.surface, padding: 18, gap: 14 },
  middle: { width: "100%", maxWidth: 720, alignSelf: "center", paddingHorizontal: 16 },
  helloText: { fontFamily: bodyFont, fontSize: 18, lineHeight: 29, color: color.onRoom },
  helloTitle: { fontSize: 34, lineHeight: 44, fontWeight: "700", color: color.onPaint },
  under1: { paddingTop: 20, paddingBottom: 20 },
  beside: { flexDirection: "row", alignItems: "center", gap: 14 },
  cardWords: { flex: 1, gap: 2 },
  common: { gap: 10 },
  tiles: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  tile: { flexGrow: 1, flexBasis: "30%", minWidth: 104, minHeight: 104, justifyContent: "space-between", gap: 8, padding: 12, borderRadius: 6, backgroundColor: color.tint },
  tileText: { fontFamily: bodyFont, fontSize: 17, lineHeight: 23, fontWeight: "600", color: color.ink },
  pressed: { backgroundColor: color.line },
  pushed: { opacity: 0.8 },
  choices: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  help: { minHeight: 56, borderRadius: 6, backgroundColor: color.red, justifyContent: "center", alignItems: "center", paddingHorizontal: 16, paddingVertical: 8 },
  helpText: { fontFamily: bodyFont, fontSize: 18, lineHeight: 28, fontWeight: "600", color: color.surface, textAlign: "center" },
  pending: { gap: 16 },
  waiting: { flexDirection: "row", alignItems: "center", gap: 8 },
  failed: { gap: 8 },
  dock: { backgroundColor: color.surface, borderTopWidth: 1, borderTopColor: color.line },
  bottom: { width: "100%", maxWidth: 720, alignSelf: "center", paddingHorizontal: 16, paddingVertical: 10, gap: 10 },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
  input: { flex: 1, minWidth: 0, paddingHorizontal: 12, maxHeight: 120, fontSize: 18, lineHeight: 26, paddingVertical: 12, outlineColor: color.paint },
  send: { width: 52, height: 52, borderRadius: 6, backgroundColor: color.paint, alignItems: "center", justifyContent: "center" },
  bigActions: { flexDirection: "row", flexWrap: "wrap", gap: 10, marginTop: 8 },
  action: { minWidth: 52, maxWidth: 76, minHeight: 56, alignItems: "center", justifyContent: "center", gap: 2, borderRadius: 6 },
  actionBig: { flexGrow: 1, flexBasis: "40%", maxWidth: "100%", minHeight: 60, flexDirection: "row", gap: 12, paddingHorizontal: 12 },
  main: { minWidth: 68, paddingHorizontal: 6 },
  mainBig: { flexBasis: "100%", minHeight: 100, gap: 18 },
  gold: { backgroundColor: color.yellow },
  outlined: { borderWidth: 1, borderColor: "rgba(255, 255, 255, 0.6)", backgroundColor: color.room },
  actionText: { fontFamily: bodyFont, fontSize: 13, lineHeight: 17, fontWeight: "600", textAlign: "center" },
  actionTextBig: { flexShrink: 1, fontSize: 17, lineHeight: 24 },
  mainText: { fontSize: 28, lineHeight: 38, fontWeight: "700" },
  recording: { flexDirection: "row", alignItems: "center", gap: 12, minHeight: 56, paddingHorizontal: 6 },
  shrink: { flexShrink: 1 },
  round: { width: 56, height: 56, borderRadius: 28, alignItems: "center", justifyContent: "center", backgroundColor: color.paint },
  dot: { width: 14, height: 14, borderRadius: 7, backgroundColor: color.red },
  time: { marginLeft: "auto", fontFamily: bodyFont, fontSize: 28, lineHeight: 36, fontWeight: "700", color: color.ink, fontVariant: ["tabular-nums"] },
  tall: { minHeight: 64 },
  talkRow: { flexDirection: "row", alignItems: "center", gap: 16, padding: 4 },
  talkState: { flex: 1, fontFamily: bodyFont, fontSize: 22, lineHeight: 32, fontWeight: "700", color: color.ink },
  talkStop: { minHeight: 64 },
});
